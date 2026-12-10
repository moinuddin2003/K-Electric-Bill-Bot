"""End-to-end tests of the Streamlit screens (no browser, no API key, no OCR).

Run:  pytest -q test_app_flow.py
"""

import sys
import types
from pathlib import Path

import pytest
import streamlit_authenticator as stauth
import yaml
from streamlit.testing.v1 import AppTest

import auth
import bill_rag
import bill_store as store

APP = str(Path(__file__).resolve().parent / "app.py")
alice = store.make_user_id("alice")
bob = store.make_user_id("bob")


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "data" / "bills.db")
    monkeypatch.setattr(store, "USERS_DIR", tmp_path / "data" / "users")
    monkeypatch.setattr(store, "pdf_to_markdown", lambda p: f"# bill {p.name}")
    monkeypatch.setattr(bill_rag, "BASE_DIR", tmp_path)

    cfg = tmp_path / "auth_config.yaml"
    cfg.write_text(
        yaml.safe_dump(
            {
                "cookie": {"name": "t", "key": "k" * 32, "expiry_days": 1},
                "credentials": {
                    "usernames": {
                        name: {
                            "email": f"{name}@x.com",
                            "first_name": name.title(),
                            "last_name": "T",
                            "password": stauth.Hasher.hash("Passw0rd!x"),
                            "roles": None,
                            "logged_in": False,
                        }
                        for name in ("alice", "bob")
                    }
                },
            }
        )
    )
    monkeypatch.setattr(auth, "CONFIG_PATH", cfg)

    stub = types.ModuleType("knowledge_base")  # real one needs Ollama / LanceDB
    stub.load_knowledge = lambda: None
    monkeypatch.setitem(sys.modules, "knowledge_base", stub)

    asked = []

    def fake_ask(knowledge, bill_text, question, user_id, chat_id):
        asked.append((user_id, chat_id, question))
        return f"ANSWER to {question}"

    monkeypatch.setattr(bill_rag, "ask", fake_ask)
    store.init_db()
    return asked


def run_as(username=None):
    at = AppTest.from_file(APP, default_timeout=30)
    if username:
        at.session_state["authentication_status"] = True
        at.session_state["username"] = username
        at.session_state["name"] = username.title()
        at.session_state["logout"] = None
    return at.run()


def button(at, label):
    return next(b for b in at.button if b.label == label)


def has_text(at, text):
    parts = (
        [m.value for m in at.markdown]
        + [e.value for e in at.error]
        + [c.value for c in at.caption]
    )
    return any(text in p for p in parts)


def test_logged_out_user_sees_only_the_login_page():
    at = run_as()
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Log in", "Create account"]
    assert not at.sidebar.button


def test_new_chat_screen_is_shown_after_login():
    at = run_as("alice")
    assert not at.exception
    assert [b.label for b in at.sidebar.button] == ["New chat"]


def test_start_chat_from_saved_bill_then_ask_a_suggestion(env):
    bill_id, _ = store.add_bill(alice, "nov.pdf", b"%PDF-1.4 nov")
    at = run_as("alice")
    button(at, "Start chat").click().run()
    assert not at.exception
    chats = store.list_chats(alice)
    assert len(chats) == 1 and chats[0]["bill_id"] == bill_id
    assert has_text(at, "Try asking")

    button(at, "When is my bill due?").click().run()
    assert not at.exception
    assert env == [(alice, chats[0]["chat_id"], "When is my bill due?")]
    msgs = store.get_messages(alice, chats[0]["chat_id"])
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[1]["content"] == "ANSWER to When is my bill due?"
    assert store.get_chat(alice, chats[0]["chat_id"])["title"] == "When is my bill due?"
    assert any(
        "When is my bill due?" == b.label for b in at.sidebar.button
    )  # sidebar shows the title


def test_typed_question_is_answered_and_saved(env):
    store.add_bill(alice, "nov.pdf", b"%PDF-1.4 nov")
    at = run_as("alice")
    button(at, "Start chat").click().run()
    at.chat_input[0].set_value("Meter number kya hai?").run()
    assert not at.exception
    chat_id = store.list_chats(alice)[0]["chat_id"]
    assert [m["content"] for m in store.get_messages(alice, chat_id)] == [
        "Meter number kya hai?",
        "ANSWER to Meter number kya hai?",
    ]


def test_failure_shows_a_friendly_message_not_the_exception(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("SECRET-API-KEY-LEAK")

    monkeypatch.setattr(bill_rag, "ask", boom)
    store.add_bill(alice, "nov.pdf", b"%PDF-1.4 nov")
    at = run_as("alice")
    button(at, "Start chat").click().run()
    at.chat_input[0].set_value("hello").run()
    chat_id = store.list_chats(alice)[0]["chat_id"]
    reply = store.get_messages(alice, chat_id)[-1]["content"]
    assert "couldn't get an answer" in reply and "SECRET" not in reply


def test_another_user_never_sees_my_chats():
    store.add_bill(alice, "nov.pdf", b"%PDF-1.4 nov")
    chat_id = store.create_chat(alice, store.list_bills(alice)[0]["bill_id"])
    store.add_message(alice, chat_id, "user", "alice private question")
    at = run_as("bob")
    assert not at.exception
    assert [b.label for b in at.sidebar.button] == ["New chat"]
    assert not has_text(at, "alice private question")


def test_stale_or_foreign_chat_id_falls_back_to_new_chat_screen():
    store.add_bill(alice, "nov.pdf", b"%PDF-1.4 nov")
    chat_id = store.create_chat(alice, store.list_bills(alice)[0]["bill_id"])
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["authentication_status"] = True
    at.session_state["username"] = "bob"  # bob tries to open alice's chat
    at.session_state["name"] = "Bob"
    at.session_state["logout"] = None
    at.session_state["app_active_chat"] = chat_id
    at.run()
    assert not at.exception
    assert at.session_state["app_active_chat"] is None
    assert not at.chat_input  # the new-chat screen, not alice's conversation


def test_logout_returns_to_login_and_clears_app_state():
    store.add_bill(alice, "nov.pdf", b"%PDF-1.4 nov")
    at = run_as("alice")
    button(at, "Start chat").click().run()
    assert at.session_state["app_active_chat"] is not None
    button(at, "Log out").click().run()
    assert not at.exception
    assert not at.session_state["authentication_status"]
    assert "app_active_chat" not in at.session_state
    assert [t.label for t in at.tabs] == ["Log in", "Create account"]
