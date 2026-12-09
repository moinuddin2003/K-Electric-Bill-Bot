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
- **PDF upload with OCR.** Bills are converted to markdown once with Docling and EasyOCR, then cached on disk. Uploading the same PDF again skips OCR.
- **Multiple bills per user.** Pick which bill to chat about, or delete one.
- **Per-user, per-bill chat.** History is saved and restored after a page refresh.
- **Accurate answers.** The full bill is given to the model, and the instructions require values to be reported exactly as printed.
- **Bill-term explanations** (FCA, MUCT, LPS and others) from a separate knowledge base, kept apart from customer data.
- **English and Roman Urdu** replies, matching the language of the question.
- **Automated tests** for per-user isolation, login, and what is sent to the model. They run offline and need no API key.

## How it works

```
                    ┌─────────────┐
   streamlit run ─► │   app.py    │   Streamlit UI
                    └──────┬──────┘
        ┌──────────────┬───┴──────────┬────────────────┐
        ▼              ▼              ▼                ▼
    auth.py       bill_store.py   bill_rag.py    knowledge_base.py
    (login)       (bills, chats,  (prompt and    (read-only knowledge
        │          OCR, files)     AI agent)      connection)
        │              ▲              │                ▲
        └──────────────┘              └─► bill_store   │
                                                       │
   run once ──► index_knowledge.py ────────────────────┘
```

**Uploading a bill**

1. The user signs in. `auth.py` returns an internal `user_id`.
2. `bill_store.add_bill()` checks the file (a real PDF, 10 MB or less) and computes its SHA-256 hash.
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
├── app.py                    # Streamlit UI: login gate, sidebar, chat
├── auth.py                   # Login / registration, returns the user_id
├── bill_store.py             # Per-user storage: PDFs, OCR cache, bills, messages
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
├── test_prompt_size.py       # Tests of what is sent to the model (offline)
└── data/                     # Created at runtime (see "Data and storage")
```

| File | Responsibility |
|---|---|
| `app.py` | The only file you run. Contains no business logic. |
| `auth.py` | `require_login()` shows Log in / Register tabs and stops the page until the user is authenticated. |
| `bill_store.py` | Validates IDs, saves PDFs, runs OCR, keeps the bill list and chat messages in SQLite, and enforces isolation. |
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

1. Open the **Register** tab and create an account. Passwords must be 8-20 characters and include upper case, lower case, a digit and a special character.
2. Open the **Log in** tab and sign in.
3. Use the sidebar to **upload a PDF bill**. The first upload can take a minute while OCR runs.
4. Select the bill under **Your bills** and ask questions, for example:
   - "What is my due date?"
   - "Amount payable within due date?"
   - "FCA kya hota hai?"
5. Use **Delete this bill** to remove a bill and its chat, and **Log out** when finished.

## Data and storage

Everything is stored locally. These files are created while the app runs and are excluded by `.gitignore`.

| Path | Contents |
|---|---|
| `auth_config.yaml` | Accounts, hashed passwords and the cookie-signing key. **Keep private and back it up.** |
| `data/bills.db` | SQLite: bill list and on-screen chat messages |
| `data/users/<user_id>/pdfs/` | Original uploaded PDFs |
| `data/users/<user_id>/bills/` | Cached markdown produced by OCR |
| `data/lancedb/` | Knowledge-base vector index |
| `knowledge_contents.db` | Record of what has been indexed |
| `agent_sessions.db` | Agno session memory (the last messages the model sees) |

There are two separate chat histories. `data/bills.db` holds what is shown on screen. `agent_sessions.db` holds what the model sees as context.

## Security and per-user isolation

- **Identity comes from the login.** The `user_id` is derived from the authenticated username and cannot be typed into the chat UI. It is `"u"` plus the first 24 characters of the SHA-256 hash of the exact username, so `Moin` and `moin` can never share a folder.
- **Validation before use.** `bill_store` rejects any user ID or bill ID that does not match the expected pattern before it reaches SQL or a file path, which blocks path traversal such as `../../x`.
- **Every query is filtered by `user_id`.** Reading, deleting or writing messages for another user's bill fails or does nothing.
- **Files stay in the owner's folder.** All reads and writes are under `data/users/<user_id>/`.
- **No shared agent state.** A new agent is created for every question. Only the read-only knowledge connection is shared, and it holds no customer data.
- **Separate memory per chat.** The session ID is `<user_id>:<bill_id>`, so no two users, and no two bills, share history.
- **Upload checks.** Files must start with `%PDF` and be 10 MB or smaller.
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
| `test_isolation.py` | One user cannot list, read, delete or message another user's bills. It also covers duplicate uploads, invalid IDs and upload validation. |
| `test_auth_flow.py` | Login page, wrong password, successful login and registration with hashed password storage. |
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

## Troubleshooting

| Problem | Fix |
|---|---|
| "Knowledge base is not indexed yet" | Run `python index_knowledge.py`. |
| Connection errors during search or indexing | Start Ollama and run `ollama pull nomic-embed-text`. |
| Authentication or model errors from Groq | Check `GROQ_API_KEY` in `.env`. Rate-limit errors usually clear after a short wait. |
| "Could not read this PDF" | The file must be a real PDF of 10 MB or less. Scanned or low-quality bills can fail OCR. |
| The first upload is slow | OCR runs once per PDF and the first run also downloads models. Later uploads of the same PDF are instant. |
| Answers use old chat context after an upgrade | Delete `agent_sessions.db` to reset the model's memory. On-screen history is not affected. |

## Limitations

- Answers depend on OCR quality. Always check key amounts against the printed bill.
- The bot only answers questions about the customer's bill and bill terms. Other questions get a fixed out-of-scope reply.
- Storage is local (SQLite and files), which suits a single server. Many users on several servers would need a shared database and file storage.
- There is no password-reset or account-deletion screen yet.