"""Shared knowledge-base connection (read-only, no indexing here).

Building the vector index is done separately by index_knowledge.py.
Creating this object does NOT read the file or call the embedder.
"""

from pathlib import Path

from agno.db.sqlite import SqliteDb
from agno.knowledge.embedder.ollama import OllamaEmbedder
from agno.knowledge.knowledge import Knowledge
from agno.vectordb.lancedb import LanceDb
from agno.vectordb.search import SearchType

BASE_DIR = Path(__file__).resolve().parent
KNOWLEDGE_FILE = BASE_DIR / "ke_bill_knowledge_base.md"


def get_knowledge() -> Knowledge:
    return Knowledge(
        max_results=5,
        vector_db=LanceDb(
            table_name="ke_bill",
            uri=str(BASE_DIR / "data" / "lancedb"),
            search_type=SearchType.hybrid,
            embedder=OllamaEmbedder(id="nomic-embed-text", dimensions=768),
        ),
        contents_db=SqliteDb(db_file=str(BASE_DIR / "knowledge_contents.db")),
    )


def load_knowledge() -> Knowledge:
    """For the app: same connection, plus a check that indexing was already done."""
    knowledge = get_knowledge()
    vector_db = knowledge.vector_db
    if hasattr(vector_db, "exists") and not vector_db.exists():
        raise RuntimeError(
            "Knowledge base is not indexed yet. Run: python index_knowledge.py"
        )
    return knowledge
