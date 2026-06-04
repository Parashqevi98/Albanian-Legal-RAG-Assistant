from datetime import datetime

from pydantic import BaseModel


# --- Requests ---

class IngestRequest(BaseModel):
    object_name: str


class QueryRequest(BaseModel):
    question: str
    top_k: int = 5


# --- Response fragments ---

class ServiceStatus(BaseModel):
    status: str
    services: dict[str, str]


class SourceDocument(BaseModel):
    law_name: str | None
    article_number: str | None
    source_file: str
    relevance_score: float
    excerpt: str


class ChunkDetail(BaseModel):
    id: int
    chunk_index: int
    char_start: int | None
    article_number: str | None
    article_title: str | None
    law_name: str | None
    chunk_text: str
    chroma_id: str | None


# --- Top-level responses ---

class QueryResponse(BaseModel):
    answer: str
    sources: list[SourceDocument]
    model: str
    retrieval_ms: int
    generation_ms: int


class IngestResult(BaseModel):
    run_id: int
    object_name: str
    law_name: str | None
    status: str
    chunk_count: int
    elapsed_ms: int | None
    error_msg: str | None


class IngestRunSummary(BaseModel):
    id: int
    object_name: str
    law_name: str | None
    status: str
    chunk_count: int
    elapsed_ms: int | None
    error_msg: str | None
    created_at: datetime
    updated_at: datetime


class IngestRunDetail(IngestRunSummary):
    chunks: list[ChunkDetail] = []
