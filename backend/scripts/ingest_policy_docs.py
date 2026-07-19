from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.policy_rag_service import PolicyRAGService


def main() -> None:
    result = PolicyRAGService().ingest_policy_documents()
    print("Policy ingestion complete.")
    print(f"Documents ingested: {result['documents_ingested']}")
    print(f"Chunks indexed: {result['chunks_indexed']}")
    print(f"Collection: {result['collection_name']}")
    print(f"Chroma path: {result['chroma_path']}")


if __name__ == "__main__":
    main()
