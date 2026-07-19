from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path
from typing import Any, Optional

try:
    import chromadb
except ImportError:  # pragma: no cover - dependency may be installed after bootstrap
    chromadb = None

from app.schemas.provider import ProviderResponse
from app.schemas.workflow import PolicyEvidenceSnippet

REPO_ROOT = Path(__file__).resolve().parents[3]
DOCS_DIR = REPO_ROOT / "docs" / "policies"
CHROMA_DIR = REPO_ROOT / "backend" / ".chroma"
COLLECTION_NAME = "claimwise_policy_docs"
EMBEDDING_DIMENSION = 256


def infer_claim_type(procedure_code: str, place_of_service: str) -> str:
    normalized_code = procedure_code.upper()
    normalized_place = place_of_service.lower()

    if normalized_code.startswith("D") or "dental" in normalized_place:
        return "dental"
    if normalized_code.startswith("92") or "vision" in normalized_place or "optical" in normalized_place:
        return "vision"
    return "medical"


class PolicyRAGService:
    def ingest_policy_documents(self) -> dict[str, Any]:
        if chromadb is None:
            raise RuntimeError("chromadb is not installed. Run `pip install -r requirements.txt` first.")
        if not DOCS_DIR.exists():
            raise RuntimeError(f"Policy docs directory was not found: {DOCS_DIR}")

        documents = self._load_policy_documents()
        chunks = self._build_chunks(documents)

        client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        try:
            client.delete_collection(COLLECTION_NAME)
        except Exception:
            pass

        collection = client.get_or_create_collection(name=COLLECTION_NAME)
        if chunks:
            collection.add(
                ids=[chunk["id"] for chunk in chunks],
                documents=[chunk["document"] for chunk in chunks],
                metadatas=[chunk["metadata"] for chunk in chunks],
                embeddings=[chunk["embedding"] for chunk in chunks],
            )

        return {
            "documents_ingested": len(documents),
            "chunks_indexed": len(chunks),
            "collection_name": COLLECTION_NAME,
            "chroma_path": str(CHROMA_DIR),
        }

    def query_policy_evidence(
        self,
        *,
        procedure_code: str,
        diagnosis_code: str,
        place_of_service: str,
        prior_auth_required: bool,
        provider: Optional[ProviderResponse],
        top_k: int = 5,
    ) -> list[PolicyEvidenceSnippet]:
        if chromadb is None or not CHROMA_DIR.exists():
            return []

        try:
            client = chromadb.PersistentClient(path=str(CHROMA_DIR))
            collection = client.get_collection(COLLECTION_NAME)
        except Exception:
            return []

        if collection.count() == 0:
            return []

        query_terms = self.build_query_terms(
            procedure_code=procedure_code,
            diagnosis_code=diagnosis_code,
            place_of_service=place_of_service,
            prior_auth_required=prior_auth_required,
            provider=provider,
        )
        query_text = " ".join(query_terms)

        result = collection.query(
            query_embeddings=[self._embed_text(query_text)],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )

        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]

        evidence: list[PolicyEvidenceSnippet] = []
        for document, metadata, distance in zip(documents, metadatas, distances):
            if not isinstance(metadata, dict):
                continue

            matched_terms = [
                term
                for term in query_terms
                if term and term.lower() in f"{document} {metadata}".lower()
            ]
            evidence.append(
                PolicyEvidenceSnippet(
                    document_title=str(metadata.get("title", "Unknown document")),
                    document_type=str(metadata.get("document_type", "policy")),
                    version=str(metadata.get("version", "unknown")),
                    section=str(metadata.get("section", "General")),
                    source_file=str(metadata.get("source_file", "unknown")),
                    matched_on=matched_terms or query_terms[:2],
                    snippet=document,
                    relevance_score=round(1 / (1 + float(distance)), 4),
                )
            )

        return evidence

    def index_exists(self) -> bool:
        if chromadb is None or not CHROMA_DIR.exists():
            return False
        try:
            client = chromadb.PersistentClient(path=str(CHROMA_DIR))
            collection = client.get_collection(COLLECTION_NAME)
            return collection.count() > 0
        except Exception:
            return False

    @staticmethod
    def build_query_terms(
        *,
        procedure_code: str,
        diagnosis_code: str,
        place_of_service: str,
        prior_auth_required: bool,
        provider: Optional[ProviderResponse],
    ) -> list[str]:
        claim_type = infer_claim_type(procedure_code, place_of_service)
        terms = [
            procedure_code.lower(),
            diagnosis_code.lower(),
            place_of_service.lower(),
            claim_type,
        ]

        if prior_auth_required:
            terms.extend(["prior authorization", "prior auth", "elective"])
        if provider is not None:
            terms.append(provider.network_status.replace("_", " ").lower())

        return [term for term in terms if term]

    def _load_policy_documents(self) -> list[dict[str, Any]]:
        documents: list[dict[str, Any]] = []
        for source_file in sorted(DOCS_DIR.glob("*")):
            if not source_file.is_file() or source_file.suffix.lower() not in {".md", ".txt"}:
                continue

            raw_text = source_file.read_text(encoding="utf-8")
            metadata, body = self._parse_document(raw_text)
            documents.append(
                {
                    "title": metadata.get("title", source_file.stem.replace("-", " ").title()),
                    "document_type": metadata.get("document_type", "policy"),
                    "version": metadata.get("version", "1.0"),
                    "source_file": source_file.name,
                    "body": body,
                }
            )
        return documents

    def _build_chunks(self, documents: list[dict[str, Any]]) -> list[dict[str, Any]]:
        chunks: list[dict[str, Any]] = []
        for document in documents:
            sections = self._split_into_sections(document["body"])
            for section_name, section_body in sections:
                for index, chunk_text in enumerate(self._chunk_text(section_body)):
                    chunk_id = f"{document['source_file']}::{section_name}::{index}"
                    metadata = {
                        "title": document["title"],
                        "document_type": document["document_type"],
                        "version": document["version"],
                        "section": section_name,
                        "source_file": document["source_file"],
                    }
                    chunks.append(
                        {
                            "id": chunk_id,
                            "document": chunk_text,
                            "metadata": metadata,
                            "embedding": self._embed_text(
                                f"{document['title']} {section_name} {chunk_text}"
                            ),
                        }
                    )
        return chunks

    @staticmethod
    def _parse_document(raw_text: str) -> tuple[dict[str, str], str]:
        metadata: dict[str, str] = {}
        lines = raw_text.splitlines()
        body_start = 0

        for index, line in enumerate(lines):
            stripped = line.strip()
            if not stripped:
                body_start = index + 1
                break
            if ":" not in stripped:
                body_start = index
                break

            key, value = stripped.split(":", 1)
            metadata[key.strip().lower()] = value.strip()
        else:
            body_start = len(lines)

        body = "\n".join(lines[body_start:]).strip()
        return metadata, body

    @staticmethod
    def _split_into_sections(body: str) -> list[tuple[str, str]]:
        sections: list[tuple[str, str]] = []
        current_section = "General"
        current_lines: list[str] = []

        for line in body.splitlines():
            if line.startswith("## "):
                if current_lines:
                    sections.append((current_section, "\n".join(current_lines).strip()))
                current_section = line.replace("## ", "", 1).strip() or "General"
                current_lines = []
                continue
            current_lines.append(line)

        if current_lines:
            sections.append((current_section, "\n".join(current_lines).strip()))

        return [(section, text) for section, text in sections if text]

    @staticmethod
    def _chunk_text(text: str, chunk_size: int = 80, overlap: int = 20) -> list[str]:
        words = text.split()
        if not words:
            return []

        chunks: list[str] = []
        start = 0
        while start < len(words):
            end = min(len(words), start + chunk_size)
            chunks.append(" ".join(words[start:end]))
            if end == len(words):
                break
            start = max(end - overlap, start + 1)
        return chunks

    @staticmethod
    def _embed_text(text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSION
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        if not tokens:
            return vector

        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:2], "big") % EMBEDDING_DIMENSION
            sign = 1.0 if digest[2] % 2 == 0 else -1.0
            vector[index] += sign

        magnitude = math.sqrt(sum(value * value for value in vector))
        if magnitude == 0:
            return vector
        return [value / magnitude for value in vector]
