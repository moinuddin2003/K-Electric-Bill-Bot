import logging
from datetime import date, datetime

import streamlit as st

import bill_store as store
import ui
from auth import require_login
from bill_rag import ask_stream, forget_chats, load_bill_text
from knowledge_base import load_knowledge

st.set_page_config(
    page_title="K-Electric Bill Bot",
    page_icon="⚡",
    layout="centered",
    initial_sidebar_state="auto",
)
ui.apply_theme(st.session_state.get("app_theme") or "Auto")
store.init_db()

# Shows the login page (and stops) until the user is authenticated, then draws the
# account menu. user_id comes from the login, never from anything typed in the UI.
user_id = require_login()

log = logging.getLogger("bill_bot")
logging.getLogger("bill_rag").setLevel(logging.INFO)

# Every session_state key of this app starts with "app_" (cleared on logout, see auth.py)
ACTIVE = "app_active_chat"  # chat_id being shown, or None for the "new chat" screen

SUGGESTIONS = [
    ("When is my bill due?", ":material/event:"),
    ("What is my amount payable?", ":material/payments:"),
    ("How many units did I consume?", ":material/bolt:"),
    ("FCA kya hota hai?", ":material/help:"),
]


@st.cache_resource  # only the read-only knowledge connection is shared (it holds no user data)
def get_knowledge_base():
    return load_knowledge()


@st.cache_data(show_spinner=False)  # cache key = (user_id, bill_id), so it is user-wise
def get_bill(user_id: str, bill_id: str) -> str:
    return load_bill_text(user_id, bill_id)


try:
    knowledge = get_knowledge_base()
except Exception as e:
    st.error(str(e))
    st.stop()

if flash := st.session_state.pop("app_flash", None):
    st.toast(flash)


# ------------------------------------------------------------------ actions
def open_chat(chat_id: str | None) -> None:
    st.session_state[ACTIVE] = chat_id


def start_chat(bill_id: str) -> None:
    st.session_state[ACTIVE] = store.create_chat(user_id, bill_id)


def ask_suggestion(text: str) -> None:
    st.session_state["app_pending_q"] = text


@st.dialog("Rename chat")
def rename_dialog(chat_id: str, current: str) -> None:
    new_name = st.text_input(
        "Chat name", value=current, max_chars=store.MAX_TITLE_CHARS
    )
    cancel, save = st.columns(2)
    if cancel.button("Cancel", use_container_width=True):
        st.rerun()
    if save.button("Save", type="primary", use_container_width=True):
        try:
            store.rename_chat(user_id, chat_id, new_name)
        except ValueError as e:
            st.error(str(e))
            return
        st.rerun()


@st.dialog("Delete chat?")
def delete_chat_dialog(chat_id: str, title: str) -> None:
    st.write(f"**{title}** will be permanently deleted.")
    cancel, confirm = st.columns(2)
    if cancel.button("Cancel", use_container_width=True):
        st.rerun()
    if confirm.button("Delete", type="primary", use_container_width=True):
        if store.delete_chat(user_id, chat_id):
            forget_chats(user_id, [chat_id])
        if st.session_state.get(ACTIVE) == chat_id:
            st.session_state[ACTIVE] = None
        st.rerun()


# ------------------------------------------------------------------ sidebar
def _group_label(updated_at: str) -> str:
    days = (date.today() - datetime.fromisoformat(updated_at).date()).days
    if days <= 0:
        return "Today"
    if days == 1:
        return "Yesterday"
    if days <= 7:
        return "Previous 7 days"
    return "Older"


def render_sidebar(chats: list[dict], active_id: str | None) -> None:
    with st.sidebar:
        st.html(ui.brand())
        st.button(
            "New chat",
            icon=":material/edit_square:",
            type="primary",
            use_container_width=True,
            key="app_new_chat",
            on_click=open_chat,
            args=(None,),
        )

        if not chats:
            st.html('<div class="app-empty">Your chats will appear here.</div>')
            return

        query = (
            st.text_input(
                "Search chats",
                key="app_search",
                placeholder="Search chats",
                icon=":material/search:",
                label_visibility="collapsed",
            )
            .strip()
            .lower()
        )
        shown = [c for c in chats if query in c["title"].lower()] if query else chats
        if not shown:
            st.html('<div class="app-empty">No chats match your search.</div>')

        last_group = None
        for chat in shown:
            group = _group_label(chat["updated_at"])
            if group != last_group:
                st.html(f'<div class="app-group">{group}</div>')
                last_group = group

            chat_id = chat["chat_id"]
            is_active = chat_id == active_id
            row_key = f"app_row{'active' if is_active else ''}_{chat_id}"
            with st.container(key=row_key):
                title_col, menu_col = st.columns([6, 1], vertical_alignment="center")
                title_col.button(
                    chat["title"],
                    key=f"app_open_{chat_id}",
                    help=chat["filename"],
                    type="tertiary",
                    use_container_width=True,
                    on_click=open_chat,
                    args=(chat_id,),
                )
                with menu_col.popover(
                    ":material/more_horiz:", use_container_width=True
                ):
                    if st.button(
                        "Rename",
                        icon=":material/edit:",
                        key=f"app_rn_{chat_id}",
                        type="tertiary",
                        use_container_width=True,
                    ):
                        rename_dialog(chat_id, chat["title"])
                    if st.button(
                        "Delete",
                        icon=":material/delete:",
                        key=f"app_del_{chat_id}",
                        type="tertiary",
                        use_container_width=True,
                    ):
                        delete_chat_dialog(chat_id, chat["title"])


# ------------------------------------------------------------------ new chat screen
def _bill_label(bill: dict) -> str:
    uploaded = datetime.fromisoformat(bill["uploaded_at"]).strftime("%d %b %Y")
    return f"{bill['filename']}  ·  {uploaded}"


def render_upload_card() -> None:
    n = st.session_state.setdefault("app_uploader_n", 0)
    with st.container(border=True):
        st.html(ui.card_title(
            "Upload a bill",
            "One PDF or up to two PNG/JPG images of the same bill. 10 MB each.",
        ))
        uploaded = st.file_uploader(
            "Upload a bill",
            type=["pdf", "png", "jpg", "jpeg"],
            accept_multiple_files=True,
            key=f"app_uploader_{n}",
            label_visibility="collapsed",
        )
        if not uploaded:
            return
        if len(uploaded) > store.MAX_IMAGE_PAGES:
            st.error("Upload one PDF or up to two images.")
            return
        if len(uploaded) > 1 and any(f.name.lower().endswith(".pdf") for f in uploaded):
            st.error("Upload one PDF or images, not both.")
            return

        st.caption("For images, add the front page first and the back page second.")
        if not st.button("Read bill", type="primary", key="app_read_bill",
                         use_container_width=True):
            return

        with st.spinner("Reading your bill..."):
            try:
                bill_id, is_new = store.add_bill_pages(
                    user_id, [(f.name, f.getvalue()) for f in uploaded]
                )
            except Exception as e:
                st.error(f"Could not read this bill: {e}")
                return

        # Old OCR may have been refreshed for an existing bill.
        get_bill.clear()
        start_chat(bill_id)
        st.session_state["app_uploader_n"] = n + 1
        st.session_state["app_flash"] = (
            "Bill saved." if is_new else "Saved bill loaded."
        )
        st.rerun()


def render_saved_bills_card(bills: list[dict]) -> None:
    labels = {b["bill_id"]: _bill_label(b) for b in bills}
    with st.container(border=True):
        st.html(
            ui.card_title(
                "Use a saved bill", "Start a fresh chat about a bill you already added."
            )
        )
        choice = st.selectbox(
            "Saved bills",
            list(labels),
            format_func=labels.get,
            key="app_bill_choice",
            label_visibility="collapsed",
        )
        start_col, delete_col = st.columns([4, 1])
        start_col.button(
            "Start chat",
            icon=":material/chat:",
            type="primary",
            use_container_width=True,
            on_click=start_chat,
            args=(choice,),
        )
        chosen = next(b for b in bills if b["bill_id"] == choice)
        with delete_col.popover(
            ":material/delete:", use_container_width=True, help="Delete bill"
        ):
            st.write(f"Delete **{chosen['filename']}**?")
            n_chats = chosen["chat_count"]
            if n_chats:
                st.caption(
                    f"This also deletes {n_chats} chat{'s' if n_chats != 1 else ''} about it."
                )
            if st.button(
                "Delete bill",
                type="primary",
                use_container_width=True,
                key="app_del_bill",
            ):
                forget_chats(user_id, store.delete_bill(user_id, choice))
                get_bill.clear()
                st.session_state.pop("app_bill_choice", None)
                st.session_state["app_flash"] = "Bill deleted."
                st.rerun()


def render_new_chat() -> None:
    first_name = (st.session_state.get("name") or "there").split()[0]
    st.html(
        ui.home_hero(
            first_name,
            "What would you like to know about your bill?",
            "Upload a K-Electric bill, then ask in English or Roman Urdu.",
        )
    )
    render_upload_card()
    bills = store.list_bills(user_id)
    if bills:
        render_saved_bills_card(bills)
    st.html(ui.examples("Questions you can ask", [text for text, _ in SUGGESTIONS]))


# ------------------------------------------------------------------ chat screen
def _avatar(role: str) -> str:
    return ":material/bolt:" if role == "assistant" else ":material/person:"


def render_chat(chat: dict) -> None:
    chat_id = chat["chat_id"]
    st.html(ui.page_header(chat["title"], chat["filename"]))

    messages = store.get_messages(user_id, chat_id)
    pending = st.session_state.pop("app_pending_q", None)

    for msg in messages:
        with st.chat_message(msg["role"], avatar=_avatar(msg["role"])):
            st.markdown(msg["content"])

    if not messages and not pending:
        st.caption("Try asking")
        with st.container(key="app_suggestions"):
            for row in (SUGGESTIONS[:2], SUGGESTIONS[2:]):
                for col, (text, icon) in zip(st.columns(2), row):
                    col.button(
                        text,
                        icon=icon,
                        key=f"app_sugg_{text}",
                        use_container_width=True,
                        on_click=ask_suggestion,
                        args=(text,),
                    )

    question = st.chat_input("Ask about your bill...") or pending
    if not question:
        return

    store.add_message(user_id, chat_id, "user", question)
    with st.chat_message("user", avatar=_avatar("user")):
        st.markdown(question)
    with st.chat_message("assistant", avatar=_avatar("assistant")):
        output = st.empty()
        try:
            with output.container():
                answer = st.write_stream(
                    ask_stream(
                        knowledge,
                        get_bill(user_id, chat["bill_id"]),
                        question,
                        user_id=user_id,
                        chat_id=chat_id,
                    )
                )
        except Exception:
            log.exception("Could not answer a question")
            answer = "Sorry, I couldn't get an answer just now. Please try again in a moment."
            output.markdown(answer)
    store.add_message(user_id, chat_id, "assistant", answer)
    st.rerun()  # refresh the sidebar: new title, chat moves to the top


# ------------------------------------------------------------------ page
chats = store.list_chats(user_id)
active_id = st.session_state.get(ACTIVE)
active_chat = store.get_chat(user_id, active_id) if active_id else None
if active_id and active_chat is None:  # deleted or stale
    st.session_state[ACTIVE] = active_id = None

render_sidebar(chats, active_id)
if active_chat:
    render_chat(active_chat)
else:
    render_new_chat()
