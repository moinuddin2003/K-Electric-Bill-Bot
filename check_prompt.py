"""Check how many times the bill is sent to the model.

Run from the project folder (next to bill_rag.py):

    python check_prompt.py data/raw/ke_bill.md

Use any bill markdown file, e.g. one from data/users/<id>/bills/<bill_id>.md.
It asks 3 questions in ONE session (3 real Groq calls) and prints, for each
question, how many messages were sent and how many times the bill appears.
"""
import sys
import uuid
from pathlib import Path

from bill_rag import build_agent, build_prompt, clean_text
from knowledge_base import load_knowledge

if len(sys.argv) != 2:
    raise SystemExit("Usage: python check_prompt.py <bill.md>")

bill = clean_text(Path(sys.argv[1]).read_text(encoding="utf-8"))
agent = build_agent(load_knowledge())
session_id = "check-" + uuid.uuid4().hex[:8]  # fresh session, doesn't touch real chats

questions = [
    "What is my due date?",
    "What is my amount payable within due date?",
    "What is my account number?",
]

for i, question in enumerate(questions, start=1):
    response = agent.run(
        build_prompt(bill, question), user_id="check", session_id=session_id
    )
    messages = response.messages or []
    texts = [str(getattr(m, "content", "") or "") for m in messages]
    bill_count = sum(t.count("=== CUSTOMER BILL ===") for t in texts)
    print(
        f"Question {i}: {len(messages)} messages sent, "
        f"bill appears {bill_count} time(s), ~{sum(len(t) for t in texts)} characters"
    )
    for m, t in zip(messages, texts):
        print(f"    {getattr(m, 'role', '?'):10} {len(t):6} chars")