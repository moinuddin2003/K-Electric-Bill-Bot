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
    store.delete_bill(bob, bill_id)  # silently does nothing
    assert len(store.list_bills(alice)) == 1
    assert "markdown" in store.read_bill_markdown(alice, bill_id)


def test_messages_are_per_user():
    bill_id, _ = store.add_bill(alice, "a.pdf", PDF_A)
    store.add_message(alice, bill_id, "user", "my secret question")
    assert store.get_messages(bob, bill_id) == []
    with pytest.raises(KeyError):
        store.add_message(bob, bill_id, "user", "injected")
    assert len(store.get_messages(alice, bill_id)) == 1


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
        store.add_bill(bad, "a.pdf", PDF_A)


@pytest.mark.parametrize("bad", ["../../etc/passwd", "short", "ZZZZZZZZZZZZ", ""])
def test_bad_bill_ids_rejected(bad):
    with pytest.raises(ValueError):
        store.read_bill_markdown(alice, bad)
    with pytest.raises(ValueError):
        store.delete_bill(alice, bad)


def test_upload_validation():
    with pytest.raises(ValueError):
        store.add_bill(alice, "x.pdf", b"not a pdf")
    with pytest.raises(ValueError):
        store.add_bill(alice, "big.pdf", b"%PDF" + b"0" * store.MAX_PDF_BYTES)


def test_user_ids_do_not_collide():
    assert store.make_user_id("Moin") != store.make_user_id("moin")
    assert store.make_user_id("a@b.com") != store.make_user_id("ab.com")
    assert store.make_user_id("moin") == store.make_user_id("moin")  # stable


def test_delete_user_data():
    bill_id, _ = store.add_bill(alice, "a.pdf", PDF_A)
    store.add_message(alice, bill_id, "user", "hi")
    other, _ = store.add_bill(bob, "b.pdf", PDF_B)
    store.delete_user_data(alice)
    assert store.list_bills(alice) == []
    assert not (store.USERS_DIR / alice).exists()
    assert len(store.list_bills(bob)) == 1 and other