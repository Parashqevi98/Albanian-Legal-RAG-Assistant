import io
import time
import uuid
from pathlib import Path

import chromadb
import pypdf

from config import settings
from database import get_connection
from embed import EmbeddingService, chunk_by_article
from minio_store import MinIOStore
from models import IngestResult

_LAW_NAME_MAP = {
    "labor_code": "Labor Code of Albania",
    "code_of_labor": "Labor Code of Albania",
    "labor": "Labor Code of Albania",
    "civil_code": "Civil Code of Albania",
    "civil": "Civil Code of Albania",
    "criminal_code": "Criminal Code of Albania",
    "criminal_procedure": "Criminal Procedure Code of Albania",
    "constitution": "Constitution of Albania",
    "industrial_property": "Industrial Property Law of Albania",
    "competition": "Competition Law of Albania",
    "copyright": "Copyright Law of Albania",
    "data_protection": "Data Protection Law of Albania",
    "administrative_code": "Administrative Procedures Code of Albania",
    "administrative": "Administrative Procedures Code of Albania",
    "asylum": "Asylum Law of Albania",
    "citizenship": "Citizenship Law of Albania",
    "minorities": "Minorities Protection Law of Albania",
    "legal_aid": "Legal Aid Law of Albania",
    "status_judges": "Status of Judges Law of Albania",
}


def _infer_law_name(object_name: str) -> str:
    stem = Path(object_name).stem.lower()
    for key, name in _LAW_NAME_MAP.items():
        if key in stem:
            return name
    return stem.replace("_", " ").title()


def _extract_text(data: bytes, object_name: str) -> str:
    if object_name.lower().endswith(".pdf"):
        reader = pypdf.PdfReader(io.BytesIO(data), strict=False)
        pages = []
        for page in reader.pages:
            try:
                pages.append(page.extract_text() or "")
            except Exception:
                pages.append("")
        return "\n".join(pages)
    return data.decode("utf-8", errors="ignore")


class IngestPipeline:
    def __init__(self):
        self._store = MinIOStore()
        self._embedder = EmbeddingService()
        client = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
        self._collection = client.get_or_create_collection(settings.chroma_collection)

    def run_document(self, object_name: str) -> IngestResult:
        started = time.time()

        # Step 1: create ingest_runs record (status=pending)
        run_id = self._create_run(object_name)

        try:
            # Step 2: mark as processing
            self._set_status(run_id, "processing")

            # Step 3: download document bytes from MinIO
            data = self._store.download_document(object_name)

            # Step 4: extract plain text (PDF or UTF-8)
            text = _extract_text(data, object_name)

            # Step 5: chunk text by article boundaries
            law_name = _infer_law_name(object_name)
            source_file = Path(object_name).name
            chunks = chunk_by_article(
                text,
                law_name=law_name,
                source_file=source_file,
                max_chars=settings.chunk_max_chars,
                overlap_chars=settings.chunk_overlap_chars,
            )

            # Step 6: embed all chunks
            texts = [c.chunk_text for c in chunks]
            embeddings = self._embedder.embed(texts) if chunks else []

            # Step 7: upsert vectors + metadata into ChromaDB
            chroma_ids = [str(uuid.uuid4()) for _ in chunks]
            if chunks:
                self._collection.add(
                    ids=chroma_ids,
                    embeddings=embeddings,
                    documents=texts,
                    metadatas=[
                        {
                            "law_name": c.law_name,
                            "article_number": c.article_number,
                            "article_title": c.article_title,
                            "source_file": c.source_file,
                            "chunk_index": c.chunk_index,
                        }
                        for c in chunks
                    ],
                )

            # Step 8: persist chunk records to PostgreSQL and mark run completed
            elapsed_ms = int((time.time() - started) * 1000)
            self._store_chunks(run_id, object_name, chunks, chroma_ids)
            self._complete_run(run_id, law_name, len(chunks), elapsed_ms)

            return IngestResult(
                run_id=run_id,
                object_name=object_name,
                law_name=law_name,
                status="completed",
                chunk_count=len(chunks),
                elapsed_ms=elapsed_ms,
                error_msg=None,
            )

        except Exception as exc:
            elapsed_ms = int((time.time() - started) * 1000)
            self._fail_run(run_id, str(exc), elapsed_ms)
            return IngestResult(
                run_id=run_id,
                object_name=object_name,
                law_name=None,
                status="failed",
                chunk_count=0,
                elapsed_ms=elapsed_ms,
                error_msg=str(exc),
            )

    # --- DB helpers ---

    def _create_run(self, object_name: str) -> int:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO ingest_runs (object_name, status) VALUES (%s, 'pending') RETURNING id",
                    (object_name,),
                )
                return cur.fetchone()[0]

    def _set_status(self, run_id: int, status: str) -> None:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE ingest_runs SET status=%s, updated_at=NOW() WHERE id=%s",
                    (status, run_id),
                )

    def _complete_run(self, run_id: int, law_name: str, chunk_count: int, elapsed_ms: int) -> None:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """UPDATE ingest_runs
                       SET status='completed', law_name=%s, chunk_count=%s,
                           elapsed_ms=%s, updated_at=NOW()
                       WHERE id=%s""",
                    (law_name, chunk_count, elapsed_ms, run_id),
                )

    def _fail_run(self, run_id: int, error_msg: str, elapsed_ms: int) -> None:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """UPDATE ingest_runs
                       SET status='failed', error_msg=%s, elapsed_ms=%s, updated_at=NOW()
                       WHERE id=%s""",
                    (error_msg, elapsed_ms, run_id),
                )

    def _store_chunks(self, run_id: int, object_name: str, chunks, chroma_ids: list[str]) -> None:
        if not chunks:
            return
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.executemany(
                    """INSERT INTO document_chunks
                       (run_id, object_name, chunk_index, char_start,
                        article_number, article_title, law_name, chunk_text, chroma_id)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    [
                        (
                            run_id,
                            object_name,
                            c.chunk_index,
                            c.char_start,
                            c.article_number,
                            c.article_title,
                            c.law_name,
                            c.chunk_text,
                            chroma_ids[i],
                        )
                        for i, c in enumerate(chunks)
                    ],
                )
