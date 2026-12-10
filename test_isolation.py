"""Per-user isolation tests. Run:  pytest -q test_isolation.py

Uses a temporary data folder and a fake PDF extractor, so no OCR / models are needed.
"""

import pytest

import bill_store as store

PDF_A = b"%PDF-1.4 alice bill"
PDF_B = b"%PDF-1.4 bob bill"

alice = store.make_user_id("alice")
bob = store.make_user_id("bob")


@pytest.fixture(autouse=True)
def tmp_store(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "data" / "bills.db")
    monkeypatch.setattr(store, "USERS_DIR", tmp_path / "data" / "users")
    calls = []

    def fake_extract(path):
        calls.append(str(path))
        return f"# markdown of {path.name}"

    monkeypatch.setattr(store, "pdf_to_markdown", fake_extract)
    store.init_db()
    return calls


# ------------------------------------------------------------------ bills
def test_listing_is_per_user():
    store.add_bill(alice, "a.pdf", PDF_A)
    assert len(store.list_bills(alice)) == 1
    assert store.list_bills(bob) == []


def test_cannot_read_another_users_bill():
    bill_id, _ = store.add_bill(alice, "a.pdf", PDF_A)
    assert "markdown" in store.read_bill_markdown(alice, bill_id)
    with pytest.raises(KeyError):
        store.read_bill_markdown(bob, bill_id)


def test_cannot_delete_another_users_bill():
    bill_id, _ = store.add_bill(alice, "a.pdf", PDF_A)
    chat_id = store.create_chat(alice, bill_id)
    assert store.delete_bill(bob, bill_id) == []  # silently does nothing
    assert len(store.list_bills(alice)) == 1
    assert store.get_chat(alice, chat_id) is not None
    assert "markdown" in store.read_bill_markdown(alice, bill_id)


def test_same_pdf_by_two_users_stays_separate():
    a_id, a_new = store.add_bill(alice, "same.pdf", PDF_A)
    b_id, b_new = store.add_bill(bob, "same.pdf", PDF_A)
    assert a_id == b_id and a_new and b_new  # each user gets their own copy
    store.delete_bill(bob, b_id)
    assert store.list_bills(bob) == []
    assert "markdown" in store.read_bill_markdown(alice, a_id)  # alice unaffected


def test_files_live_only_in_own_folder():
    bill_id, _ = store.add_bill(alice, "a.pdf", PDF_A)
    assert (store.USERS_DIR / alice / "bills" / f"{bill_id}.md").exists()
    assert not (store.USERS_DIR / bob).exists()


def test_same_user_same_pdf_skips_ocr(tmp_store):
    store.add_bill(alice, "a.pdf", PDF_A)
    _, is_new = store.add_bill(alice, "again.pdf", PDF_A)
    assert is_new is False
    assert len(tmp_store) == 1  # extractor ran only once


@pytest.mark.parametrize("bad", ["../x", "a/b", "A B", "", "..", "ALICE", "x" * 41])
def test_bad_user_ids_rejected(bad):
    with pytest.raises(ValueError):
        store.list_bills(bad)
    with pytest.raises(ValueError):
        store.list_chats(bad)
    with pytest.raises(ValueError):
        store.add_bill(bad, "a.pdf", PDF_A)


@pytest.mark.parametrize("bad", ["../../etc/passwd", "short", "ZZZZZZZZZZZZ", ""])
def test_bad_bill_and_chat_ids_rejected(bad):
    with pytest.raises(ValueError):
        store.read_bill_markdown(alice, bad)
    with pytest.raises(ValueError):
        store.delete_bill(alice, bad)
    with pytest.raises(ValueError):
        store.create_chat(alice, bad)
    with pytest.raises(ValueError):
        store.get_chat(alice, bad)
    with pytest.raises(ValueError):
        store.get_messages(alice, bad)
    with pytest.raises(ValueError):
        store.delete_chat(alice, bad)


def test_upload_validation():
    with pytest.raises(ValueError):
        store.add_bill(alice, "x.pdf", b"not a pdf")
    with pytest.raises(ValueError):
        store.add_bill(alice, "big.pdf", b"%PDF" + b"0" * store.MAX_PDF_BYTES)


def test_user_ids_do_not_collide():
    assert store.make_user_id("Moin") != store.make_user_id("moin")
    assert store.make_user_id("a@b.com") != store.make_user_id("ab.com")
    assert store.make_user_id("moin") == store.make_user_id("moin")  # stable


# ------------------------------------------------------------------ chats
def _alice_chat():
    bill_id, _ = store.add_bill(alice, "a.pdf", PDF_A)
    return bill_id, store.create_chat(alice, bill_id)


def test_chat_list_is_per_user():
    _alice_chat()
    assert len(store.list_chats(alice)) == 1
    assert store.list_chats(bob) == []


def test_cannot_open_another_users_chat():
    _, chat_id = _alice_chat()
    assert store.get_chat(alice, chat_id) is not None
    assert store.get_chat(bob, chat_id) is None


def test_cannot_create_chat_on_another_users_bill():
    bill_id, _ = store.add_bill(alice, "a.pdf", PDF_A)
    with pytest.raises(KeyError):
        store.create_chat(bob, bill_id)
    assert store.list_chats(bob) == []


def test_messages_are_per_user():
    _, chat_id = _alice_chat()
    store.add_message(alice, chat_id, "user", "my secret question")
    assert store.get_messages(bob, chat_id) == []
    with pytest.raises(KeyError):
        store.add_message(bob, chat_id, "user", "injected")
    assert len(store.get_messages(alice, chat_id)) == 1


def test_cannot_rename_or_delete_another_users_chat():
    _, chat_id = _alice_chat()
    store.rename_chat(bob, chat_id, "hacked")  # does nothing
    assert store.get_chat(alice, chat_id)["title"] == store.DEFAULT_TITLE
    assert store.delete_chat(bob, chat_id) is False
    assert store.get_chat(alice, chat_id) is not None


def test_two_chats_about_one_bill_keep_separate_messages():
    bill_id, first = _alice_chat()
    second = store.create_chat(alice, bill_id)
    store.add_message(alice, first, "user", "question in chat one")
    assert store.get_messages(alice, second) == []
    assert len(store.list_chats(alice)) == 2


def test_first_question_names_the_chat():
    _, chat_id = _alice_chat()
    store.add_message(alice, chat_id, "user", "  When is   my bill due?  ")
    assert store.get_chat(alice, chat_id)["title"] == "When is my bill due?"
    store.add_message(alice, chat_id, "user", "second question")
    assert (
        store.get_chat(alice, chat_id)["title"] == "When is my bill due?"
    )  # unchanged


def test_long_title_is_shortened():
    assert store.make_title("x" * 100).endswith("…")
    assert len(store.make_title("x" * 100)) == 41


def test_rename_chat():
    _, chat_id = _alice_chat()
    store.rename_chat(alice, chat_id, "  July bill  ")
    assert store.get_chat(alice, chat_id)["title"] == "July bill"
    with pytest.raises(ValueError):
        store.rename_chat(alice, chat_id, "   ")


def test_chats_are_listed_most_recent_first():
    bill_id, first = _alice_chat()
    second = store.create_chat(alice, bill_id)
    assert [c["chat_id"] for c in store.list_chats(alice)] == [second, first]
    store.add_message(alice, first, "user", "bump")
    with store._connect() as conn:  # make "first" clearly newer than "second"
        conn.execute(
            "UPDATE chats SET updated_at = '2999-01-01T00:00:00' WHERE chat_id = ?",
            (first,),
        )
    assert [c["chat_id"] for c in store.list_chats(alice)] == [first, second]


def test_delete_chat_removes_its_messages():
    _, chat_id = _alice_chat()
    store.add_message(alice, chat_id, "user", "hi")
    assert store.delete_chat(alice, chat_id) is True
    assert store.get_chat(alice, chat_id) is None
    assert store.get_messages(alice, chat_id) == []


def test_delete_bill_removes_its_chats_and_returns_their_ids():
    bill_id, first = _alice_chat()
    second = store.create_chat(alice, bill_id)
    other_bill, _ = store.add_bill(alice, "b.pdf", PDF_B)
    keep = store.create_chat(alice, other_bill)
    store.add_message(alice, first, "user", "hi")
    assert sorted(store.delete_bill(alice, bill_id)) == sorted([first, second])
    assert [c["chat_id"] for c in store.list_chats(alice)] == [keep]
    assert store.get_messages(alice, first) == []


def test_bill_list_counts_chats():
    bill_id, _ = _alice_chat()
    store.create_chat(alice, bill_id)
    assert store.list_bills(alice)[0]["chat_count"] == 2


def test_delete_user_data():
    _, chat_id = _alice_chat()
    store.add_message(alice, chat_id, "user", "hi")
    other, _ = store.add_bill(bob, "b.pdf", PDF_B)
    bob_chat = store.create_chat(bob, other)
    assert store.delete_user_data(alice) == [chat_id]
    assert store.list_bills(alice) == [] and store.list_chats(alice) == []
    assert not (store.USERS_DIR / alice).exists()
    assert store.get_chat(bob, bob_chat) is not None


# -------------------------------------------------------------- migration
def test_old_messages_become_one_chat_per_bill():
    """A database from before chats existed (messages stored per bill) keeps its history."""
    bill_id, _ = store.add_bill(alice, "a.pdf", PDF_A)
    with store._connect() as conn:  # rebuild the OLD messages table, without chat_id
        conn.execute("DROP TABLE messages")
        conn.execute("DROP TABLE chats")
        conn.execute(
            "CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, "
            "bill_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        rows = [
            (alice, bill_id, "user", "When is my due date?", "2026-01-01T10:00:00"),
            (alice, bill_id, "assistant", "15 Jan", "2026-01-01T10:00:05"),
            (alice, "ffffffffffff", "user", "orphan message", "2026-01-01T10:00:09"),
        ]
        conn.executemany(
            "INSERT INTO messages (user_id, bill_id, role, content, created_at) VALUES (?,?,?,?,?)",
            rows,
        )

    store.init_db()
    store.init_db()  # running it twice must change nothing

    chats = store.list_chats(alice)
    assert len(chats) == 1
    chat = chats[0]
    assert chat["chat_id"] == bill_id  # same id, so the agent's saved memory carries on
    assert chat["title"] == "When is my due date?"
    assert [m["content"] for m in store.get_messages(alice, bill_id)] == [
        "When is my due date?",
        "15 Jan",
    ]
    with store._connect() as conn:
        leftover = conn.execute(
            "SELECT COUNT(*) FROM messages WHERE content = 'orphan message'"
        ).fetchone()[0]
    assert leftover == 0  # messages of a missing bill are dropped
