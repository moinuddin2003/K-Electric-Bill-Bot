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
EXTRACTION_MARKER = "<!-- extraction-version: 3 -->"
LEGACY_EXTRACTION_MARKERS = (
    "<!-- extraction-version: 2 -->",
    "<!-- image-extraction-version: 1 -->",
)
MAX_IMAGE_PAGES = 2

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


def _image_due_date(result) -> str:
    """Link a Due Date label to a date immediately below it in the image."""
    lines = [line.strip() for line in (result.txts or [])]
    candidates = []

    # Some images have the label and value in the same OCR line.
    for line in lines:
        match = re.fullmatch(r"Due Date\s*:?\s*(" + _DATE.pattern + r")", line, re.I)
        if match:
            candidates.append(match.group(1))

    # Multi-column bills can have unrelated values between the label and
    # date in OCR reading order. Use their actual positions instead.
    if result.boxes is not None and len(result.boxes) == len(lines):
        boxes = [pymupdf.Rect(float(box[:, 0].min()), float(box[:, 1].min()),
                              float(box[:, 0].max()), float(box[:, 1].max()))
                 for box in result.boxes]

        for line, label in zip(lines, boxes):
            if not re.fullmatch(r"Due Date\s*:?", line, re.I):
                continue
            dates = [
                (box.y0 - label.y1, value)
                for value, box in zip(lines, boxes)
                if _DATE.fullmatch(value)
                and 0 <= box.y0 - label.y1 <= 6 * label.height
                and min(label.x1, box.x1) - max(label.x0, box.x0)
                >= 0.5 * min(label.width, box.width)
            ]
            if dates:
                candidates.append(min(dates)[1])

    # Repeated header/slip dates must agree. Compare the date internally,
    # but return the original OCR text without changing its format.
    parsed = set()
    for value in candidates:
        normalized = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", value, flags=re.I)
        normalized = " ".join(normalized.replace("-", " ").split())
        for fmt in ("%d %b %Y", "%d %B %Y", "%d %b %y", "%d %B %y"):
            try:
                parsed.add(datetime.strptime(normalized, fmt).date())
                break
            except ValueError:
                continue
        else:
            return ""

    return candidates[0] if len(parsed) == 1 else ""


def _image_text(result) -> str:
    """Preserve OCR text and link the due date using its position."""
    text = "\n".join(result.txts or [])
    due_date = _image_due_date(result)
    if due_date:
        text += "\n\nDue Date (OCR): " + due_date
    return text


def extract_image_fast(file_path: str | Path) -> str:
    """Read a PNG or JPEG directly with RapidOCR."""
    return _image_text(_get_ocr()(str(file_path)))


def is_valid_back_page(text: str) -> bool:
    """Check the back page without requiring charges or a due date."""
    normalized = " ".join(text.lower().split())
    back_fields = ("billing details", "account number", "invoice number",
                   "issue date", "image captured by")
    return (
        all(field in normalized for field in back_fields)
        and not any(field in normalized for field in
                    ("bill calculation", "amount due", "current bill amount"))
    )


def is_valid_image_text(text: str) -> bool:
    """Check essential labels, not the accuracy of every OCR value."""
    # Accept a split OCR word only when validating, not when reporting a value.
    checked_text = re.sub(r"\bread\s+ing\b", "reading", text, flags=re.I)
    return is_valid_back_page(text) or (
        is_valid_bill_text(checked_text)
        and bool(re.search(r"(?im)^Due Date \(OCR\):\s*" + _DATE.pattern, text))
    )


def extract_scanned_page(page) -> str:
    """Render one unreadable PDF page and run RapidOCR on it."""
    import numpy as np

    pix = page.get_pixmap(dpi=250, colorspace=pymupdf.csRGB, alpha=False)
    image = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
        pix.height, pix.width, 3
    )
    return _image_text(_get_ocr()(image))


def extract_pdf_fast(file_path: str | Path) -> str:
    """Use native PDF text wherever possible; OCR unreadable pages only."""
    pages = []
    with pymupdf.open(str(file_path)) as doc:
        if doc.needs_pass:
            raise ValueError("Please upload an unlocked PDF.")
        for number, page in enumerate(doc, 1):
            blocks = [b[4].strip() for b in page.get_text("blocks", sort=True)
                      if b[6] == 0]
            evidence = []
            if blocks:
                evidence = _payment_evidence(page) + _due_date_evidence(page, blocks)
            text = "\n\n".join(blocks + list(dict.fromkeys(evidence)))

            if not (is_valid_bill_text(text) or is_valid_back_page(text)):
                logger.warning("PDF page %d: using RapidOCR.", number)
                text = extract_scanned_page(page)
                if not is_valid_image_text(text):
                    raise ValueError(
                        f"Could not reliably read PDF page {number}. "
                        "Please upload a clearer image or the original KE PDF."
                    )

            pages.append(f"## Page {number}\n\n{text}")

    if not pages:
        raise ValueError("The PDF has no pages.")
    return "\n\n".join(pages)


def pdf_to_markdown(file_path: str | Path) -> str:
    """Extract a digital PDF, scanned PDF or image without other OCR engines."""
    file_path = Path(file_path)
    start = time.perf_counter()

    if file_path.suffix.lower() == ".pdf":
        text = extract_pdf_fast(file_path)
    elif file_path.suffix.lower() in (".png", ".jpg", ".jpeg"):
        text = extract_image_fast(file_path)
        if not is_valid_image_text(text):
            raise ValueError(
                "Could not reliably read this image. "
                "Please upload a clearer image or the original KE PDF."
            )
    else:
        raise ValueError("This file is not a PDF, PNG or JPG.")

    logger.warning("Bill extraction completed in %.2f seconds.",
                   time.perf_counter() - start)
    return text


# ---------------------------------------------------------------- bills
def _save_extracted_bill(paths: list[Path], md_path: Path) -> None:
    """Extract each page, then replace the cache only after all succeed."""
    pages = []
    for number, path in enumerate(paths, 1):
        try:
            text = pdf_to_markdown(path)
        except ValueError as e:
            if len(paths) > 1:
                raise ValueError(f"Image {number}: {e}") from e
            raise
        if len(paths) > 1:
            text = f"## Page {number}\n\n{text}"
        pages.append(text)

    markdown = "\n\n".join(pages)
    temp = md_path.with_name(md_path.name + "." + secrets.token_hex(6) + ".tmp")
    try:
        temp.write_text(EXTRACTION_MARKER + "\n" + markdown, encoding="utf-8")
        temp.replace(md_path)
    finally:
        temp.unlink(missing_ok=True)


def add_bill(user_id: str, filename: str, pdf_bytes: bytes) -> tuple[str, bool]:
    """Keep the existing single-file upload API."""
    return add_bill_pages(user_id, [(filename, pdf_bytes)])


def add_bill_pages(
    user_id: str, files: list[tuple[str, bytes]]
) -> tuple[str, bool]:
    """Store one PDF or one/two images as one bill, in upload order."""
    user_id = _uid(user_id)
    if not 1 <= len(files) <= MAX_IMAGE_PAGES:
        raise ValueError("Upload one PDF or up to two images of the same bill.")

    extensions = []
    hashes = []
    for name, data in files:
        ext = detect_file_type(data)
        if ext is None:
            raise ValueError(f"{Path(name).name} is not a PDF, PNG or JPG.")
        if len(data) > MAX_UPLOAD_BYTES:
            raise ValueError("Each file must be 10 MB or less.")
        extensions.append(ext)
        hashes.append(hashlib.sha256(data).hexdigest())

    if len(files) > 1 and "pdf" in extensions:
        raise ValueError("Upload a single PDF or images, not both.")
    if len(set(hashes)) != len(hashes):
        raise ValueError("The same image was selected twice.")

    # Preserve existing single-file IDs. Multiple pages get one ordered ID.
    file_hash = (hashes[0] if len(files) == 1 else
                 hashlib.sha256(("bill-pages:" + "".join(hashes)).encode()).hexdigest())
    bill_id = file_hash[:12]

    with _connect() as conn:
        existing = _owns_bill(conn, user_id, bill_id)

    pdf_dir, md_dir = _user_dirs(user_id)
    paths = [
        pdf_dir / (f"{bill_id}.{ext}" if len(files) == 1
                   else f"{bill_id}_{number}.{ext}")
        for number, ext in enumerate(extensions, 1)
    ]
    md_path = md_dir / f"{bill_id}.md"

    if existing:
        for path, (_, data) in zip(paths, files):
            if not path.exists():
                path.write_bytes(data)
        if md_path.exists() and md_path.read_text(encoding="utf-8").startswith(
            EXTRACTION_MARKER
        ):
            return bill_id, False
        _save_extracted_bill(paths, md_path)
        return bill_id, False

    try:
        for path, (_, data) in zip(paths, files):
            path.write_bytes(data)
        _save_extracted_bill(paths, md_path)
        filename = " + ".join(Path(name).name for name, _ in files)[:120]
        with _connect() as conn:
            conn.execute(
                "INSERT INTO bills (user_id, bill_id, filename, file_hash, uploaded_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, bill_id, filename, file_hash, _now()),
            )
    except Exception:
        for path in paths:
            path.unlink(missing_ok=True)
        md_path.unlink(missing_ok=True)
        raise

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
    text = (USERS_DIR / user_id / "bills" / f"{bill_id}.md").read_text(encoding="utf-8")
    for marker in (EXTRACTION_MARKER, *LEGACY_EXTRACTION_MARKERS):
        text = text.removeprefix(marker)
    return text.lstrip()


def _remove_bill_files(user_id: str, bill_id: str) -> None:
    """Delete the original upload (any type) and the cached markdown."""
    pdf_dir = USERS_DIR / user_id / "pdfs"
    for ext in ALLOWED_EXTENSIONS:
        (pdf_dir / f"{bill_id}.{ext}").unlink(missing_ok=True)
        for number in range(1, MAX_IMAGE_PAGES + 1):
            (pdf_dir / f"{bill_id}_{number}.{ext}").unlink(missing_ok=True)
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
