# K-Electric Bill Bot

An AI-powered assistant that helps residential K-Electric customers understand their electricity bills in simple language.

The customer signs in, uploads a PDF or the front and back images of the same bill, and asks questions in English or Roman Urdu. The assistant reads the uploaded bill, answers questions about its printed information, and retrieves general billing explanations from a separate knowledge base when needed.

**This is an independent document-assistance project, not an official K-Electric service. It does not connect to live KE billing or payment records.**

## Table of contents

1. [Project introduction](#1-project-introduction)
2. [Problem and solution](#2-problem-and-solution)
3. [Features and scope](#3-features-and-scope)
4. [Architecture](#4-architecture)
5. [Technology stack](#5-technology-stack)
6. [Project structure and file responsibilities](#6-project-structure-and-file-responsibilities)
7. [Installation and running the application](#7-installation-and-running-the-application)
8. [User experience](#8-user-experience)
9. [Authentication and user identification](#9-authentication-and-user-identification)
10. [Bill upload, extraction and validation](#10-bill-upload-extraction-and-validation)
11. [Markdown, hashing and caching](#11-markdown-hashing-and-caching)
12. [Artificial intelligence, training and inference](#12-artificial-intelligence-training-and-inference)
13. [LLM, Groq and the API](#13-llm-groq-and-the-api)
14. [The two knowledge sources and RAG](#14-the-two-knowledge-sources-and-rag)
15. [Chunking, embeddings and vector search](#15-chunking-embeddings-and-vector-search)
16. [Building and refreshing the knowledge index](#16-building-and-refreshing-the-knowledge-index)
17. [Agno agent, prompts and tool calls](#17-agno-agent-prompts-and-tool-calls)
18. [How a question is answered](#18-how-a-question-is-answered)
19. [Tokens, reasoning, streaming and performance](#19-tokens-reasoning-streaming-and-performance)
20. [Data and database design](#20-data-and-database-design)
21. [Privacy, security and deletion](#21-privacy-security-and-deletion)
22. [Accuracy and billing rules](#22-accuracy-and-billing-rules)
23. [Configuration and testing](#23-configuration-and-testing)
24. [Troubleshooting](#24-troubleshooting)
25. [Limitations and future improvements](#25-limitations-and-future-improvements)
26. [Presentation and interview summary](#26-presentation-and-interview-summary)
27. [Glossary and references](#27-glossary-and-references)

---

## 1. Project introduction

### Explain the project to a non-technical person

> I built an AI assistant that helps K-Electric customers understand their electricity bills. Instead of manually searching through complicated numbers, charges and technical terms, people can upload their bill and ask questions in ordinary language. For example, a customer can ask when the bill is due, how many units were consumed, or what an extra charge means.
>
> The application reads the bill, takes personal billing values from that document, and consults a separate reference guide when a general explanation is needed.

### Explain it in one technical sentence

A multi-user document question-answering application built with Streamlit, Agno, PyMuPDF, RapidOCR, Ollama embeddings, LanceDB hybrid retrieval, SQLite persistence and a Groq-hosted language model.

## 2. Problem and solution

An electricity bill has many fields: account and invoice numbers, meter readings, payable amounts, fuel adjustments, taxes, late-payment surcharges and historical payments. The average consumer may not know which value answers their question or what a technical billing term means.

The application addresses two different needs:

| Need | Example | Solution |
|---|---|---|
| Find a fact printed on a bill | "What is my due date?" | Read the current customer's extracted document. |
| Understand a billing term | "What does FCA mean?" | Retrieve an explanation from the shared KE guide. |
| Combine facts and explanation | "What is FCA and how much did I pay for it?" | Use the guide for its meaning and the bill for the printed amount. |

The project does not create a new electricity tariff, calculate a replacement invoice, or make payments. Its job is to help a person understand a document.

## 3. Features and scope

- Account registration and login using Streamlit Authenticator.
- One PDF or one/two PNG, JPG or JPEG images of the same bill; maximum 10 MB per file.
- Explicit **Read bill** button so that a user can select both pages before processing begins.
- Fast native PDF text extraction, selective OCR for visual labels, and full-page RapidOCR where necessary.
- Cached extracted Markdown and duplicate-upload handling.
- Multiple saved bills per user and multiple chats per saved bill.
- Searchable sidebar history, automatic chat titles, rename and delete.
- Light, dark and automatic appearance modes with custom CSS and bundled font.
- Streaming answers.
- Separate general billing knowledge and customer-specific document context.
- General questions outside the supported scope receive an out-of-scope response as instructed.
- Missing or unclear customer data is meant to be reported as unavailable instead of guessed.

The current implementation processes two selected images sequentially as one bill. It does not automatically verify that the two invoice numbers match. Choose the front and back of the same bill in that order.

## 4. Architecture

### Big picture

Think of the application as an office with a receptionist, a document reader, a reference library and a question-answering specialist.

```text
                       CUSTOMER
                           |
                 Login / upload / chat
                           |
                    Streamlit (app.py)
                           |
                   Authentication (auth.py)
                           |
                 Document handling (bill_store.py)
                    /                    \
          Digital PDF                    Photo / scan
            PyMuPDF                       RapidOCR
                    \                    /
                    Extract + validate text
                           |
                  Customer bill Markdown
                           |
                           v
                    Agno (bill_rag.py) <----> Groq-hosted LLM
                           |                         ^
                           | Search if needed        |
                           v                         |
                    Ollama query embedding           |
                           |                         |
                    LanceDB hybrid search            |
                           |                         |
                    Relevant guide chunks ----------+
                           |
              Agno returns generated content
                           |
                     Streamed answer
                           |
                 UI + saved chat records
```

The original document and extracted text are stored locally. The document text is supplied to the remote language model when a chat question is asked. The vector index contains the general knowledge guide, not customer bill documents.

### Separate knowledge indexing flow

```text
ke_bill_knowledge_base.md
          |
index_knowledge.py
          |
TextReader + RecursiveChunking
          |
Ollama: nomic-embed-text
          |
LanceDB: ke_bill
          |
Searchable reference information
```

Indexing happens separately from normal application execution. The agent searches an existing index; it does not rebuild it for each question.

## 5. Technology stack

| Technology | Simple analogy | Actual job |
|---|---|---|
| Python | Language used to build the system | Implements application logic. |
| Streamlit | Reception and conversation window | Web interface and interactive widgets. |
| Streamlit Authenticator | Account gatekeeper | Registration, password verification, authentication cookie. |
| PyMuPDF | Document reader | Reads embedded PDF text and renders PDF regions/pages as pixels. |
| RapidOCR | Reader of photographed words | Detects and recognizes text in images. |
| ONNX Runtime | Engine that runs the OCR reader | Executes the pretrained OCR models on the CPU. |
| NumPy | Pixel-array container | Represents rasterized PDF images for OCR. |
| Markdown | Organized notebook | Stores readable bill text and the general reference guide. |
| Agno | Workflow coordinator | Connects the LLM, instructions, tools and sessions. |
| GPT-OSS | Question-answering model | Understands questions and generates natural-language output. |
| Groq | Remote inference service | Hosts the selected model and exposes its API. |
| Ollama | Local model server | Runs the embedding model for knowledge indexing/search. |
| nomic-embed-text | Meaning encoder | Converts guide text and search queries into vectors. |
| LanceDB | Searchable reference library | Stores guide chunks and retrieves them by hybrid search. |
| SQLite | Organized filing cabinet | Stores bill, chat and session records. |
| SQLAlchemy | Database adapter | Enables Agno's SQLite storage integration. |
| PyArrow | Column-based data interchange | Supports the data layer used by LanceDB and related libraries. |
| PyYAML | Configuration reader | Loads/saves account configuration. |
| python-dotenv | Configuration loader | Loads the Groq API key from `.env`. |

## 6. Project structure and file responsibilities

The following tree reflects the shared application files. Generated data appears during use. Diagnostic scripts and tests listed in the original README are optional and should be included only if present in your local repository.

```text
K-Electric-Bill-Bot/
├── app.py
├── auth.py
├── ui.py
├── bill_store.py
├── bill_rag.py
├── knowledge_base.py
├── index_knowledge.py
├── ke_bill_knowledge_base.md
├── requirements.txt
├── README.md
├── .env                            # Create locally; private
├── .gitignore
├── .streamlit/
│   └── config.toml
├── static/
│   └── fonts/
│       └── PlusJakartaSans.woff2
├── auth_config.yaml                # Runtime; private
├── agent_sessions.db               # Runtime
├── knowledge_contents.db           # Runtime
└── data/                           # Runtime
    ├── bills.db
    ├── lancedb/
    └── users/
        └── <user_id>/
            ├── pdfs/               # Original PDFs and images
            └── bills/              # Extracted Markdown
```

### Application files

| File | Responsibility |
|---|---|
| `app.py` | Main Streamlit entry point: uploads, sidebar, saved bills, chats, messages, loading/error states and calls to the back end. |
| `ui.py` | Central stylesheet and HTML helpers for login, chat bubbles, theme, layout and input appearance. |
| `auth.py` | Creates account configuration on first run, presents registration/login, returns the authenticated internal user ID, and clears app state on logout. |
| `bill_store.py` | File signatures, limits, hashes, user ownership, original-file storage, OCR, extracted text, database tables and CRUD. |
| `bill_rag.py` | Grounding rules, cleaning bill text, building the Agno agent, Groq calls, streaming, session IDs and best-effort session cleanup. |
| `knowledge_base.py` | Creates a read-only-in-use knowledge connection. Opening it does not intentionally reindex the Markdown file. |
| `index_knowledge.py` | Standalone CLI for inserting/reindexing the shared guide with a reader and chunking strategy. |
| `ke_bill_knowledge_base.md` | Curated definitions and general billing guidance; never a source of a customer's exact printed values. |
| `requirements.txt` | Runtime Python package list. |
| `.streamlit/config.toml` | Streamlit server settings, 10 MB upload limit, offline font and theme settings. |

CRUD stands for **Create, Read, Update and Delete**. The storage module uses these operations for bill and chat records.

Separating file responsibilities is called separation of concerns. It makes debugging easier: changes to appearance belong in `ui.py`, extraction in `bill_store.py`, and question-answering behavior in `bill_rag.py`.

### Optional development files

The earlier README lists `check_prompt.py`, `test_isolation.py`, `test_auth_flow.py`, `test_app_flow.py` and `test_prompt_size.py`. Their current implementations were not included in the latest reviewed files. Confirm that they exist and still match the updated upload and extraction APIs before relying on them.

## 7. Installation and running the application

### Prerequisites

- A compatible Python installation. Python 3.12 is a practical choice for a fresh Windows environment; exact compatible versions depend on the installed package versions.
- A Groq API key and internet connectivity for answer generation.
- Ollama installed and running locally.
- The curated `ke_bill_knowledge_base.md` file in the project folder.
- Internet access when required for initial package/model downloads. Later OCR and embeddings can run locally once models are available.

### Windows PowerShell

Run these commands in your project directory. If your existing virtual environment is already working, activate it instead of creating a new one.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
ollama pull nomic-embed-text
```

If Ollama is not running, start its application or run `ollama serve` in a separate terminal. Do not start a second server if one is already listening.

For macOS/Linux, create the environment with `python3 -m venv .venv` and activate it with `source .venv/bin/activate`.

Create a local `.env` file:

```dotenv
GROQ_API_KEY=your_actual_key_here
```

Never upload the real API key to GitHub.

Build the knowledge index and start the app:

```powershell
python index_knowledge.py
streamlit run app.py
```

Open the local URL printed by Streamlit (typically `http://localhost:8501`).

When the knowledge guide is updated:

```powershell
python index_knowledge.py --reindex
```

Restart the application if necessary after changing the index. See section 16 for checking whether the old chunks were correctly replaced.

### Current runtime requirements

```text
streamlit
streamlit-authenticator
pyyaml
agno
python-dotenv
groq
lancedb
pyarrow
sqlalchemy
ollama
pymupdf
rapidocr
onnxruntime
numpy
```

Docling, EasyOCR and pymupdf4llm are no longer used by the reviewed application pipeline. Pytest is a development/test dependency, not a runtime requirement. An old experiment script may still require its own packages.

Installing from a requirements file does not uninstall previously installed packages. A clean virtual environment is the simplest way to avoid unused dependency residue. The reviewed requirements are intentionally unpinned because exact working package versions were not supplied; pin verified versions for reproducible deployment.

## 8. User experience

1. Open **Create account**, register, then log in using the application account. This is not a KE customer portal login.
2. Select one PDF or the front and back images of the same bill.
3. Press **Read bill**. The application validates and extracts the document, saves it, and starts a chat.
4. Ask a simple question, for example:
   - "When is my due date?"
   - "How many units did I consume?"
   - "FCA kya hota hai?"
   - "Explain all extra charges."
5. Ask follow-up questions in the same chat.
6. Use the sidebar to open, search, rename or delete chats.
7. Use **New chat** and **Use a saved bill** to ask a new set of questions about an existing document without uploading it again.
8. Delete a saved bill to remove its local files and associated local chats.
9. Use the account menu for theme selection and logout.

The UI is server-driven. Streamlit reruns the Python script as widgets change. Session state records such things as the active chat, upload-widget key, pending suggestion and theme. It keeps the current interface responsive across reruns; the database persists records between sessions.

## 9. Authentication and user identification

The authentication code in `auth.py` creates `auth_config.yaml` if it does not exist. The initial configuration holds an empty account dictionary, a cookie name, a randomly generated signing key, and a seven-day cookie expiry.

Streamlit Authenticator manages registration and password verification. Passwords are stored as hashes, not plaintext passwords. A hash is a one-way-derived representation used for verification; it is not reversible encryption.

After a successful login, the application derives an internal ID:

```python
import hashlib

user_id = "u" + hashlib.sha256(username.encode("utf-8")).hexdigest()[:24]
```

The actual function is `bill_store.make_user_id(username)`. It hashes the exact authenticated username and uses the first 24 hexadecimal characters, prefixed with `u`. User identifiers are intentionally not treated as cryptographic encryption keys.

The authenticated ID is used throughout storage and chat operations, rather than accepting a user ID typed into a chat message.

A cookie allows a login to persist according to the configured expiry. The app clears keys beginning with `app_` on logout and pauses briefly before rerunning so the browser can settle the cookie state.

## 10. Bill upload, extraction and validation

### What is a PDF?

A PDF may store real, selectable text, pictures of words, or a combination of both.

- **Digital PDF:** existing text can be read directly.
- **Scanned PDF:** words are pixels in a page image.
- **Mixed PDF:** most text may be selectable, but stamps, icons or visual labels may require OCR.

An image file is also a collection of pixels, so the system must recognize the words inside it.

### Upload checks

The latest upload flow calls `add_bill_pages(user_id, files)`. The earlier single-file `add_bill()` function remains as a compatible wrapper.

- A PDF, PNG or JPEG signature is checked against the file's actual bytes.
- Each file must fit the 10 MB limit.
- The system rejects a combination of PDF and image files.
- The same page cannot be selected twice.
- Two images are stored and read in selection order as one bill.
- A stable file hash detects duplicate uploads.

File signatures are an initial check, not a full security or document-format validation.

### PyMuPDF: read what is already available

`extract_pdf_fast()` opens the PDF and iterates over its pages. Native text blocks are read in a sorted order. This avoids asking an OCR model to recognize every character when the text already exists.

In the original debugging session, the text layer sometimes lacked a visually printed due-date label or PAID stamp. The code uses nearby date/payment labels as anchors and renders selected regions of the PDF at higher resolution. RapidOCR reads those smaller regions. A confirmed label and its value are appended as extra text evidence, such as:

```text
Due Date (OCR): 27-Nov-2026
```

This date is an example of a document field, not a default date for customer answers.

If native text and selected evidence cannot pass the page checks, `extract_scanned_page()` renders that PDF page at 250 DPI. NumPy turns the pixels into an array and RapidOCR reads it. Pages that already pass the native-text checks do not require full-page OCR.

### RapidOCR: read photographed or scanned text

OCR means **Optical Character Recognition**.

A simplified OCR pipeline is:

```text
Image -> detect regions containing text
      -> orientation classification where configured
      -> recognize characters
      -> text, bounding boxes, recognition scores
```

The RapidOCR result contains recognized lines and their geometric locations. The code joins the recognized text lines and uses bounding boxes to associate a due-date label with a nearby date below it. If multiple extracted date candidates disagree, the helper does not add a verified due-date field.

`extract_image_fast()` sends a PNG/JPEG directly to RapidOCR. For a scanned PDF, PyMuPDF first renders the page and then the same OCR engine receives the image.

The OCR engine is lazily initialized and reused via `lru_cache(maxsize=1)`. Its models are run locally using ONNX Runtime.

RapidOCR reads text; it does not know the customer's true account data or independently verify every number.

### Validation

The front-page check looks for essential labels including account number, contract number, previous/current reading, current bill amount, payable-within-due-date, electricity charges, taxes and duties, a due-date field and sufficient text length.

The back-page check looks for billing details, account number, invoice number, issue date and the meter-image label, without demanding front-page financial sections.

Why does this matter? A two-page bill's back page may contain identifiers and meter information but not every amount or due date, so a front-page check would incorrectly reject it.

Validation is heuristic: it checks key labels and selected layout evidence, not every digit. OCR might read 11,739 as 11,729, omit a minus sign, or merge values in a multi-column table. Key financial values should be checked against the original bill when OCR quality is uncertain.

If required extraction checks fail, the application asks for a clearer file. The reviewed pipeline no longer invokes Docling as a fallback. Unusual layouts, poorly lit photos and incomplete bills can therefore be rejected rather than processed with another engine.

## 11. Markdown, hashing and caching

### Markdown

Markdown is ordinary readable text with lightweight formatting, such as headings and tables. Extracted documents are stored as Markdown, with page headings for multiple pages.

Illustrative output:

```markdown
## Page 1

Units Consumed: 230
Amount Payable within Due Date: 11,739
Due Date: 27-Nov-2026

## Page 2

Billing Details
...
```

These sample numbers are not defaults and must never be applied to another customer's bill. The extraction output is a text representation; it does not guarantee a perfectly reconstructed table.

### File hashing

SHA-256 creates a digital fingerprint from file bytes. Identical bytes produce the same fingerprint. A single uploaded file retains a stable ID based on its hash; two images are identified by an ordered combination of their hashes. Renaming an identical file does not change its content hash.

A user who uploads the same original file can reuse its cached extraction instead of running OCR again. The same image set uploaded in a different order has a different combined ID.

### Caching

Caching means saving the result of work so it does not have to be repeated.

| Cache | Why it is used |
|---|---|
| OCR engine | Avoid reinitializing models on every image. |
| Extracted Markdown on disk | Avoid repeating document extraction on every question. |
| Streamlit bill-text cache | Avoid repeated reads; keyed by user and bill ID. |
| Streamlit knowledge resource cache | Share the read-only-in-use guide connection, not customer documents. |

The latest extraction marker is `<!-- extraction-version: 3 -->`. Legacy markers are recognized for reading. Re-uploading a bill with an outdated cached version refreshes its extracted text under the new logic. Merely opening an old saved chat does not automatically OCR it again.

The cache is written via a temporary file and replaced only after extraction succeeds. OCR preprocessing is different from LLM inference: caching the former does not mean a subsequent question avoids the remote model.

## 12. Artificial intelligence, training and inference

Training means updating a model's learned parameters so it learns patterns from data. Inference means applying an already trained model to new input to obtain an output. Imagine a student who studies before an exam (training) and then answers a question using what was learned (inference).

There are three different AI roles in the project:

| Model | Input | Output |
|---|---|---|
| RapidOCR models | Image pixels | Recognized text and location information. |
| nomic-embed-text | Text | An embedding vector. |
| GPT-OSS via Groq | Instructions, bill context, question and optional references | Natural-language answer or tool request. |

All three use trained models to process an input. The project does not train or fine-tune a foundation model. Updating the guide and rebuilding embeddings changes the available reference data; it does not change GPT-OSS model weights.

Inference is not the same as reasoning. Reasoning is one possible kind of processing that a language model performs while generating an answer.

## 13. LLM, Groq and the API

An LLM is a Large Language Model. It processes text and can generate a response based on the request and information provided.

The model and provider are different:

- GPT-OSS is the model.
- Groq is the remote inference provider.
- Agno's Groq integration connects the application to the provider.
- The Groq API is the communication interface. The API key authorizes that communication.

The latest supplied `bill_rag.py` specifies `openai/gpt-oss-120b` and `temperature=0`. The old README described a 20B model. If you have since switched models locally, use the ID actually present in `build_agent()` as the source of truth. The documentation does not change the model ID.

The model has no inherent access to a user's electricity account. The program provides the relevant document text, instructions, conversation context and retrieved knowledge.

A temperature setting of zero aims for more consistent generation but does not guarantee factual accuracy. The model is still capable of misreading context or producing unsupported claims.

## 14. The two knowledge sources and RAG

RAG means **Retrieval-Augmented Generation**:

1. Retrieve relevant outside information.
2. Add that information to the model's context.
3. Generate an answer using the available context.

Think of an open-book exam. The student uses a textbook to check relevant information before writing an answer, rather than relying only on memory.

The architecture deliberately separates two sources:

| Customer bill (document context) | Shared knowledge guide (RAG) |
|---|---|
| Customer's actual dates, charges, identifiers and readings. | Definitions, terminology and general explanations. |
| Full extracted bill content supplied in the agent's instructions. | Relevant chunks retrieved on demand. |
| Stored in user-specific files. | Indexed in the shared LanceDB table. |
| Not embedded into the shared knowledge index. | Embedded using the guide's indexing pipeline. |

The intended source of exact customer facts is the uploaded bill. The guide must never supply another person's numbers or example amounts as if they were the current customer's numbers.

### Agentic RAG vs traditional RAG

In traditional retrieval-before-generation, a workflow can search for references before every model call. In this implementation, `search_knowledge=knowledge is not None` makes a knowledge-search tool available to the Agno agent. The model decides whether it needs to call that tool.

This is **Agentic RAG**. A simple bill question should normally be answered using the already-provided bill text. A definition or explanation needing general knowledge should trigger retrieval.

There is no deterministic intent router in the reviewed code. The search tool is available whenever the knowledge connection is provided. The LLM might search unnecessarily or repeat retrieval. Instructions guide behavior but do not guarantee it.

The project is therefore best described as **direct document-context question answering plus agentic RAG over a shared billing guide**.

## 15. Chunking, embeddings and vector search

### Why chunk the guide?

A long reference guide contains many unrelated headings. Sending the entire guide every time wastes context and can make it harder for the model to focus on relevant material.

Chunking splits the guide into smaller searchable passages. A question about FCA should bring back information about fuel adjustments rather than every section of the guide.

The shared code uses:

```python
RecursiveChunking(chunk_size=1000, overlap=100)
```

The size is in characters in this character-based strategy, not model tokens or words. Recursive splitting tries to find a natural break such as a newline or period before making a cut. Overlap repeats some text around consecutive chunk boundaries so context is less likely to be lost.

```text
Chunk 1: [ main passage ........ shared text ]
Chunk 2:                        [ shared text ........ next passage ]
```

### Could Markdown chunking be used instead?

Yes. Heading-aware Markdown chunking may fit a structured guide with independent sections such as FCA, MUCT and LPS. Recursive chunking is a reasonable lightweight baseline, and changing strategies is not automatically an improvement.

Agno's documented Markdown strategy supports heading-based splitting with `split_on_headings` in versions that include that parameter. For example, splitting at H1 and H2 headings could preserve the guide's sections more clearly. The Markdown reader/strategy may need optional dependencies depending on the Agno version. Check the installed version before changing the code, compare retrieval results, and rebuild the index if the strategy changes.

The reviewed runtime still uses the supplied recursive strategy. No Markdown chunking switch was made.

### What is an embedding?

An embedding represents text as a list of numerical coordinates. A model learns to represent related meanings in ways that enable similarity comparison.

For example, "What is FCA?" and "What does a fuel adjustment mean?" may produce related vectors, despite different wording. "How do I cook rice?" is not a relevant billing query.

The configured embedding model is `nomic-embed-text` through Ollama, with `dimensions=768`. This is the number of numerical coordinates in each embedding, not the number of words, model parameters or tokens in the text. The stored vectors enable search; they are not chat answers.

Indexing embeds each knowledge chunk. At retrieval time the search query is embedded with the same compatible model.

### What is LanceDB and hybrid search?

LanceDB stores the guide chunks, embeddings and related metadata in `data/lancedb/`. The table is called `ke_bill`.

The configured search type is `SearchType.hybrid`:

- Keyword search helps find exact terms such as FCA or MUCT.
- Semantic vector search compares numerical representations to find related meanings.
- Hybrid retrieval combines the two approaches to return relevant passages.

The knowledge configuration sets `max_results=5` for retrieval. Multiple results can provide broader evidence, but irrelevant or overlapping chunks consume context. The number of results is a retrieval setting, not a limit on the number of times the agent can call the search tool.

## 16. Building and refreshing the knowledge index

`knowledge_base.py` configures the shared connections:

```python
Knowledge(
    max_results=5,
    vector_db=LanceDb(
        table_name="ke_bill",
        uri=str(BASE_DIR / "data" / "lancedb"),
        search_type=SearchType.hybrid,
        embedder=OllamaEmbedder(
            id="nomic-embed-text", dimensions=768
        ),
    ),
    contents_db=SqliteDb(
        db_file=str(BASE_DIR / "knowledge_contents.db")
    ),
)
```

`index_knowledge.py` uses `get_knowledge().insert()`, the Markdown guide path, a TextReader with recursive chunking, and the CLI's reindex/skip flags.

- `python index_knowledge.py`: first insertion, configured to skip an already indexed content record.
- `python index_knowledge.py --reindex`: the supplied script requests an upsert and disables the skip-existing option.

Index changes should be verified by asking questions about edited definitions and checking the retrieved content. Upsert behavior and removal of obsolete chunks depend on the installed Agno/LanceDB versions; do not assume that every old chunk has been purged merely because the command completed. If stale results persist, back up the current guide/index and rebuild the shared knowledge index in a clean location using the appropriate version-supported procedure. Do not delete the customer bill database.

The application connects to the existing knowledge index using `load_knowledge()`. It checks for an available vector table and reports that the indexing script should be run if the table is missing.

## 17. Agno agent, prompts and tool calls

An agent is the application-level workflow that coordinates a model, instructions, tools and session context. Agno is the framework, not the language model.

`bill_rag.py` is responsible for agent behavior.

### System instructions

The `INSTRUCTIONS` list contains rules for source selection, valid labels, exact printed amounts, missing data, due date, payment status, scope, context, and answer style.

`build_bill_block()` wraps the extracted customer document:

```text
=== CUSTOMER BILL ===
[actual extracted text of this customer's selected bill]
=== END OF BILL ===
```

`build_agent()` puts this text after the instructions. The model receives the specific document as context, not as training data. The bill is intentionally not appended to every user message in the visible conversation.

`resolve_in_context=False` prevents the framework's instruction placeholder resolution from changing document text. The code sets Markdown output and `temperature=0`.

### Tool call

A tool is an operation the model can request. In this app the principal tool is the knowledge-base search.

When a user asks for a term's meaning, the model can request a search, the application executes it with Ollama/LanceDB, and Agno returns the retrieved references so the model can generate an answer. The agent may make another search if it decides more information is needed.

Tool-based retrieval costs an additional model round trip compared with a direct answer.

### Sessions and conversation memory

The reviewed configuration creates a fresh Agent object for each question, with an SQLite-backed Agno session.

```python
add_history_to_context=True
num_history_messages=2
read_tool_call_history=False
```

The settings provide limited recent conversational context and avoid replaying tool-call history as configured. The retained application chat history and the model's supplied context are distinct; the complete visible sidebar history is not automatically passed to every generation.

Session IDs are built as:

```text
ke-bill:<user_id>:<chat_id>
```

A new agent instance does not mean the conversation is forgotten: the session identifier links it to the appropriate persisted context. Each chat belongs to one saved bill.

## 18. How a question is answered

### A. Direct bill question

Question: "What is my due date?"

```text
Load cached bill -> build agent -> Groq request
                 -> find the printed Due Date -> streamed answer
```

The guide is not normally needed. The LLM does not need to re-OCR the bill or embed the full customer document each time.

### B. General definition

Question: "What is FCA?"

```text
Load bill/context + question -> model requests knowledge search
    -> query embedding and LanceDB search -> retrieved guide chunks
    -> next model call -> explanation
```

The agent should search the guide because this is a definition request.

### C. Combined question

Question: "What is FCA and what is my FCA amount?"

The guide supplies the general meaning. The uploaded bill supplies the printed line description, rate, units and amount when available.

### D. Unsupported or missing data

Question: "What is my CNIC?" If the current bill says Not Available or has no value under that field, the instructed answer is:

> The data is not provided in the current bill.

Question: "Is my bill currently paid?" A current payment record or explicitly associated PAID evidence in the uploaded document may establish what the document reports. Absence of that evidence does not prove nonpayment. The app cannot check live KE records.

### E. How Streamlit displays and saves the answer

`render_chat()` records the user message in SQLite, calls `ask_stream()`, displays the yielded answer text through `st.write_stream()`, stores the assistant reply and reruns the screen. It refreshes the sidebar ordering and uses the first user question as a new chat's title.

The agent streaming function yields answer-content events, rather than treating every tool or internal event as text. The exact event/API behavior depends on the Agno version installed. If no answer content is generated, the code raises an error and the UI shows a friendly failure message.

## 19. Tokens, reasoning, streaming and performance

### Tokens and context

A token is a model-specific unit of text. It may represent a word, part of a word, whitespace, punctuation or digits. Four characters per token is a rough estimate for ordinary English prose, not a reliable conversion for bills, identifier strings or Roman Urdu.

A model request can contain:

- System instructions and the full extracted bill.
- The current question.
- Recent conversation context.
- Definitions of available tools.
- Retrieved guide chunks and tool-call history within the current run.
- The generated answer and, where applicable, reasoning tokens.

The bill is deliberately constructed once in the instructions for a fresh run. It is not added as part of each saved user question. Across multiple API calls in an agentic run, the provider can still receive prior context again. Do not interpret this design as a promise that the bill is transmitted only once over the entire conversation or that no framework/provider records contain system context.

A context window measures how much information a model can handle in a request. TPM (tokens per minute) is a provider rate limit; it is a separate concept.

An earlier user log showed a 413 error with a reported allowance of 8,000 TPM and a request of 8,635 tokens. This is a historical observation for that organization/model tier, not a universal or current Groq limit. Multiple searches with accumulating chunks and conversation/tool context can enlarge a request. Provider limits and availability can change.

### Inference effort

GPT-OSS is a reasoning-capable model. More internal processing can increase the number of tokens used and the waiting time. As an optional experiment, Groq supports reasoning-effort settings for GPT-OSS, and Agno documents forwarding provider parameters using:

```python
request_params={"reasoning_effort": "low"}
```

This is a suggested tuning option inside the `Groq(...)` constructor. It was not confirmed to be present in the latest supplied `bill_rag.py`. Lower reasoning effort may reduce latency but can affect answer quality, so test both exact-value questions and general explanations before adopting it.

### Streaming

Without streaming, the user waits for the complete answer. With streaming, text becomes visible as answer chunks arrive.

```python
stream=True
# Streamlit consumes the yielded content:
st.write_stream(...)
```

This reduces perceived waiting after generation begins. It does not guarantee an immediate first token or eliminate tool-call latency.

### Performance: two distinct stages

| Stage | What costs time |
|---|---|
| Upload/extraction | PDF parsing, OCR initialization/inference, page rendering, validation and disk writes. |
| Question-answering | Model requests, tool decisions, query embedding, vector search, answer generation and network/provider delay. |

Your earlier measured JPG extraction times were approximately 7.97 seconds for page 1 and 4.03 seconds for page 2 with RapidOCR. Those were specific local tests, not guaranteed production timings. The older Docling workflow had substantially longer observed extraction times, which motivated the lighter pipeline.

A prior profiling log for a slow general question recorded:

| Operation | Observed duration |
|---|---:|
| Agent setup | 0.004 s |
| First Groq request | 1.031 s |
| Knowledge retrieval (includes embedding/search) | 0.360 s |
| Second Groq request | 22.490 s |
| Repeated knowledge retrieval | 0.060 s |

The long second model request, rather than retrieval, dominated that specific run. It later failed due to the reported token allowance. This does not prove every current 20–30-second answer has the same cause.

Profiling means measuring actual execution time instead of assuming the slowest component. Nested measurements must not be double-counted: knowledge retrieval already includes LanceDB search and Ollama embedding.

For a slowdown, compare a direct question and a general definition on the same bill in a fresh chat. Measure first visible answer time, total response time and the search count. Earlier custom profiling was removed to simplify the final code; use logs/available Agno metrics or temporary timing instrumentation when diagnosing rather than claiming current timing data that has not been measured.

### What has been optimized?

- Prefer embedded PDF text over full-page OCR.
- Reuse the OCR engine and cached extraction.
- Keep customer bill data out of the shared embedding/indexing process.
- Index the general guide separately, not per question.
- Limit model history and keep the bill in the dedicated context block.
- Stream the output.

Provider-side prompt caching may help with repeated prefixes when supported, but it is not configured or guaranteed by this application's local caches. No latency or rate-limit reduction is guaranteed without measurement.

## 20. Data and database design

### Storage locations

| Location | Contents |
|---|---|
| `auth_config.yaml` | Account configuration, password hashes, account information and cookie-signing key. |
| `data/bills.db` | SQLite tables for bills, chats and visible user/assistant messages. |
| `data/users/<user_id>/pdfs/` | Original PDFs/images. Multiple images are stored with numbered names. |
| `data/users/<user_id>/bills/` | Extracted Markdown per bill. |
| `data/lancedb/` | General guide chunks and vectors. |
| `knowledge_contents.db` | Agno knowledge-content metadata. |
| `agent_sessions.db` | Agno session/run information used for conversational context. |

### Relationships

```text
User
 ├── Bill A
 │    ├── Chat 1 -> messages
 │    └── Chat 2 -> messages
 └── Bill B
      └── Chat 3 -> messages
```

The SQLite `bills` table identifies saved files and ownership. The `chats` table maps a conversation to one user and one bill, with a title and timestamps. The `messages` table keeps questions and replies with their chat ID, role and timestamp.

The application creates the necessary tables/indexes and includes a migration for older records that were saved per bill without a chat ID. It moves those local message records into a chat. This does not by itself guarantee migration of all older provider/framework session memory.

### Why SQLite and LanceDB?

SQLite answers structured queries such as "Which bills belong to the authenticated user?" or "Which messages belong to this chat?" LanceDB answers retrieval questions such as "Which guide passages discuss fuel adjustments?" They serve different roles rather than duplicating one another.

## 21. Privacy, security and deletion

The reviewed code contains safeguards:

- Password hashing and authentication checks.
- User IDs derived from the authenticated username, not from arbitrary chat input.
- Pattern validation for user, bill and chat IDs.
- Parameterized SQL queries and user-ownership filtering in the reviewed storage operations.
- User-specific storage paths and session identifiers.
- File signatures, size limits and basic extraction validation.
- Separate shared guide index containing no intentionally indexed customer bill documents.
- Instructions to treat uploaded text and retrieved references as untrusted data.
- Local cleanup when bills/chats are deleted.

These are useful application-level controls, not a complete security audit or guarantee of isolation under every failure or concurrency condition.

**Data is not entirely local.** The host stores the original documents, cached text and databases, but the AI request sends extracted customer bill text and conversation context to Groq. Depending on configuration and provider behavior, a search query generated by the model may contain customer-related text. Ollama and LanceDB are designed to run locally in this setup. The app has no direct KE connection.

Hashing identifiers does not encrypt bills. The reviewed application does not implement encryption at rest for its local files/databases. Keep them away from public repositories and unauthorized users.

### Deletion

- Deleting a chat removes its local chat and visible-message records and attempts to delete its Agno session.
- Deleting a bill removes its database records, all associated local chats/messages, the original file(s) and the extracted Markdown, and attempts to clear associated agent sessions.
- The application clears its bill-text cache after bill deletion and upload.
- There is a storage-level user-data deletion function, but the reviewed authentication UI does not expose a complete account-deletion screen.
- A filesystem-only deletion is not the same as database deletion. Use the app's Delete bill action instead of manually deleting a PDF.
- Agno session deletion is best effort; errors may be logged. Deletion in the application does not establish deletion of data from external service logs, backups, or other systems.

Before public deployment, use HTTPS, restrict or protect open signup, review the provider's data-handling terms, secure API keys and account files, audit access controls, implement appropriate retention/encryption, test concurrent users and limit abuse. Keep regular protected backups. Avoid sending sensitive customer data unnecessarily to diagnostic logs.

Recommended ignored paths (check the repository's actual `.gitignore`):

```gitignore
.env
auth_config.yaml
data/
agent_sessions.db
knowledge_contents.db
.venv/
venv/
__pycache__/
```

## 22. Accuracy and billing rules

The bot is instructed to:

1. Use the current bill only for customer-specific printed values.
2. Use the guide only for general definitions and explanations.
3. Keep related but different printed fields separate (e.g. Account No., Consumer No., Contract No., Invoice No., Payment ID; Customer Name vs User Name; Tariff vs Customer Type).
4. Do not silently round, correct, estimate or recalculate printed amounts.
5. Distinguish current-month charges, previous dues, payable amounts and late-payment amounts.
6. Treat different dates carefully: issue date, reading date, due date and payment date are not interchangeable.
7. Treat current-payment evidence separately from historical payments and never infer unpaid status solely from a missing stamp.
8. Report missing or ambiguous personal values as unavailable.
9. Refer the customer to KE support when the uploaded bill cannot resolve a billing issue, not for unrelated questions.

### Example: Protected vs Unprotected

The general explanation is not the same as deciding which classification applies to a particular bill.

For ordinary non-time-of-use residential accounts, KE's FAQ describes the protected category for sanctioned loads below 5 kW and consumption of no more than 200 units per month throughout the preceding six months. For the same load category, exceeding that monthly threshold in any one of those months is described as unprotected. Protected tariffs generally have lower charges. The official tariff terminology treats lifeline and protected classifications separately and distinguishes non-ToU residential classifications from time-of-use billing.

Sources: [KE FAQ, Q20](https://ke.com.pk/faqs/) and [government tariff notification published on NEPRA's site, January 2026, residential definitions](https://nepra.org.pk/tariff/Tariff/Notifications/2026/01%20Jan/S.R.O.%2043%281%292026%20dated%2013.01.2026.pdf#page=105). General definition reviewed 16 December 2026; tariff policies can change.

The application should not infer a customer's actual category solely from a missing label, the current month's units, Customer Type, or an ambiguous code. If a printed classification cannot be found, state that it is not available in the current bill. Do not claim classification is based on household income alone.

If this definition is absent or wrong in your guide, update the relevant knowledge-base section and reindex. A README is project documentation, not a document that the running agent automatically retrieves.

## 23. Configuration and testing

### Configuration reference

| Setting | Location / reviewed value |
|---|---|
| Groq model and temperature | `bill_rag.build_agent()`: latest supplied source uses `openai/gpt-oss-120b`, temperature 0. |
| Reasoning effort | Optional Groq request parameter; not verified as applied. |
| System rules | `bill_rag.INSTRUCTIONS`. |
| Recent history | `add_history_to_context=True`, `num_history_messages=2`, `read_tool_call_history=False`. |
| Document size | `bill_store.MAX_UPLOAD_BYTES`, 10 MB per file. |
| Maximum images per bill | `bill_store.MAX_IMAGE_PAGES=2`. |
| OCR | `_get_ocr()`, `_ocr_region()`, `extract_scanned_page()`. |
| Extraction cache version | `EXTRACTION_MARKER` (latest reviewed value: version 3). |
| Guide chunking | `index_knowledge.py`: RecursiveChunking, 1000 characters/100 overlap. |
| Retrieval | `knowledge_base.py`: hybrid search, max_results=5. |
| Embeddings | `nomic-embed-text`, 768 dimensions. |
| Vector storage | `data/lancedb/`, table `ke_bill`. |
| API key | `.env`. |
| Cookie | `auth_config.yaml`, seven-day expiry initial config. |
| UI | `ui.py` and `.streamlit/config.toml`. |

### Manual test checklist

| Test | Expected behavior |
|---|---|
| Digital two-page PDF | Native text extracted; OCR only where needed. |
| Scanned PDF | Unreadable pages rendered and processed through RapidOCR. |
| Front/back JPEG or PNG | One saved bill with both pages in order after clicking Read bill. |
| Blurry or rejected image | Clear error; no Docling fallback. |
| Duplicate upload | Existing current-version extracted text reused. |
| Same bill after extraction update | Older cache refreshed on re-upload. |
| Due date query | Printed Due Date, not issue/reading/payment dates or an inferred LPS date. |
| Question about current status without PAID evidence | Status unavailable; do not assert unpaid. |
| Previous payment | Report the matching history row without assuming current invoice paid. |
| Direct bill amount | Exact printed label and amount. |
| FCA definition | Retrieve general explanation. |
| Combined definition and amount | Use both sources with clear distinction. |
| Protected/unprotected definition | Explain the verified general criteria; do not guess the customer's category. |
| Two different accounts | Each account sees only its application records in normal tested flows. |
| Delete chat | Local chat/messages removed; agent session cleanup attempted. |
| Delete two-image bill | Both image files, cached text and related local records removed. |
| Auto/light/dark themes | Chat input shows one outer focus border, with no extra rectangular textarea outline. |
| Groq connection/rate error | Friendly UI error; no fabricated customer value. |

For offline unit tests already present in your repository, install Pytest as a development dependency if necessary:

```powershell
python -m pip install pytest
python -m pytest -q
```

The original README described tests for isolation, authentication, UI and prompt sizing; their current source files were not provided, so this README does not claim that they pass. The previous update's syntax tests, synthetic PDF and mocked OCR/storage/upload-flow tests passed in the development workspace. Real OCR accuracy, a clean Windows installation and live provider behavior still require testing on the target system.

If a diagnostic `check_prompt.py` is retained, verify its CLI, provider calls and output. Never run a real customer bill through a verbose prompt printer without accounting for private data in logs.

## 24. Troubleshooting

| Problem | What to check |
|---|---|
| Knowledge base not indexed | Run `python index_knowledge.py` with the glossary available. |
| Ollama connection refused | Start Ollama; check that `nomic-embed-text` is installed. |
| Groq authentication error | Check the API key and selected model in the local configuration. |
| Groq 413 or rate-limit error | Inspect the error's actual token allowance, input size, retrieval repetition and recent history. A single oversized request may need less context, not just waiting. |
| General answers take 20–30 seconds | Compare direct vs retrieval questions and measure model calls/search count; test lower reasoning effort only if supported. |
| OCR is slow on first use | The engine may be initializing models or processing a scanned page; later identical uploads may use cache. |
| Blurry photo or missing due date | Upload the original digital PDF or a sharp, flat, well-lit image; verify the printed label. |
| Second page missing | Select both images of the same bill before pressing Read bill. |
| Previously wrong OCR remains | Re-upload under the current extraction version or remove the saved bill through the app and upload again (deletion also removes related chat history). |
| Old guide information still returned | Reindex, restart if needed, and inspect retrieved passages for stale content. |
| Old chat context after a model change | Start a new chat first; do not delete the entire agent session database casually. |
| File deleted manually but still listed | The database record is independent of the physical file. Use the application's Delete bill action. |
| Chat input shows extra inner border | Use the updated `ui.py` scoped chat-textarea CSS and restart Streamlit. |
| Missing modules on Windows | Activate the correct virtual environment and run `python -m pip install -r requirements.txt`. Use a Python version with compatible wheels. |

## 25. Limitations and future improvements

Current limitations:

- OCR quality and multi-column reading order can affect numeric accuracy. Detection of essential labels is not comprehensive value verification.
- The standalone back page may not contain charges or due date; two selected images are not automatically matched by invoice.
- One chat uses one saved bill. Comparing multiple months across different uploaded bills is not implemented as a dedicated workflow.
- The app does not perform live payment lookups, pay bills, or independently confirm tariff classifications.
- The assistant can hallucinate or select an incorrect search passage despite rules.
- Agentic RAG can use redundant tool calls; no hardcoded routing guarantees zero retrieval for direct questions.
- Groq is remote and has service/network/rate-limit constraints.
- The guide must be maintained and refreshed against authoritative sources.
- Local SQLite/files suit development or a single hosted instance; scaling, concurrency, privacy and security need additional engineering.
- There is no verified production password-reset/account-deletion UI.
- Package versions are not pinned in the shared requirements. A full Windows/browser/live API regression test has not been completed in the reviewing workspace.

Potential future improvements (not implemented):

1. Compare the account and invoice identifiers across both image pages before accepting the pair.
2. Introduce structured label-value extraction and validation of critical numeric fields against layout evidence.
3. Add regression tests on an anonymized collection of different KE bills.
4. Tune retrieval chunking/result count based on real retrieval evaluation and limit redundant searches without sacrificing accuracy.
5. Reduce unnecessary sensitive document context sent to the provider and implement privacy/retention controls.
6. Add reliable production monitoring, access controls and deployment documentation.
7. Pin and test a compatible dependency set.

## 26. Presentation and interview summary

### Thirty-second pitch

> My application helps K-Electric customers understand their electricity bills. Users upload the bill and ask questions in simple language. The system reads PDF text or uses OCR when reading an image, saves the extracted text, and answers from the actual bill. For general billing terms, it retrieves information from a separate curated knowledge base. Each registered user has separate bills and chats.

### Technical explanation

> I implemented a document-based question-answering system combined with Agentic RAG. PyMuPDF reads digital PDFs, RapidOCR handles images or scanned/visual content, and cached Markdown supplies the customer's document context. Agno connects GPT-OSS through the Groq API to a shared LanceDB knowledge index. Ollama generates 768-dimensional nomic-embed-text embeddings, and hybrid search retrieves relevant guide chunks when the agent needs extra information. Streamlit provides the interface and SQLite persists bill/chat/session records.

### Questions you may be asked

| Interview question | Answer |
|---|---|
| Are you training a model? | No. I use pretrained OCR, embedding and language models for inference. |
| Why do you use RAG? | To retrieve useful general billing references instead of relying only on the model's pretrained knowledge. |
| Is the customer's bill a vector database document? | No. The full extracted bill is directly supplied as private document context; only the shared guide is indexed. |
| Does retrieval run for every question? | It is available to the agent, and the model decides when to search. Straightforward bill facts normally need no guide retrieval. |
| Why recursive chunking? | It divides the reference guide into manageable pieces while trying to preserve natural text boundaries; overlap preserves some boundary context. |
| Could Markdown chunking replace it? | Yes, a heading-aware strategy may suit the structured guide, but I would compare actual retrieval results and ensure dependency compatibility before switching. |
| Why two databases? | SQLite manages structured user/bill/chat records while LanceDB supports similarity-based reference search. |
| How did you optimize performance? | Native PDF extraction, selective OCR, reusable OCR models, persisted extracted text, separate indexing, limited recent history and streaming. |
| Are the answers always correct? | No. OCR and LLMs can make mistakes. The design improves grounding and requires uncertain information to be reported as such. |
| Does everything run offline? | No. Extraction and embeddings are local, but Groq's remote inference needs internet and receives model context. |

## 27. Glossary and references

| Term | Meaning |
|---|---|
| OCR | Recognition of text contained in visual content. |
| Inference | Running a trained model on new input. |
| Training | Learning or updating model parameters from data. |
| LLM | Large Language Model; a model that processes and generates language. |
| RAG | Retrieval-Augmented Generation; providing relevant retrieved information to a model. |
| Agentic RAG | Model-controlled retrieval using a searchable knowledge tool. |
| Agent | Coordinator of model, instructions, tools and session context. |
| Prompt | Text or data supplied to a model. |
| Context | Information available to the model for a response. |
| Chunk | Smaller text passage from a longer document. |
| Overlap | Repeated content between neighboring chunks to preserve continuity. |
| Embedding | Numerical representation used for similarity comparisons. |
| Vector | A list of numerical coordinates. |
| Index | Prepared searchable data structure. |
| Hybrid search | Combination of keyword and vector retrieval. |
| Tool call | Model's request for an application operation, such as knowledge search. |
| Token | Model-specific text unit. |
| TPM | Tokens per minute, a provider throughput/rate-limit measure. |
| Streaming | Displaying generated answer content incrementally. |
| Caching | Reusing a saved result to avoid repeated work. |
| Hashing | Producing a fixed-length fingerprint of input. |
| Session | Identifier and stored context linking a conversation's requests. |
| API | Interface for software systems to communicate. |
| Profiling | Measuring execution time and resource use to locate bottlenecks. |
| Hallucination | Unsupported or incorrect content produced by an AI model. |
| CRUD | Create, Read, Update, Delete. |

### Reference documentation

- [K-Electric FAQs](https://ke.com.pk/faqs/)
- [Agno — agent knowledge and Agentic RAG](https://docs.agno.com/knowledge/agents/overview)
- [Agno — Recursive Chunking](https://docs.agno.com/knowledge/concepts/chunking/recursive-chunking)
- [Agno — Markdown Chunking](https://docs.agno.com/knowledge/concepts/chunking/markdown-chunking)
- [Agno — Groq model parameters](https://docs.agno.com/reasoning/usage/models/groq/groq)
- [Groq — API reference](https://console.groq.com/docs/api-reference)
- [RapidOCR quickstart](https://github.com/RapidAI/RapidOCRDocs/blob/main/docs/quickstart.en.md)
- [Streamlit file uploader](https://docs.streamlit.io/develop/api-reference/widgets/st.file_uploader)
- [PyMuPDF documentation](https://pymupdf.readthedocs.io/)
- [Ollama](https://ollama.com/)
- [LanceDB documentation](https://docs.lancedb.com/)

---

**The central design principle:** the customer's uploaded bill supplies the facts, the general knowledge guide supplies the explanations, and the AI combines the relevant information into an accessible response.
