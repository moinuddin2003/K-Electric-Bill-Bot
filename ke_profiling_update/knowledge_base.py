"""Read-only knowledge connection with diagnostic timing."""
import logging
import time
from collections.abc import Iterator
from functools import wraps
from pathlib import Path

from agno.db.sqlite import SqliteDb
from agno.knowledge.embedder.ollama import OllamaEmbedder
from agno.knowledge.knowledge import Knowledge
from agno.vectordb.lancedb import LanceDb
from agno.vectordb.search import SearchType

BASE_DIR = Path(__file__).resolve().parent
KNOWLEDGE_FILE = BASE_DIR / "ke_bill_knowledge_base.md"
logger = logging.getLogger("ke_profiling")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [PROFILE] %(message)s"))
    logger.addHandler(handler)
logger.propagate = False


def timed_method(method, label):
    """Time synchronous calls, including consumption of streaming iterators."""
    @wraps(method)
    def wrapped(*args, **kwargs):
        started = time.perf_counter()
        logger.info("%s START", label)
        try:
            result = method(*args, **kwargs)
        except BaseException:
            logger.info("%s FAILED: %.3fs", label, time.perf_counter() - started)
            raise
        if isinstance(result, Iterator):
            def consume():
                try:
                    yield from result
                finally:
                    logger.info("%s END: %.3fs", label, time.perf_counter() - started)
            return consume()
        logger.info("%s END: %.3fs", label, time.perf_counter() - started)
        return result
    return wrapped


def profile_class(base, methods):
    """Override only available methods on a subclass, not global library classes."""
    overrides = {"__module__": __name__}
    for name, label in methods.items():
        method = getattr(base, name, None)
        if callable(method):
            overrides[name] = timed_method(method, label)
        else:
            logger.warning("Timing unavailable: %s.%s", base.__name__, name)
    return type("Profiled" + base.__name__, (base,), overrides)


ProfiledEmbedder = profile_class(OllamaEmbedder, {
    "get_embedding": "Ollama embedding",
    "get_embedding_and_usage": "Ollama embedding with usage",
})
ProfiledLanceDb = profile_class(LanceDb, {
    "search": "LanceDB search (includes embedding)",
})
ProfiledKnowledge = profile_class(Knowledge, {
    "search": "Knowledge retrieval (inclusive)",
})


def get_knowledge() -> Knowledge:
    return ProfiledKnowledge(
        max_results=5,
        vector_db=ProfiledLanceDb(
            table_name="ke_bill",
            uri=str(BASE_DIR / "data" / "lancedb"),
            search_type=SearchType.hybrid,
            embedder=ProfiledEmbedder(id="nomic-embed-text", dimensions=768),
        ),
        contents_db=SqliteDb(db_file=str(BASE_DIR / "knowledge_contents.db")),
    )


def load_knowledge() -> Knowledge:
    knowledge = get_knowledge()
    vector_db = knowledge.vector_db
    if hasattr(vector_db, "exists") and not vector_db.exists():
        raise RuntimeError(
            "Knowledge base is not indexed yet. Run: python index_knowledge.py"
        )
    return knowledge
