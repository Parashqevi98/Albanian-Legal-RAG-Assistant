import time
from contextlib import asynccontextmanager

import httpx
import psycopg2
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from config import settings
from database import create_schema, get_connection
from embed import EmbeddingService
from generate import GenerationService
from ingest import IngestPipeline
from minio_store import MinIOStore
from models import (
    ChunkDetail,
    IngestRequest,
    IngestResult,
    IngestRunDetail,
    IngestRunSummary,
    QueryRequest,
    QueryResponse,
    ServiceStatus,
)
from retrieve import RetrievalService


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_schema()
    app.state.store = MinIOStore()
    app.state.embedder = EmbeddingService()
    app.state.retriever = RetrievalService()
    app.state.generator = GenerationService()
    app.state.pipeline = IngestPipeline()
    yield


app = FastAPI(title="Albanian Legal RAG API", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")


# ---------------------------------------------------------------------------
# Root redirect + Health
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
async def root():
    return RedirectResponse(url="/static/index.html")


@app.get("/health", response_model=ServiceStatus)
async def health():
    services = {}

    try:
        conn = psycopg2.connect(settings.database_url)
        conn.close()
        services["postgres"] = "ok"
    except Exception:
        services["postgres"] = "error"

    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(
                f"http://{settings.minio_endpoint}/minio/health/live", timeout=3.0
            )
            services["minio"] = "ok" if r.status_code == 200 else "error"
    except Exception:
        services["minio"] = "error"

    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(
                f"http://{settings.chroma_host}:{settings.chroma_port}/api/v1/heartbeat",
                timeout=3.0,
            )
            services["chromadb"] = "ok" if r.status_code == 200 else "error"
    except Exception:
        services["chromadb"] = "error"

    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(f"{settings.ollama_host}/api/tags", timeout=3.0)
            services["ollama"] = "ok" if r.status_code == 200 else "error"
    except Exception:
        services["ollama"] = "error"

    overall = "healthy" if all(v == "ok" for v in services.values()) else "degraded"
    return ServiceStatus(status=overall, services=services)


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------

@app.post("/ingest", response_model=IngestResult)
async def ingest(request: IngestRequest):
    return app.state.pipeline.run_document(request.object_name)


@app.post("/ingest/all", response_model=list[IngestResult])
async def ingest_all():
    all_objects = app.state.store.list_objects(prefix="raw/")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT object_name FROM ingest_runs WHERE status='completed'")
            completed = {row[0] for row in cur.fetchall()}

    pending = [obj for obj in all_objects if obj not in completed]

    results = []
    for object_name in pending:
        results.append(app.state.pipeline.run_document(object_name))
    return results


# ---------------------------------------------------------------------------
# Query
# ---------------------------------------------------------------------------

@app.post("/query", response_model=QueryResponse)
async def query(request: QueryRequest):
    t0 = time.time()
    embedding = app.state.embedder.embed_one(request.question)
    hits = app.state.retriever.search(embedding, top_k=request.top_k)
    retrieval_ms = int((time.time() - t0) * 1000)

    if not hits:
        return QueryResponse(
            answer="This information is not found in the available Albanian legislation",
            sources=[],
            model=settings.ollama_model,
            retrieval_ms=retrieval_ms,
            generation_ms=0,
        )

    context = app.state.retriever.format_context(hits)
    sources = app.state.retriever.to_source_documents(hits)

    t1 = time.time()
    answer = await app.state.generator.answer(request.question, context)
    generation_ms = int((time.time() - t1) * 1000)

    return QueryResponse(
        answer=answer,
        sources=sources,
        model=settings.ollama_model,
        retrieval_ms=retrieval_ms,
        generation_ms=generation_ms,
    )


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

@app.get("/documents", response_model=list[IngestRunSummary])
async def list_documents():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, object_name, law_name, status, chunk_count,
                       elapsed_ms, error_msg, created_at, updated_at
                FROM ingest_runs
                ORDER BY created_at DESC
            """)
            rows = cur.fetchall()

    return [
        IngestRunSummary(
            id=r[0], object_name=r[1], law_name=r[2], status=r[3],
            chunk_count=r[4], elapsed_ms=r[5], error_msg=r[6],
            created_at=r[7], updated_at=r[8],
        )
        for r in rows
    ]


@app.get("/documents/{run_id}", response_model=IngestRunDetail)
async def get_document(run_id: int):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, object_name, law_name, status, chunk_count,
                       elapsed_ms, error_msg, created_at, updated_at
                FROM ingest_runs WHERE id=%s
            """, (run_id,))
            row = cur.fetchone()

    if not row:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, chunk_index, char_start, article_number,
                       article_title, law_name, chunk_text, chroma_id
                FROM document_chunks WHERE run_id=%s ORDER BY chunk_index
            """, (run_id,))
            chunk_rows = cur.fetchall()

    return IngestRunDetail(
        id=row[0], object_name=row[1], law_name=row[2], status=row[3],
        chunk_count=row[4], elapsed_ms=row[5], error_msg=row[6],
        created_at=row[7], updated_at=row[8],
        chunks=[
            ChunkDetail(
                id=r[0], chunk_index=r[1], char_start=r[2],
                article_number=r[3], article_title=r[4], law_name=r[5],
                chunk_text=r[6], chroma_id=r[7],
            )
            for r in chunk_rows
        ],
    )


@app.delete("/documents/{run_id}")
async def delete_document(run_id: int):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM ingest_runs WHERE id=%s", (run_id,))
            if not cur.fetchone():
                raise HTTPException(status_code=404, detail=f"Run {run_id} not found")

            cur.execute(
                "SELECT chroma_id FROM document_chunks WHERE run_id=%s AND chroma_id IS NOT NULL",
                (run_id,),
            )
            chroma_ids = [r[0] for r in cur.fetchall()]

    if chroma_ids:
        app.state.retriever._collection.delete(ids=chroma_ids)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM document_chunks WHERE run_id=%s", (run_id,))
            cur.execute(
                "UPDATE ingest_runs SET status='deleted', updated_at=NOW() WHERE id=%s",
                (run_id,),
            )

    return {"deleted": run_id}
