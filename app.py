import streamlit as st

import bill_store as store
from auth import require_login
from bill_rag import ask, load_bill_text
from knowledge_base import load_knowledge

st.set_page_config(page_title="K-Electric Bill Bot", page_icon="⚡")
st.title("⚡ K-Electric Bill Bot")

store.init_db()

# Stops here (shows Log in / Register) until the user is authenticated.
# user_id comes from the login, never from anything the user can type in the chat UI.
user_id = require_login()

st.caption("Upload your bill, then ask your question in English or Roman Urdu.")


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

sel_key = f"selected_bill_{user_id}"

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("Upload a bill")
    uploaded = st.file_uploader("PDF bill", type=["pdf"], key=f"uploader_{user_id}")

    # process each uploaded file only once (Streamlit reruns on every click)
    if uploaded is not None:
        marker = (user_id, uploaded.file_id)
        if st.session_state.get("last_upload") != marker:
            st.session_state["last_upload"] = marker
            with st.spinner("Reading your bill (OCR can take a minute)..."):
                try:
                    new_id, is_new = store.add_bill(
                        user_id, uploaded.name, uploaded.getvalue()
                    )
                except Exception as e:
                    st.error(f"Could not read this PDF: {e}")
                else:
                    st.session_state[sel_key] = new_id
                    if is_new:
                        st.success("Bill saved.")
                    else:
                        st.info("You already uploaded this bill. Loaded from cache.")

    bills = store.list_bills(user_id)
    if bills:
        ids = [b["bill_id"] for b in bills]
        labels = {
            b["bill_id"]: f"{b['filename']} ({b['uploaded_at'][:16].replace('T', ' ')})"
            for b in bills
        }
        if st.session_state.get(sel_key) not in ids:
            st.session_state[sel_key] = ids[0]

        st.header("Your bills")
        bill_id = st.selectbox("Chat about", ids, format_func=labels.get, key=sel_key)

        if st.button("Delete this bill"):
            store.delete_bill(user_id, bill_id)
            get_bill.clear()
            st.rerun()

bills = store.list_bills(user_id)
if not bills:
    st.info("Upload a K-Electric bill (PDF) from the sidebar to begin.")
    st.stop()

bill_id = st.session_state[sel_key]

# ------------------------------------------------------------------ chat
for msg in store.get_messages(user_id, bill_id):
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if question := st.chat_input("Your question"):
    store.add_message(user_id, bill_id, "user", question)
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                answer = ask(
                    knowledge,
                    get_bill(user_id, bill_id),
                    question,
                    user_id=user_id,
                    bill_id=bill_id,
                )
            except Exception as e:
                answer = f"Sorry, something went wrong: {e}"
        st.markdown(answer)

    store.add_message(user_id, bill_id, "assistant", answer)
