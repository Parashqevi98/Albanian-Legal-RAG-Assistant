import chromadb

from config import settings
from models import SourceDocument


class RetrievalService:
    def __init__(self):
        client = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
        self._collection = client.get_or_create_collection(settings.chroma_collection)

    def search(self, query_embedding: list[float], top_k: int = 5) -> list[dict]:
        """Query ChromaDB and return ranked hits with relevance scores."""
        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )

        hits = []
        for i, doc in enumerate(results["documents"][0]):
            meta = results["metadatas"][0][i]
            distance = results["distances"][0][i]
            # ChromaDB uses L2 distance; convert to a 0–1 relevance score
            relevance = round(max(0.0, 1.0 - distance / 2.0), 4)
            hits.append(
                {
                    "chunk_text": doc,
                    "law_name": meta.get("law_name"),
                    "article_number": meta.get("article_number"),
                    "article_title": meta.get("article_title"),
                    "source_file": meta.get("source_file", ""),
                    "relevance_score": relevance,
                }
            )
        return hits

    def format_context(self, hits: list[dict]) -> str:
        """Format retrieved chunks into a single context block for the LLM."""
        parts = []
        for h in hits:
            header = f"[{h['law_name']} — {h['article_number']}]"
            parts.append(f"{header}\n{h['chunk_text']}")
        return "\n\n---\n\n".join(parts)

    def to_source_documents(self, hits: list[dict]) -> list[SourceDocument]:
        """Convert raw hits to Pydantic SourceDocument objects for the API response."""
        return [
            SourceDocument(
                law_name=h["law_name"],
                article_number=h["article_number"],
                source_file=h["source_file"],
                relevance_score=h["relevance_score"],
                excerpt=h["chunk_text"][:300],
            )
            for h in hits
        ]
