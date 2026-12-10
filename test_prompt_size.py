"""Offline test of what is really sent to the model. Run:  pytest -q test_prompt_size.py

A fake Groq server records every request, so no API key or internet is needed.
Checks: the bill is sent once per request, the bill text is not altered, and one
user's questions never show up in another user's request.
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

os.environ.setdefault("AGNO_TELEMETRY", "false")

import bill_rag  # noqa: E402

PROBE = "ACCOUNT NO 1234567"
BILL = (
    f"{PROBE}\nDue date 15 Jan 2027\n"
    "Pay $$ 5,000 {not_a_placeholder} ${also_not}\n" + "line of bill text\n" * 40
)
QUESTIONS = [
    "What is my due date?",
    "What is my account number?",
    "What is my amount payable?",
]


class _Handler(BaseHTTPRequestHandler):
    requests: list = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).requests.append(body["messages"])
        reply = json.dumps(
            {
                "id": "x",
                "object": "chat.completion",
                "created": 0,
                "model": "fake",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "fake answer"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 1,
                    "completion_tokens": 1,
                    "total_tokens": 2,
                },
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, *args):
        pass


@pytest.fixture
def sent(tmp_path, monkeypatch):
    """Every list of messages the model received, in order."""
    _Handler.requests = []
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"

    real_groq = bill_rag.Groq
    monkeypatch.setattr(
        bill_rag,
        "Groq",
        lambda **kw: real_groq(base_url=url, **{**kw, "api_key": "test"}),
    )
    monkeypatch.setattr(bill_rag, "BASE_DIR", tmp_path)  # keep agent_sessions.db in tmp
    yield _Handler.requests
    server.shutdown()


def _text(message: dict) -> str:
    content = message.get("content")
    return content if isinstance(content, str) else json.dumps(content)


def _ask(question, user_id="u1", chat_id="aaaaaaaaaaaa", bill=BILL):
    return bill_rag.ask(None, bill, question, user_id=user_id, chat_id=chat_id)


def test_bill_is_sent_once_per_request(sent):
    for q in QUESTIONS:
        _ask(q)
    assert len(sent) == 3
    for messages in sent:
        assert sum(_text(m).count(PROBE) for m in messages) == 1
        assert PROBE in _text(next(m for m in messages if m["role"] == "system"))
        assert not any(PROBE in _text(m) for m in messages if m["role"] == "user")


def test_history_does_not_grow_with_the_bill(sent):
    for q in QUESTIONS:
        _ask(q)
    size = [len(json.dumps(m)) for m in sent]
    assert (
        size[2] - size[0] < len(BILL) / 2
    )  # history adds a short Q&A, not another bill


def test_bill_text_is_not_altered(sent):
    _ask(QUESTIONS[0])
    system = _text(next(m for m in sent[0] if m["role"] == "system"))
    assert "Pay $$ 5,000 {not_a_placeholder} ${also_not}" in system


def test_other_users_questions_never_leak(sent):
    _ask("SECRET-QUESTION-OF-USER-ONE", user_id="u1", chat_id="aaaaaaaaaaaa")
    _ask(
        "hello from user two", user_id="u2", chat_id="aaaaaaaaaaaa"
    )  # same chat id, other user
    second_request = json.dumps(sent[1])
    assert "SECRET-QUESTION-OF-USER-ONE" not in second_request
    assert "fake answer" not in second_request  # u1's reply isn't replayed to u2 either


def test_same_user_other_chat_has_separate_history(sent):
    _ask("QUESTION-IN-CHAT-ONE", user_id="u1", chat_id="aaaaaaaaaaaa")
    _ask("question in chat two", user_id="u1", chat_id="bbbbbbbbbbbb")
    assert "QUESTION-IN-CHAT-ONE" not in json.dumps(sent[1])
