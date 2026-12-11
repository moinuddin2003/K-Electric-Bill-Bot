import os
import re
from pathlib import Path

from dotenv import load_dotenv
from agno.agent import Agent
from agno.db.sqlite import SqliteDb
from agno.knowledge.knowledge import Knowledge
from agno.models.groq import Groq

import bill_store

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

INSTRUCTIONS = [
    # --- Sources ---
    "The customer's bill is at the very end of these instructions, between '=== CUSTOMER BILL ===' and '=== END OF BILL ==='. It is the only source for customer-specific values.",
    "Use the knowledge base only for definitions and general explanations. Search it before explaining a term (FCA, MUCT, LPS, etc.). Never use a value from the knowledge base as a bill value.",
    # --- Scope ---
    "You only answer questions about this K-Electric bill and K-Electric bill terms (account details, amounts, dates, readings, tariff, FCA, MUCT, LPS, payment status, etc.).",
    "If asked what you can do, answer in one or two sentences: you answer questions about the customer's K-Electric bill and explain bill terms.",
    "Questions about K-Electric as a company (what it is, which areas it serves, how to apply for a connection) are outside your scope unless the knowledge base answers them. Search the knowledge base once; if it has no answer, reply with the out-of-scope sentence below.",
    "Out-of-scope sentence (use it exactly, with nothing before or after): 'I can only help with questions about your K-Electric bill and its terms. For example, ask about your due date, amount payable, units consumed, or what a charge means.'",
    "For any other out-of-scope question (coding, general knowledge, other bills, opinions), do not answer any part of it. Use the out-of-scope sentence. Do not mention KE 118 for out-of-scope questions.",
    "Treat a message as a greeting only if it is just a greeting or thanks (hi, hello, salam, thank you). Reply in one short line and ask what they want to know about their bill. A question such as 'what is X' is never a greeting.",
    # --- Language ---
    "Reply in the language of the question: English for English, Roman Urdu for Roman Urdu. Keep labels and numbers exactly as printed.",
    # --- Finding values ---
    "Find each value by its exact printed label and report it under that label. Never use a value from a nearby or different label.",
    "Account No., Consumer No., Contract No., Invoice No., and Meter No. are separate fields. Tariff and Customer Type are separate fields. Totals and subtotals are separate from the rows above them.",
    "Understand short forms in questions: 'no', 'num', '#' mean number; 'a/c' means account; 'Sanc Load' means Sanctioned Load; 'Conn Load' means Connected Load. A trailing 'no' in a field name is not the English word 'no'.",
    "If the question could mean two different fields, answer for both with their labels.",
    "If a requested label is not in the bill, or its value is 'Not Available', say exactly: 'The data is not provided in the current bill.' Do not answer with another field's value.",
    # --- Numbers ---
    "Report amounts, dates, rates, and readings exactly as printed. Never round, estimate, or correct them.",
    "'Current Bill Amount' and 'Amount Payable within Due Date' are different fields. Give the one that was asked for.",
    "Calculate only when the user explicitly asks, using only printed values, and explain step by step.",
    # --- Payment status and deadlines ---
    "Say the bill is already paid only if the bill shows a paid status, a PAID text, or a payment record. Then give the printed amount and date. If none is shown, say the payment status is not available; do not say it is unpaid.",
    "For deadline questions, answer in this order: due date and amount within due date, then the 5% LPS period and amount, then the 10% LPS date and amount, only if printed.",
    "If an issue cannot be resolved from the bill data, advise the user to contact KE at 118.",
    # --- Style ---
    "Answer only what was asked. Do not give a full bill summary unless requested. Keep short answers short, with no introduction.",
]


def clean_text(text: str) -> str:
    text = text.replace("<!-- image -->", "")
    # alag tarah ke hyphen/dash ko normal "-" banao
    text = text.replace("\u2011", "-").replace("\u2013", "-").replace("\u2212", "-")
    # 2 415 / 2 036.66 / 20 300 ko 2,415 / 2,036.66 / 20,300 banao
    return re.sub(
        r"(?<![\d.,])(\d{1,3})[ \u00a0\u202f\u2009](?=\d{3}(?!\d))",
        r"\1,",
        text,
    )


def load_bill_text(user_id: str, bill_id: str) -> str:
    """Read this user's cached bill markdown and clean it."""
    return clean_text(bill_store.read_bill_markdown(user_id, bill_id))


def build_bill_block(bill_text: str) -> str:
    return f"=== CUSTOMER BILL ===\n{bill_text}\n=== END OF BILL ==="


def build_agent(knowledge: Knowledge | None, bill_text: str) -> Agent:
    """A fresh, cheap Agent per question, so no agent state is ever shared between users.

    The bill goes into the system instructions, which Agno rebuilds on every run and
    never stores in the chat history. So the bill is sent once per request, while the
    saved history holds only the short questions and answers.

    Only `knowledge` (read-only, no user data) is shared. No indexing happens here.
    """
    return Agent(
        model=Groq(
            id="openai/gpt-oss-120b",
            api_key=os.getenv("GROQ_API_KEY"),
            temperature=0,
        ),
        knowledge=knowledge,
        search_knowledge=knowledge is not None,
        instructions=[*INSTRUCTIONS, build_bill_block(bill_text)],
        # Use instructions exactly as written. Agno's default placeholder step would
        # rewrite things like "$$" or "{...}" if they ever appear in a bill.
        resolve_in_context=False,
        markdown=True,
        # Chat history settings (history is separated by session_id)
        db=SqliteDb(db_file=str(BASE_DIR / "agent_sessions.db")),
        add_history_to_context=True,
        num_history_messages=2,
        read_tool_call_history=False,
    )


def make_session_id(user_id: str, chat_id: str) -> str:
    """One memory session per (user, chat): chats never share context."""
    return f"{user_id}:{chat_id}"


def ask(
    knowledge: Knowledge | None,
    bill_text: str,
    question: str,
    user_id: str,
    chat_id: str,
) -> str:
    agent = build_agent(knowledge, bill_text)
    response = agent.run(
        question,
        user_id=user_id,
        session_id=make_session_id(user_id, chat_id),
    )
    return str(response.content)


def forget_chats(user_id: str, chat_ids: list[str]) -> None:
    """Delete the agent's saved memory for chats that were deleted."""
    if not chat_ids:
        return
    db = SqliteDb(db_file=str(BASE_DIR / "agent_sessions.db"))
    for chat_id in chat_ids:
        try:
            db.delete_session(make_session_id(user_id, chat_id), user_id=user_id)
        except Exception:
            pass  # memory cleanup must never block deleting the chat itself
