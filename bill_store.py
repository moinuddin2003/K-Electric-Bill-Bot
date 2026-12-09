"""Per-user storage for bills and chat messages.

Layout on disk:
    data/bills.db                               -> metadata + chat messages (SQLite)
    data/users/<user_id>/pdfs/<bill_id>.pdf     -> original upload
    data/users/<user_id>/bills/<bill_id>.md     -> extracted markdown (the "cache")

bill_id is the first 12 chars of the PDF's SHA-256, so uploading the same PDF
again (by the same user) skips OCR and reuses the cached markdown.

Isolation rules (enforced here, not in the UI):
  * user_id and bill_id are validated before they touch a SQL query or a path.
  * Every query is filtered by user_id.
  * Files are always read/written under data/users/<user_id>/ only.
"""

import hashlib
import re
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "bills.db"
USERS_DIR = DATA_DIR / "users"

MAX_PDF_BYTES = 10 * 1024 * 1024  # 10 MB

_USER_RE = re.compile(r"^[a-z0-9_-]{1,40}$")
_BILL_RE = re.compile(r"^[0-9a-f]{12}$")


def make_user_id(username: str) -> str:
    """Stable, folder-safe id from the exact authenticated username.

    Hashing keeps 'Moin' and 'moin' (or e-mail style names) as different users,
    so two accounts can never end up sharing one folder.
    """
    if not username:
        raise ValueError("Empty username.")
    return "u" + hashlib.sha256(username.encode("utf-8")).hexdigest()[:24]


def _uid(user_id: str) -> str:
    if not isinstance(user_id, str) or not _USER_RE.match(user_id):
        raise ValueError("Invalid user id.")
    return user_id


def _bid(bill_id: str) -> str:
    if not isinstance(bill_id, str) or not _BILL_RE.match(bill_id):
        raise ValueError("Invalid bill id.")
    return bill_id


@contextmanager
def _connect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS bills (
                user_id     TEXT NOT NULL,
                bill_id     TEXT NOT NULL,
                filename    TEXT NOT NULL,
                file_hash   TEXT NOT NULL,
                uploaded_at TEXT NOT NULL,
                PRIMARY KEY (user_id, bill_id)
            );
            CREATE TABLE IF NOT EXISTS messages (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    TEXT NOT NULL,
                bill_id    TEXT NOT NULL,
                role       TEXT NOT NULL,
                content    TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_messages_chat
                ON messages (user_id, bill_id, id);
            """
        )


def _user_dirs(user_id: str) -> tuple[Path, Path]:
    pdf_dir = USERS_DIR / user_id / "pdfs"
    md_dir = USERS_DIR / user_id / "bills"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    md_dir.mkdir(parents=True, exist_ok=True)
    return pdf_dir, md_dir


def _owns_bill(conn: sqlite3.Connection, user_id: str, bill_id: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM bills WHERE user_id = ? AND bill_id = ?",
            (user_id, bill_id),
        ).fetchone()
        is not None
    )


# ----------------------------------------------------------- extraction
@lru_cache(maxsize=1)
def _get_docling():
    # Imported and created on first use only, so the OCR models load once.
    from agno.tools.docling import DoclingTools

    return DoclingTools(
        pdf_enable_ocr=True,
        pdf_ocr_engine="easyocr",
        pdf_ocr_lang=["en"],
        pdf_force_full_page_ocr=True,
        pdf_enable_table_structure=True,
        pdf_enable_picture_description=False,
        pdf_document_timeout=120.0,
    )


def pdf_to_markdown(pdf_path: str | Path) -> str:
    """Plain function called by our code at upload time (not an agent tool)."""
    return _get_docling().convert_to_markdown(
        source=str(pdf_path),
        raises_on_error=True,
    )


# ---------------------------------------------------------------- bills
def add_bill(user_id: str, filename: str, pdf_bytes: bytes) -> tuple[str, bool]:
    """Store a bill for a user. Returns (bill_id, is_new).

    If this user already uploaded the same PDF, OCR is skipped.
    """
    user_id = _uid(user_id)
    if not pdf_bytes.startswith(b"%PDF"):
        raise ValueError("This file is not a PDF.")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise ValueError("PDF is too large (max 10 MB).")

    file_hash = hashlib.sha256(pdf_bytes).hexdigest()
    bill_id = file_hash[:12]

    with _connect() as conn:
        if _owns_bill(conn, user_id, bill_id):
            return bill_id, False

    pdf_dir, md_dir = _user_dirs(user_id)
    pdf_path = pdf_dir / f"{bill_id}.pdf"
    md_path = md_dir / f"{bill_id}.md"
    pdf_path.write_bytes(pdf_bytes)

    try:
        markdown = pdf_to_markdown(pdf_path)
        md_path.write_text(markdown, encoding="utf-8")
    except Exception:
        pdf_path.unlink(missing_ok=True)
        md_path.unlink(missing_ok=True)
        raise

    with _connect() as conn:
        conn.execute(
            "INSERT INTO bills (user_id, bill_id, filename, file_hash, uploaded_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                user_id,
                bill_id,
                Path(filename).name[:120],
                file_hash,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
    return bill_id, True


def list_bills(user_id: str) -> list[dict]:
    user_id = _uid(user_id)
    with _connect() as conn:
        rows = conn.execute(
            "SELECT bill_id, filename, uploaded_at FROM bills "
            "WHERE user_id = ? ORDER BY uploaded_at DESC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def read_bill_markdown(user_id: str, bill_id: str) -> str:
    """Return the cached markdown. Raises KeyError if the user doesn't own the bill."""
    user_id, bill_id = _uid(user_id), _bid(bill_id)
    with _connect() as conn:
        if not _owns_bill(conn, user_id, bill_id):
            raise KeyError("Bill not found for this user.")
    return (USERS_DIR / user_id / "bills" / f"{bill_id}.md").read_text(encoding="utf-8")


def delete_bill(user_id: str, bill_id: str) -> None:
    user_id, bill_id = _uid(user_id), _bid(bill_id)
    with _connect() as conn:
        if not _owns_bill(conn, user_id, bill_id):
            return  # not this user's bill: do nothing
        conn.execute(
            "DELETE FROM messages WHERE user_id = ? AND bill_id = ?",
            (user_id, bill_id),
        )
        conn.execute(
            "DELETE FROM bills WHERE user_id = ? AND bill_id = ?",
            (user_id, bill_id),
        )
    (USERS_DIR / user_id / "pdfs" / f"{bill_id}.pdf").unlink(missing_ok=True)
    (USERS_DIR / user_id / "bills" / f"{bill_id}.md").unlink(missing_ok=True)


def delete_user_data(user_id: str) -> None:
    """Remove everything stored for a user."""
    user_id = _uid(user_id)
    with _connect() as conn:
        conn.execute("DELETE FROM messages WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM bills WHERE user_id = ?", (user_id,))
    shutil.rmtree(USERS_DIR / user_id, ignore_errors=True)


# ------------------------------------------------------------- messages
def add_message(user_id: str, bill_id: str, role: str, content: str) -> None:
    user_id, bill_id = _uid(user_id), _bid(bill_id)
    if role not in ("user", "assistant"):
        raise ValueError("Invalid role.")
    with _connect() as conn:
        if not _owns_bill(conn, user_id, bill_id):
            raise KeyError("Bill not found for this user.")
        conn.execute(
            "INSERT INTO messages (user_id, bill_id, role, content, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                user_id,
                bill_id,
                role,
                content,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )


def get_messages(user_id: str, bill_id: str) -> list[dict]:
    user_id, bill_id = _uid(user_id), _bid(bill_id)
    with _connect() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages "
            "WHERE user_id = ? AND bill_id = ? ORDER BY id",
            (user_id, bill_id),
        ).fetchall()
    return [dict(r) for r in rows]
