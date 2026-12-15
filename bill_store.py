"""Extract and store bills, chats and messages for each user."""

import hashlib
import re
import secrets
import shutil
import sqlite3

import pymupdf
import time
import logging

from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "bills.db"
USERS_DIR = DATA_DIR / "users"

MAX_PDF_BYTES = 10 * 1024 * 1024  # 10 MB (applies to every upload type)
MAX_UPLOAD_BYTES = MAX_PDF_BYTES
EXTRACTION_MARKER = "<!-- extraction-version: 2 -->"

# Accepted uploads, detected from the file's first bytes (not its name).
ALLOWED_EXTENSIONS = ("pdf", "png", "jpg", "jpeg")
_SIGNATURES = (
    (b"%PDF", "pdf"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpg"),  # .jpg and .jpeg are the same format
)


def detect_file_type(data: bytes) -> str | None:
    """Return 'pdf', 'png' or 'jpg' from the file's content, else None."""
    for sig, ext in _SIGNATURES:
        if data.startswith(sig):
            return ext
    return None


DEFAULT_TITLE = "New chat"
MAX_TITLE_CHARS = 60

_USER_RE = re.compile(r"^[a-z0-9_-]{1,40}$")
_ID_RE = re.compile(r"^[0-9a-f]{12}$")  # bill ids and chat ids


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
    if not isinstance(bill_id, str) or not _ID_RE.match(bill_id):
        raise ValueError("Invalid bill id.")
    return bill_id


def _cid(chat_id: str) -> str:
    if not isinstance(chat_id, str) or not _ID_RE.match(chat_id):
        raise ValueError("Invalid chat id.")
    return chat_id


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def make_title(text: str, limit: int = 40) -> str:
    """One-line chat title from a question."""
    text = " ".join((text or "").split())
    return (text[:limit].rstrip() + "…") if len(text) > limit else text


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
            CREATE TABLE IF NOT EXISTS chats (
                chat_id    TEXT NOT NULL,
                user_id    TEXT NOT NULL,
                bill_id    TEXT NOT NULL,
                title      TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (user_id, chat_id)
            );
            CREATE TABLE IF NOT EXISTS messages (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    TEXT NOT NULL,
                bill_id    TEXT NOT NULL,
                chat_id    TEXT,
                role       TEXT NOT NULL,
                content    TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_chats_user ON chats (user_id, updated_at);
            """
        )
        # Older databases have messages without chat_id: add it, then migrate.
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(messages)")}
        if "chat_id" not in columns:
            conn.execute("ALTER TABLE messages ADD COLUMN chat_id TEXT")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_by_chat "
            "ON messages (user_id, chat_id, id)"
        )
        _migrate_old_messages(conn)


def _migrate_old_messages(conn: sqlite3.Connection) -> None:
    """Turn messages saved per bill (old layout) into one chat per bill.

    The new chat reuses the bill_id as its chat_id.
    """
    pairs = conn.execute(
        "SELECT DISTINCT user_id, bill_id FROM messages WHERE chat_id IS NULL"
    ).fetchall()
    for user_id, bill_id in ((p["user_id"], p["bill_id"]) for p in pairs):
        if not _owns_bill(conn, user_id, bill_id):  # orphaned messages
            conn.execute(
                "DELETE FROM messages WHERE chat_id IS NULL AND user_id = ? AND bill_id = ?",
                (user_id, bill_id),
            )
            continue
        first = conn.execute(
            "SELECT content FROM messages WHERE chat_id IS NULL AND user_id = ? "
            "AND bill_id = ? AND role = 'user' ORDER BY id LIMIT 1",
            (user_id, bill_id),
        ).fetchone()
        span = conn.execute(
            "SELECT MIN(created_at) AS first_at, MAX(created_at) AS last_at "
            "FROM messages WHERE chat_id IS NULL AND user_id = ? AND bill_id = ?",
            (user_id, bill_id),
        ).fetchone()
        conn.execute(
            "INSERT OR IGNORE INTO chats "
            "(chat_id, user_id, bill_id, title, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                bill_id,
                user_id,
                bill_id,
                (make_title(first["content"]) if first else "") or DEFAULT_TITLE,
                span["first_at"],
                span["last_at"],
            ),
        )
        conn.execute(
            "UPDATE messages SET chat_id = ? "
            "WHERE chat_id IS NULL AND user_id = ? AND bill_id = ?",
            (bill_id, user_id, bill_id),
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
        pdf_ocr_engine="rapidocr",
        pdf_ocr_lang=["en"],
        pdf_force_full_page_ocr=False,
        pdf_enable_table_structure=True,
        pdf_enable_picture_description=False,
        pdf_document_timeout=120.0,
    )


@lru_cache(maxsize=1)
def _get_ocr():
    from rapidocr import RapidOCR
    return RapidOCR()


def _ocr_region(page, anchor):
    import numpy as np
    rect = pymupdf.Rect(anchor.x0 - 25, anchor.y0 - 65,
                        anchor.x1 + 100, anchor.y1 + 25) & page.rect
    pix = page.get_pixmap(matrix=pymupdf.Matrix(3, 3), clip=rect,
                          colorspace=pymupdf.csRGB, alpha=False)
    image = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
        pix.height, pix.width, 3)
    result = _get_ocr()(image)
    return "\n".join(result.txts or [])


# Match date formats, not a particular customer's date.
_DATE = re.compile(r"\b\d{1,2}(?:st|nd|rd|th)?[ -]+[A-Za-z]{3,9}[ -]+\d{2,4}\b", re.I)


def _payment_evidence(page):
    """Recover a visible PAID stamp only with its payment record."""
    records = []
    for anchor in page.search_for("Payment ID")[:4]:
        lines = [line.strip() for line in _ocr_region(page, anchor).splitlines()]
        if not any(line.upper() == "PAID" for line in lines):
            continue
        record = [line for line in lines if re.match(
            r"^(PAID$|Amount\s*:|Date\s*:|Payment\s+ID\s*:)", line, re.I)]
        if any(re.match(r"^Payment\s+ID\s*:\s*\d+", line, re.I) for line in record):
            records.append("Payment record (OCR):\n" + "\n".join(record))
    return records


def _due_date_evidence(page, blocks):
    """Recover the due date only when OCR sees its explicit label."""
    for block in blocks:
        for line in block.splitlines():
            candidate = line.strip()
            if not _DATE.fullmatch(candidate):
                continue
            dates = []
            for anchor in page.search_for(candidate)[:2]:
                crop = _ocr_region(page, anchor)
                match = re.search(
                    r"(?im)^\s*Due Date\s*:?\s*\n?\s*(" + _DATE.pattern + r")", crop)
                if match:
                    dates.append("Due Date (OCR): " + match.group(1))
            if dates:
                return dates
    return []


def extract_pdf_fast(file_path: str | Path) -> str:
    """Read native PDF text and recover missing visual labels."""
    pages = []
    with pymupdf.open(str(file_path)) as doc:
        for page in doc:
            blocks = [b[4].strip() for b in page.get_text("blocks", sort=True)
                      if b[6] == 0]
            evidence = _payment_evidence(page) + _due_date_evidence(page, blocks)
            pages.append("\n\n".join(blocks) + "\n\n" +
                         "\n\n".join(dict.fromkeys(evidence)))
    return "\n\n".join(pages)


def is_valid_bill_text(text: str) -> bool:
    """Check whether essential bill fields are present."""

    if not text or len(text.strip()) < 500:
        return False

    normalized = " ".join(text.lower().split())

    required_fields = [
        "account no",
        "contract no",
        "current reading",
        "previous reading",
        "current bill amount",
        "amount payable within due date",
        "electricity charges",
        "taxes and duties",
    ]

    return (all(field in normalized for field in required_fields)
            and bool(re.search(r"(?im)^\s*Due Date(?: \(OCR\))?\s*:?\s*" + _DATE.pattern, text)))


def pdf_to_markdown(file_path: str | Path) -> str:
    """Fast PDF extraction with Docling OCR fallback."""

    file_path = Path(file_path)
    start = time.perf_counter()

    text = ""
    # Fast path for digital PDFs
    if file_path.suffix.lower() == ".pdf":
        try:
            text = extract_pdf_fast(file_path)

            if is_valid_bill_text(text):
                return text

            logger.warning("PDF validation failed. Falling back to Docling.")

        except Exception:
            logger.exception("Fast PDF extraction failed.")

    # Fallback for scanned PDFs, images or incomplete text
    logger.warning("Using Docling OCR extraction.")

    markdown = _get_docling().convert_to_markdown(
        source=str(file_path),
        raises_on_error=True,
    )

    if not markdown or not markdown.strip():
        raise ValueError("Could not extract readable bill data.")

    logger.warning(
        "Docling extraction completed in %.2f seconds",
        time.perf_counter() - start,
    )

    return (text + "\n\n## Docling fallback\n\n" + markdown) if text else markdown


# ---------------------------------------------------------------- bills
def _save_extracted_bill(pdf_path: Path, md_path: Path) -> None:
    """Extract once and replace the cached text only after success."""
    markdown = pdf_to_markdown(pdf_path)
    temp = md_path.with_name(md_path.name + "." + secrets.token_hex(6) + ".tmp")
    try:
        temp.write_text(EXTRACTION_MARKER + "\n" + markdown, encoding="utf-8")
        temp.replace(md_path)
    finally:
        temp.unlink(missing_ok=True)


def add_bill(user_id: str, filename: str, pdf_bytes: bytes) -> tuple[str, bool]:
    """Store a bill (PDF, PNG or JPG) for a user. Returns (bill_id, is_new).

    If this user already uploaded the same file, OCR is skipped.
    """
    user_id = _uid(user_id)
    ext = detect_file_type(pdf_bytes)
    if ext is None:
        raise ValueError("This file is not a PDF, PNG or JPG.")
    if len(pdf_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("File is too large (max 10 MB).")

    file_hash = hashlib.sha256(pdf_bytes).hexdigest()
    bill_id = file_hash[:12]

    with _connect() as conn:
        existing = _owns_bill(conn, user_id, bill_id)

    pdf_dir, md_dir = _user_dirs(user_id)
    pdf_path = pdf_dir / f"{bill_id}.{ext}"
    md_path = md_dir / f"{bill_id}.md"
    if existing:
        if md_path.exists() and md_path.read_text(encoding="utf-8").startswith(EXTRACTION_MARKER):
            return bill_id, False
        if not pdf_path.exists():
            pdf_path.write_bytes(pdf_bytes)
        _save_extracted_bill(pdf_path, md_path)
        return bill_id, False

    pdf_path.write_bytes(pdf_bytes)
    try:
        _save_extracted_bill(pdf_path, md_path)
    except Exception:
        pdf_path.unlink(missing_ok=True)
        md_path.unlink(missing_ok=True)
        raise

    with _connect() as conn:
        conn.execute(
            "INSERT INTO bills (user_id, bill_id, filename, file_hash, uploaded_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, bill_id, Path(filename).name[:120], file_hash, _now()),
        )
    return bill_id, True


def list_bills(user_id: str) -> list[dict]:
    user_id = _uid(user_id)
    with _connect() as conn:
        rows = conn.execute(
            "SELECT b.bill_id, b.filename, b.uploaded_at, "
            "  (SELECT COUNT(*) FROM chats c "
            "   WHERE c.user_id = b.user_id AND c.bill_id = b.bill_id) AS chat_count "
            "FROM bills b WHERE b.user_id = ? ORDER BY b.uploaded_at DESC, b.rowid DESC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def read_bill_markdown(user_id: str, bill_id: str) -> str:
    """Return the cached markdown. Raises KeyError if the user doesn't own the bill."""
    user_id, bill_id = _uid(user_id), _bid(bill_id)
    with _connect() as conn:
        if not _owns_bill(conn, user_id, bill_id):
            raise KeyError("Bill not found for this user.")
    return (USERS_DIR / user_id / "bills" / f"{bill_id}.md").read_text(encoding="utf-8").removeprefix(EXTRACTION_MARKER).lstrip()


def _remove_bill_files(user_id: str, bill_id: str) -> None:
    """Delete the original upload (any type) and the cached markdown."""
    for ext in ALLOWED_EXTENSIONS:
        (USERS_DIR / user_id / "pdfs" / f"{bill_id}.{ext}").unlink(missing_ok=True)
    (USERS_DIR / user_id / "bills" / f"{bill_id}.md").unlink(missing_ok=True)


def delete_bill(user_id: str, bill_id: str) -> list[str]:
    """Delete a bill, its files and all chats about it.

    Returns the ids of the deleted chats (so the caller can clear the agent's memory
    for them). Returns [] and does nothing if the user doesn't own the bill.
    """
    user_id, bill_id = _uid(user_id), _bid(bill_id)
    with _connect() as conn:
        if not _owns_bill(conn, user_id, bill_id):
            return []
        chat_ids = [
            r["chat_id"]
            for r in conn.execute(
                "SELECT chat_id FROM chats WHERE user_id = ? AND bill_id = ?",
                (user_id, bill_id),
            )
        ]
        conn.execute(
            "DELETE FROM messages WHERE user_id = ? AND bill_id = ?", (user_id, bill_id)
        )
        conn.execute(
            "DELETE FROM chats WHERE user_id = ? AND bill_id = ?", (user_id, bill_id)
        )
        conn.execute(
            "DELETE FROM bills WHERE user_id = ? AND bill_id = ?", (user_id, bill_id)
        )
    _remove_bill_files(user_id, bill_id)
    return chat_ids


def delete_user_data(user_id: str) -> list[str]:
    """Remove everything stored for a user. Returns the deleted chat ids."""
    user_id = _uid(user_id)
    with _connect() as conn:
        chat_ids = [
            r["chat_id"]
            for r in conn.execute(
                "SELECT chat_id FROM chats WHERE user_id = ?", (user_id,)
            )
        ]
        conn.execute("DELETE FROM messages WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM chats WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM bills WHERE user_id = ?", (user_id,))
    shutil.rmtree(USERS_DIR / user_id, ignore_errors=True)
    return chat_ids


# ---------------------------------------------------------------- chats
_CHAT_SELECT = (
    "SELECT c.chat_id, c.bill_id, c.title, c.created_at, c.updated_at, b.filename "
    "FROM chats c JOIN bills b ON b.user_id = c.user_id AND b.bill_id = c.bill_id "
)


def create_chat(user_id: str, bill_id: str) -> str:
    """Start a new chat about one of the user's bills. Returns the chat_id."""
    user_id, bill_id = _uid(user_id), _bid(bill_id)
    with _connect() as conn:
        if not _owns_bill(conn, user_id, bill_id):
            raise KeyError("Bill not found for this user.")
        chat_id = secrets.token_hex(6)
        now = _now()
        conn.execute(
            "INSERT INTO chats (chat_id, user_id, bill_id, title, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (chat_id, user_id, bill_id, DEFAULT_TITLE, now, now),
        )
    return chat_id


def list_chats(user_id: str) -> list[dict]:
    """The user's chats, most recently active first."""
    user_id = _uid(user_id)
    with _connect() as conn:
        rows = conn.execute(
            _CHAT_SELECT
            + "WHERE c.user_id = ? ORDER BY c.updated_at DESC, c.rowid DESC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_chat(user_id: str, chat_id: str) -> dict | None:
    """One chat, or None if it doesn't exist or belongs to someone else."""
    user_id, chat_id = _uid(user_id), _cid(chat_id)
    with _connect() as conn:
        row = conn.execute(
            _CHAT_SELECT + "WHERE c.user_id = ? AND c.chat_id = ?", (user_id, chat_id)
        ).fetchone()
    return dict(row) if row else None


def rename_chat(user_id: str, chat_id: str, title: str) -> None:
    user_id, chat_id = _uid(user_id), _cid(chat_id)
    title = " ".join((title or "").split())[:MAX_TITLE_CHARS]
    if not title:
        raise ValueError("Chat name cannot be empty.")
    with _connect() as conn:
        conn.execute(
            "UPDATE chats SET title = ? WHERE user_id = ? AND chat_id = ?",
            (title, user_id, chat_id),
        )


def delete_chat(user_id: str, chat_id: str) -> bool:
    """Delete one chat and its messages. False if it isn't this user's chat."""
    user_id, chat_id = _uid(user_id), _cid(chat_id)
    with _connect() as conn:
        exists = conn.execute(
            "SELECT 1 FROM chats WHERE user_id = ? AND chat_id = ?", (user_id, chat_id)
        ).fetchone()
        if not exists:
            return False
        conn.execute(
            "DELETE FROM messages WHERE user_id = ? AND chat_id = ?", (user_id, chat_id)
        )
        conn.execute(
            "DELETE FROM chats WHERE user_id = ? AND chat_id = ?", (user_id, chat_id)
        )
    return True


# ------------------------------------------------------------- messages
def add_message(user_id: str, chat_id: str, role: str, content: str) -> None:
    user_id, chat_id = _uid(user_id), _cid(chat_id)
    if role not in ("user", "assistant"):
        raise ValueError("Invalid role.")
    with _connect() as conn:
        chat = conn.execute(
            "SELECT bill_id, title FROM chats WHERE user_id = ? AND chat_id = ?",
            (user_id, chat_id),
        ).fetchone()
        if chat is None:
            raise KeyError("Chat not found for this user.")
        now = _now()
        conn.execute(
            "INSERT INTO messages (user_id, bill_id, chat_id, role, content, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, chat["bill_id"], chat_id, role, content, now),
        )
        # The first question names the chat (like ChatGPT does).
        new_title = chat["title"]
        if role == "user" and chat["title"] == DEFAULT_TITLE:
            new_title = make_title(content) or DEFAULT_TITLE
        conn.execute(
            "UPDATE chats SET updated_at = ?, title = ? WHERE user_id = ? AND chat_id = ?",
            (now, new_title, user_id, chat_id),
        )


def get_messages(user_id: str, chat_id: str) -> list[dict]:
    user_id, chat_id = _uid(user_id), _cid(chat_id)
    with _connect() as conn:
        rows = conn.execute(
            "SELECT role, content FROM messages "
            "WHERE user_id = ? AND chat_id = ? ORDER BY id",
            (user_id, chat_id),
        ).fetchall()
    return [dict(r) for r in rows]
