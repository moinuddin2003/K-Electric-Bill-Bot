# K-Electric Bill Bot

A multi-user chatbot that answers questions about a customer's K-Electric electricity bill. Users sign in, upload a bill as a PDF, and chat about it in English or Roman Urdu. Every account has its own private bills and chat history.

## Contents

- [Features](#features)
- [How it works](#how-it-works)
- [Project structure](#project-structure)
- [Requirements](#requirements)
- [Installation](#installation)
- [Running the app](#running-the-app)
- [Using the app](#using-the-app)
- [Data and storage](#data-and-storage)
- [Security and per-user isolation](#security-and-per-user-isolation)
- [Efficiency: how the bill is sent to the model](#efficiency-how-the-bill-is-sent-to-the-model)
- [Testing](#testing)
- [Configuration](#configuration)
- [Troubleshooting](#troubleshooting)
- [Limitations](#limitations)

## Features

- **Login and registration** with [streamlit-authenticator](https://github.com/mkhorasani/Streamlit-Authenticator). Passwords are stored hashed.
- **PDF and image upload with OCR.** Upload a PDF, or a PNG / JPG photo or screenshot of a bill. It is converted to markdown once with Docling and EasyOCR, then cached on disk. Uploading the same file again skips OCR.
- **Multiple bills per user.** Start a chat from any saved bill, or delete a bill.
- **Multiple chats, ChatGPT-style.** Every chat appears in the sidebar, grouped by Today, Yesterday, Previous 7 days and Older. Search, rename and delete chats. Chats are titled automatically from the first question.
- **Clean interface.** Centered layout, light and dark themes, mobile-friendly sidebar, and an account menu at the top right that holds the name and Log out.
- **Accurate answers.** The full bill is given to the model, and the instructions require values to be reported exactly as printed.
- **Bill-term explanations** (FCA, MUCT, LPS and others) from a separate knowledge base, kept apart from customer data.
- **English and Roman Urdu** replies, matching the language of the question.
- **Automated tests** for per-user isolation, login, the screens, and what is sent to the model. They run offline and need no API key.

## How it works

```
                    ┌─────────────┐
   streamlit run ─► │   app.py    │   Streamlit UI
                    └──────┬──────┘
        ┌──────────────┬───┴──────────┬────────────────┐
        ▼              ▼              ▼                ▼
    auth.py       bill_store.py   bill_rag.py    knowledge_base.py
    (+ ui.py: theme and layout helpers)
    (login)       (bills, chats,  (prompt and    (read-only knowledge
        │          OCR, files)     AI agent)      connection)
        │              ▲              │                ▲
        └──────────────┘              └─► bill_store   │
                                                       │
   run once ──► index_knowledge.py ────────────────────┘
```

**Uploading a bill**

1. The user signs in. `auth.py` returns an internal `user_id`.
2. `bill_store.add_bill()` checks the file (a real PDF, PNG or JPG, judged by its content and not its name, 10 MB or less) and computes its SHA-256 hash.
3. If this user has not uploaded that PDF before, Docling runs OCR once and the markdown is saved under `data/users/<user_id>/bills/`.
4. A row is added to `data/bills.db`.

**Asking a question**

1. The bill markdown for that user and bill is loaded and cleaned.
2. `bill_rag.ask()` builds a **fresh agent** with the bill in its instructions and sends the question to Groq.
3. For definitions of bill terms, the agent can search the knowledge base (LanceDB hybrid search with Ollama embeddings).
4. The answer is shown and stored with `bill_store.add_message()`.

The customer's bill is the only source for customer-specific values. The knowledge base is used only for definitions and general explanations.

## Project structure

```
bill-agent/
├── app.py                    # Streamlit UI: sidebar chat list, new-chat screen, chat
├── ui.py                     # Theme CSS and small HTML helpers
├── auth.py                   # Login / registration, account menu, returns the user_id
├── .streamlit/config.toml    # Theme colours, upload limit, toolbar mode
├── bill_store.py             # Per-user storage: PDFs, OCR cache, bills, chats, messages
├── bill_rag.py               # Agent, instructions, prompt handling
├── knowledge_base.py         # Read-only knowledge-base connection
├── index_knowledge.py        # One-off script that builds the knowledge index
├── check_prompt.py           # Diagnostic: what is sent to the model (uses Groq)
├── ke_bill_knowledge_base.md # Your glossary of bill terms (you provide this)
├── requirements.txt
├── .gitignore
├── .env                      # GROQ_API_KEY (you create this)
├── test_isolation.py         # Per-user isolation tests
├── test_auth_flow.py         # Login and registration tests
├── test_app_flow.py          # Screen tests (new chat, chat, rename, delete)
├── test_prompt_size.py       # Tests of what is sent to the model (offline)
└── data/                     # Created at runtime (see "Data and storage")
```

| File | Responsibility |
|---|---|
| `app.py` | The only file you run. Draws the screens and contains no business logic. |
| `ui.py` | Injects the CSS (sidebar rows, chat bubbles, account menu) and builds the small HTML pieces. |
| `auth.py` | `require_login()` shows Log in / Create account and stops the page until the user is authenticated. After login it draws the account menu (top right) with Log out. |
| `bill_store.py` | Validates IDs, saves PDFs, runs OCR, keeps bills, chats and messages in SQLite, and enforces isolation. |
| `bill_rag.py` | Holds the instructions, cleans bill text, builds a new agent for each question and runs it. |
| `knowledge_base.py` | Connects to the vector index. It never reads files or calls the embedder when opened. |
| `index_knowledge.py` | Splits the glossary into chunks, embeds them and stores them. Run separately from the app. |

## Requirements

- Python 3.10 or newer
- A [Groq](https://console.groq.com) API key
- [Ollama](https://ollama.com) with the `nomic-embed-text` model (used for the knowledge-base index and search)
- Internet access on first run, so Docling and EasyOCR can download their models

## Installation

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate            # macOS / Linux
.venv\Scripts\Activate.ps1           # Windows PowerShell

# 2. Install dependencies
pip install -r requirements.txt

# 3. Pull the embedding model (Ollama must be installed and running)
ollama pull nomic-embed-text
```

Create a `.env` file in the project folder:

```
GROQ_API_KEY=your_groq_api_key
```

Place your glossary of bill terms in the project folder as `ke_bill_knowledge_base.md`.

## Running the app

Build the knowledge-base index once:

```bash
python index_knowledge.py
```

Then start the app:

```bash
streamlit run app.py
```

Run `python index_knowledge.py --reindex` whenever you edit `ke_bill_knowledge_base.md`.

## Using the app

1. Open the **Create account** tab and register. Passwords must be 8-20 characters and include upper case, lower case, a digit and a special character.
2. Open the **Log in** tab and sign in. You stay signed in after a page refresh.
3. On the home screen, **upload a bill** (PDF, PNG or JPG). The first upload can take a minute while OCR runs. A new chat opens automatically.
4. Ask questions, for example:
   - "What is my due date?"
   - "Amount payable within due date?"
   - "FCA kya hota hai?"
5. Use the sidebar: **New chat** starts again, the search box filters chats (press **Enter**), and the **⋯** menu on a chat renames or deletes it. On a phone, open the sidebar with the arrow at the top left.
6. To start a chat on an earlier bill, use **Use a saved bill** on the home screen. The bin icon there deletes a bill and all its chats.
7. Your name at the top right opens the account menu with **Log out**.

## Data and storage

Everything is stored locally. These files are created while the app runs and are excluded by `.gitignore`.

| Path | Contents |
|---|---|
| `auth_config.yaml` | Accounts, hashed passwords and the cookie-signing key. **Keep private and back it up.** |
| `data/bills.db` | SQLite: bills, chats (title, bill, last activity) and on-screen messages |
| `data/users/<user_id>/pdfs/` | Original uploads (PDF, PNG or JPG) |
| `data/users/<user_id>/bills/` | Cached markdown produced by OCR |
| `data/lancedb/` | Knowledge-base vector index |
| `knowledge_contents.db` | Record of what has been indexed |
| `agent_sessions.db` | Agno session memory (the last messages the model sees) |

Older databases upgrade automatically on start: each existing bill becomes one chat with its messages, and the model's memory for it continues. Deleting a chat or a bill also deletes the model's memory for it.

There are two separate chat histories. `data/bills.db` holds what is shown on screen. `agent_sessions.db` holds what the model sees as context.

## Security and per-user isolation

- **Identity comes from the login.** The `user_id` is derived from the authenticated username and cannot be typed into the chat UI. It is `"u"` plus the first 24 characters of the SHA-256 hash of the exact username, so `Moin` and `moin` can never share a folder.
- **Validation before use.** `bill_store` rejects any user ID or bill ID that does not match the expected pattern before it reaches SQL or a file path, which blocks path traversal such as `../../x`.
- **Every query is filtered by `user_id`.** Reading, deleting or writing messages for another user's bill fails or does nothing.
- **Files stay in the owner's folder.** All reads and writes are under `data/users/<user_id>/`.
- **No shared agent state.** A new agent is created for every question. Only the read-only knowledge connection is shared, and it holds no customer data.
- **Separate memory per chat.** The session ID is `<user_id>:<chat_id>`, so no two users, and no two chats, share history. Every chat belongs to one user and one bill, and renaming or deleting checks the owner.
- **Upload checks.** The file type is read from the file's first bytes (PDF, PNG or JPG), so renaming a file does not get it past the check. Files must be 10 MB or smaller.
- **Passwords** are hashed by streamlit-authenticator.

Before a public deployment:

- Serve the app over **HTTPS**.
- Registration is open to anyone and CAPTCHA is off. Restrict signups or enable the CAPTCHA option in `auth.py`.
- Keep `auth_config.yaml` and `.env` out of version control and back them up. If `auth_config.yaml` is lost, every user must register again.

## Efficiency: how the bill is sent to the model

The model has no memory between requests, so the bill must be included in each request. To keep that cost low:

- The bill is placed in the **system instructions**, not in the user message. Agno rebuilds the instructions on every run and does not store them in the chat history, so the bill is sent **once per request**. Putting it in the question would have it saved and replayed, so it would be sent twice.
- The start of each request (rules, then the bill) is identical for the same bill. Groq's automatic **prompt caching** can reuse that part, which lowers cost and rate-limit use. Hits are not guaranteed.
- `resolve_in_context=False` stops Agno's placeholder processing from rewriting characters such as `$$` or `{...}` inside a bill.

To check this on your own setup:

```bash
python check_prompt.py data/raw/ke_bill.md
```

It asks three questions in one session (three real Groq calls) and prints how many times the bill appears in each request, plus input and cached token counts. Use any bill markdown file, for example one from `data/users/<user_id>/bills/`.

## Testing

```bash
pytest -q
```

| File | What it covers |
|---|---|
| `test_isolation.py` | One user cannot list, read, delete or message another user's bills. It also covers duplicate uploads, invalid IDs, upload validation and PNG/JPG bills. |
| `test_auth_flow.py` | Login page, wrong password, successful login and registration with hashed password storage. |
| `test_app_flow.py` | Streamlit screens in a simulated browser: new-chat screen, chat, titles, rename, delete, and falling back safely when a chat does not belong to the user. |
| `test_prompt_size.py` | With a fake Groq server: the bill is sent once per request, the bill text arrives unchanged, and chats are never shared between users or between bills. |

The tests use temporary folders and a fake PDF extractor and model, so they need no API key, no internet and no OCR models.

## Configuration

| Setting | Where |
|---|---|
| Model (`openai/gpt-oss-20b`) and temperature | `build_agent()` in `bill_rag.py` |
| Behaviour and answer rules | `INSTRUCTIONS` in `bill_rag.py` |
| Chat memory (`add_history_to_context`, `num_history_messages`) | `build_agent()` in `bill_rag.py` |
| Maximum PDF size (`MAX_PDF_BYTES`) | `bill_store.py` |
| OCR settings | `_get_docling()` in `bill_store.py` |
| Chunk size and overlap for the knowledge base | `index_knowledge.py` |
| Embedding model and search settings | `knowledge_base.py` |
| Cookie name and expiry | `auth_config.yaml` |
| Colours, font size, corner radius, upload limit | `.streamlit/config.toml` |
| Sidebar, bubbles and menu styling | `ui.py` |

## Troubleshooting

| Problem | Fix |
|---|---|
| "Knowledge base is not indexed yet" | Run `python index_knowledge.py`. |
| Connection errors during search or indexing | Start Ollama and run `ollama pull nomic-embed-text`. |
| Authentication or model errors from Groq | Check `GROQ_API_KEY` in `.env`. Rate-limit errors usually clear after a short wait. |
| "Could not read this file" | The file must be a real PDF, PNG or JPG of 10 MB or less. Blurry, dark or low-resolution photos can fail OCR, so use a flat, well-lit, sharp picture. |
| The first upload is slow | OCR runs once per PDF and the first run also downloads models. Later uploads of the same PDF are instant. |
| Chat search seems to do nothing | Press **Enter** after typing. Streamlit applies text boxes on Enter. |
| Login is lost after logout or refresh behaves oddly | Wait a second after clicking Log in or Log out. The page pauses briefly so the browser can save or remove the login cookie. |
| Answers use old chat context after an upgrade | Delete `agent_sessions.db` to reset the model's memory. On-screen history is not affected. |

## Limitations

- Answers depend on OCR quality. Always check key amounts against the printed bill.
- The bot only answers questions about the customer's bill and bill terms. Other questions get a fixed out-of-scope reply.
- Storage is local (SQLite and files), which suits a single server. Many users on several servers would need a shared database and file storage.
- There is no password-reset or account-deletion screen yet.