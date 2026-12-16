import argparse

from agno.knowledge.chunking.markdown import MarkdownChunking
from agno.knowledge.reader.markdown_reader import MarkdownReader

from knowledge_base import KNOWLEDGE_FILE, get_knowledge


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--reindex", action="store_true", help="re-embed and overwrite existing content"
    )
    args = parser.parse_args()

    if not KNOWLEDGE_FILE.exists():
        raise FileNotFoundError(str(KNOWLEDGE_FILE))

    get_knowledge().insert(
        name="K-Electric bill knowledge base",
        path=str(KNOWLEDGE_FILE),
        reader=MarkdownReader(
            name="K-Electric Guide Reader",
            chunking_strategy=MarkdownChunking(
                chunk_size=1000,
                overlap=100,
                split_on_headings=True,
            ),
        ),
        upsert=args.reindex,
        skip_if_exists=not args.reindex,
    )
    print("Knowledge base indexed.")


if __name__ == "__main__":
    main()
