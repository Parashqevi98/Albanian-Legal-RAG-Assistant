# Albanian Legal RAG Assistant

A Retrieval-Augmented Generation (RAG) system that answers legal questions in English using real Albanian legislation as its knowledge base. Every answer cites the specific law and article number it was drawn from.

---

## How it works

```
User question
     │
     ▼
┌─────────────────┐    embed query     ┌──────────────────┐
│   FastAPI /query │ ────────────────▶ │  all-MiniLM-L6-v2 │
│   (port 8100)   │                    │  (sentence-       │
│                 │ ◀──── 384-dim ──── │   transformers)   │
└────────┬────────┘   embedding        └──────────────────┘
         │
         │ vector search (top-5)
         ▼
┌─────────────────┐
│    ChromaDB     │  returns ranked chunks with metadata
│   (port 8200)   │  (law_name, article_number, excerpt)
└────────┬────────┘
         │
         │ format context + question
         ▼
┌─────────────────┐
│  Ollama (host)  │  llama3.2:3b on host GPU/CPU
│  (port 11434)   │  300s async timeout
└────────┬────────┘
         │
         │ answer + source citations
         ▼
     Browser UI
   (localhost:8100)
```

Documents are ingested through an 8-step pipeline:

```
MinIO (raw PDF/TXT)
  → download bytes
  → extract text (pypdf)
  → chunk by article boundary   ← custom chunk_by_article()
  → embed all chunks            ← all-MiniLM-L6-v2
  → upsert vectors to ChromaDB
  → write chunk rows to PostgreSQL
  → mark ingest_run completed
```

---

## Tech stack

| Component | Technology | Version |
|-----------|-----------|---------|
| API server | FastAPI + uvicorn | 0.111.0 / 0.30.6 |
| LLM | Ollama — llama3.2:3b | runs on host |
| Embedding model | all-MiniLM-L6-v2 | sentence-transformers 3.0.1 |
| Vector store | ChromaDB | 0.5.3 |
| Document store | MinIO (S3-compatible) | latest |
| Metadata DB | PostgreSQL | 15-alpine |
| Orchestration | Apache Airflow | 2.8.1 |
| PDF parsing | pypdf | 4.2.0 |
| Validation | Great Expectations (custom runner) | — |
| Web UI | Vanilla HTML/CSS/JS | single file |
| Container runtime | Docker Compose | — |

---

## Prerequisites

| Requirement | Notes |
|-------------|-------|
| Docker Desktop | Engine + Compose v2 |
| Ollama | Running on host at port 11434 |
| llama3.2:3b pulled | `ollama pull llama3.2:3b` or `bash ollama/pull_model.sh` |
| Python 3.9+ (host) | Only needed for `make seed` / `make validate` / `make query` |
| 8 GB RAM | Airflow + ChromaDB + rag-api + llama3.2:3b concurrently |

---

## Quick start

```bash
# 1. Copy environment file and set a Fernet key for Airflow
cp .env.example .env
# Generate a Fernet key: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# Paste it into .env as AIRFLOW__CORE__FERNET_KEY=...

# 2. Start all 8 services
make up

# 3. Upload documents to MinIO (raw PDFs + 8 synthetic FAQ docs)
make seed

# 4. Ingest all documents — embed + store in ChromaDB + PostgreSQL
make ingest

# 5. Open the web UI
# http://localhost:8100
```

---

## Services & ports

| Service | URL | Credentials |
|---------|-----|-------------|
| **Web UI + API** | http://localhost:8100 | — |
| API docs (Swagger) | http://localhost:8100/docs | — |
| **Airflow UI** | http://localhost:8180 | admin / admin |
| **MinIO console** | http://localhost:9101 | minioadmin / minioadmin123 |
| ChromaDB | http://localhost:8200 | — |
| PostgreSQL | localhost:5450 | legaluser / legalpass / legaldb |
| Ollama (host) | http://localhost:11434 | — |

All Docker-internal service-to-service calls use the internal ports (5432, 9000, 8000).

---

## Project structure

```
rag-albanian-legal/
├── app/                          # FastAPI application (Dockerised)
│   ├── main.py                   # All endpoints: /, /health, /ingest, /ingest/all, /query, /documents
│   ├── config.py                 # Pydantic Settings — reads .env
│   ├── models.py                 # Pydantic request/response models
│   ├── embed.py                  # EmbeddingService + chunk_by_article()
│   ├── ingest.py                 # IngestPipeline — 8-step orchestrator
│   ├── retrieve.py               # RetrievalService — ChromaDB vector search
│   ├── generate.py               # GenerationService — async Ollama chat (300s timeout)
│   ├── database.py               # PostgreSQL schema creation + connection pool
│   ├── minio_store.py            # MinIOStore — upload / download / list / delete
│   ├── static/
│   │   └── index.html            # Single-file web UI (no external deps)
│   ├── Dockerfile
│   └── requirements-app.txt
│
├── dags/
│   └── rag_ingestion_dag.py      # Airflow DAG — 4 tasks with XCom
│
├── scripts/
│   ├── document_seeder.py        # Upload raw PDFs + generate 8 synthetic FAQ docs
│   ├── validate_documents.py     # Run 10 Great Expectations checks on document_chunks
│   └── query_cli.py              # Rich interactive query CLI
│
├── expectations/
│   └── document_suite.json       # 10 GE expectations for document_chunks table
│
├── ollama/
│   └── pull_model.sh             # Pull llama3.2:3b (or any model) with pre-flight checks
│
├── raw_pdfs/                     # Drop source PDFs here before running make seed
├── docker-compose.yml            # 8 services: postgres, minio, minio-init, chromadb,
│                                 #   airflow-init, airflow-webserver, airflow-scheduler, rag-api
├── Makefile                      # Developer shortcuts (see below)
├── requirements.txt              # Host-side scripts dependencies
├── .env.example                  # Template — copy to .env before first run
└── .env                          # Local secrets — gitignored
```

---

## Configuration

All configuration is in `.env`. Key variables:

```env
# Ollama — always on the host, never in Docker
OLLAMA_HOST=http://host.docker.internal:11434
OLLAMA_MODEL=llama3.2:3b

# Chunking
CHUNK_MAX_CHARS=800       # max characters per chunk
CHUNK_OVERLAP_CHARS=80    # overlap between sliding-window sub-chunks
TOP_K=5                   # number of chunks retrieved per query

# Airflow — generate with:
# python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
AIRFLOW__CORE__FERNET_KEY=<your_key>
```

---

## Make targets

```
make help       List all targets
make up         docker compose up -d
make down       docker compose down
make restart    docker compose restart
make logs       Stream logs (SERVICE=rag-api to filter)
make shell      bash shell inside rag-api container
make setup      Create Postgres schema + ChromaDB collection (idempotent)
make seed       Upload raw PDFs + synthetic docs to MinIO
make ingest     POST /ingest/all — embed and store pending documents
make query      Launch interactive rich CLI
make validate   Run Great Expectations suite against document_chunks
make clean      Remove all containers AND volumes (destructive)
```

> **Windows note:** `make` requires Git Bash, WSL, or Chocolatey's `make`. Alternatively run the equivalent commands from the Makefile directly.

---

## Knowledge base

### Real legislation (from `raw_pdfs/`)

| Document | Source |
|----------|--------|
| Constitution of Albania | WIPO Lex |
| Civil Code (Law 7850/1994) | WIPO Lex |
| Criminal Procedure Code (Law 7905/1995) | WIPO Lex |
| Labor Code (Law 7961/1995, amend. 2015) | WIPO Lex / ILO |
| Copyright Law No. 35/2016 | WIPO Lex |
| Industrial Property Law No. 9947/2008 | WIPO Lex |
| Competition Law No. 9121/2003 | WIPO Lex |
| Administrative Procedures Code No. 44/2015 | Legislationline |
| Criminal Code of the Republic of Albania | Legislationline |
| Decision of the Council of Ministers (minimum wage) | Official Gazette |

### Synthetic documents (generated by `document_seeder.py`)

8 FAQ and case-study documents are generated in `Article X —` format so `chunk_by_article()` processes them identically to real legislation:

- FAQ: Employee rights under Albanian labor law
- FAQ: Copyright registration and duration
- FAQ: Starting a business — company registration
- FAQ: Data protection obligations for companies
- Legal summary: Civil vs Criminal liability differences
- Legal summary: Albanian court hierarchy
- Case study: Trademark dispute resolution
- Case study: Employment termination — lawful vs unlawful

---

## API reference

### `GET /`
Redirects to the web UI at `/static/index.html`.

### `GET /health`
Returns connectivity status for all four services.
```json
{
  "status": "healthy",
  "services": { "postgres": "ok", "minio": "ok", "chromadb": "ok", "ollama": "ok" }
}
```

### `POST /query`
Main RAG endpoint. Embeds the question, retrieves top-K chunks, generates an answer via Ollama.
```json
// Request
{ "question": "What are the grounds for employment termination?", "top_k": 5 }

// Response
{
  "answer": "Under Albanian Labor Code Article 143, an employer may terminate...",
  "sources": [
    {
      "law_name": "Labor Code of Albania",
      "article_number": "Article 143",
      "source_file": "CODE OF LABOR.pdf",
      "relevance_score": 0.81,
      "excerpt": "Article 143. The employer may terminate..."
    }
  ],
  "model": "llama3.2:3b",
  "retrieval_ms": 104,
  "generation_ms": 57209
}
```

### `POST /ingest`
Ingest a single document by MinIO object key.
```json
{ "object_name": "raw/CODE OF LABOR.pdf" }
```

### `POST /ingest/all`
Ingest all MinIO objects not yet in `ingest_runs` with `status='completed'`. Safe to call repeatedly — idempotent.

### `GET /documents`
List all ingest runs with status and chunk counts.

### `GET /documents/{id}`
Full detail for one ingest run including all chunk records.

### `DELETE /documents/{id}`
Remove a document from ChromaDB and PostgreSQL (chunk records deleted, vectors removed from collection).

---

## Chunking strategy

The core of retrieval quality is `chunk_by_article()` in [app/embed.py](app/embed.py).

**Priority order:**
1. Split on article headers: `Article 5`, `Art. 5`, `ARTICLE 5` (regex lookahead — header stays at top of each chunk)
2. If a single article exceeds `CHUNK_MAX_CHARS` (800): split on paragraph markers (`1.`, `(a)`, `(iv)`) at line start
3. If a paragraph still exceeds 800 chars: sliding window with `CHUNK_OVERLAP_CHARS` (80) overlap

**Short article merging:** articles under 100 chars (title-only headings, chapter markers) are merged into the following article chunk.

Each chunk carries:
- `article_number` — e.g. `"Article 143"` — used in answer citations
- `article_title` — the title line if present
- `char_start` — character offset in the original document
- `law_name` — inferred from the filename

---

## PostgreSQL schema

```sql
-- Tracks each document's ingestion lifecycle
CREATE TABLE ingest_runs (
    id          SERIAL PRIMARY KEY,
    object_name TEXT NOT NULL,          -- "raw/labor_code.pdf"
    law_name    TEXT,
    status      TEXT DEFAULT 'pending', -- pending / processing / completed / failed
    chunk_count INTEGER DEFAULT 0,
    elapsed_ms  INTEGER,
    error_msg   TEXT,
    created_at  TIMESTAMP DEFAULT NOW(),
    updated_at  TIMESTAMP DEFAULT NOW()
);

-- One row per text chunk, linked back to its ingest run
CREATE TABLE document_chunks (
    id              SERIAL PRIMARY KEY,
    run_id          INTEGER REFERENCES ingest_runs(id),
    object_name     TEXT NOT NULL,
    chunk_index     INTEGER NOT NULL,
    char_start      INTEGER,
    article_number  TEXT,               -- "Article 143" — appears in API citations
    article_title   TEXT,
    law_name        TEXT,
    chunk_text      TEXT NOT NULL,
    chroma_id       TEXT,               -- ChromaDB document ID
    created_at      TIMESTAMP DEFAULT NOW()
);
```

---

## Airflow DAG

DAG ID: `rag_albanian_legal_ingestion` — schedule `@daily`, manual trigger supported.

```
list_pending_documents
  → validate_documents       (checks file size, extension, skips corrupt files)
  → ingest_documents         (calls POST /ingest for each validated doc)
  → log_summary              (logs counts, raises AirflowException on any failure)
```

XCom keys: `pending_docs` → `validated_docs` → `ingest_summary`

Trigger manually:
```bash
# Via CLI (inside scheduler container)
docker compose exec airflow-scheduler airflow dags trigger rag_albanian_legal_ingestion

# Via UI
# http://localhost:8180  →  DAGs  →  rag_albanian_legal_ingestion  →  ▶ Trigger
```

---

## Web UI

Single-file no-dependency UI at `http://localhost:8100`:

- Dark navy + gold legal theme
- 8 demo question buttons that auto-fill the input
- Live progress counter during generation: `Generating… 10s`, `Generating… 20s` …
- 300-second `AbortController` timeout with a clear error message if exceeded
- Answer card with gold left-border
- Source cards showing law name, article number, relevance score (colour-coded: green ≥ 70%, yellow ≥ 50%, grey < 50%)
- Timing pills: retrieval ms / generation s / total s

---

## Validation

`make validate` runs 10 expectations against the `document_chunks` table:

| Expectation | Checks |
|-------------|--------|
| Table exists | Schema was created |
| Column count = 10 | No columns dropped/added |
| `chunk_text` not null | All chunks have content |
| `object_name` not null | All chunks have a source |
| `chroma_id` not null | All chunks have a vector ID |
| `law_name` not null | All chunks are attributed |
| `chunk_text` length 50–1200 chars | No empty stubs or oversized chunks |
| `object_name` matches `^(raw\|processed)/` | Correct MinIO prefix |
| `chunk_index` 0–1000 | No runaway chunking |
| `article_number` not null | Every chunk carries a legal citation |

---

## Troubleshooting

**`rag-api` container won't start**
```bash
docker compose logs rag-api
# Most likely cause: postgres or chromadb not yet healthy — wait 30s and retry
make up
```

**Ollama connection error in `/health`**
```bash
# Check Ollama is running on the host
ollama list
# If not running, start it:
ollama serve
```

**Generation takes 60+ seconds**
Normal on CPU. `llama3.2:3b` generates ~10–15 tokens/s on CPU. The UI shows a live counter (`Generating… 10s`, `Generating… 20s` …) and the browser timeout is 300 seconds. If you have a GPU, Ollama will use it automatically.

**PDF produces only 1 chunk**
The PDF is likely scanned (image-only) — `pypdf` extracts no selectable text. Replace it with a digitally-native PDF from WIPO Lex or Legislationline. The 1-chunk document is still stored but returns no useful retrieval results.

**`make seed` re-uploads deleted files**
The seeder uploads any PDF in `raw_pdfs/` that is not already in MinIO. If you intentionally deleted a file from MinIO, also remove it from `raw_pdfs/` so the seeder does not re-upload it.

**Airflow DAG not appearing in UI**
```bash
# The dags/ folder is bind-mounted; the scheduler parses it every ~30s
docker compose exec airflow-scheduler airflow dags list
# If the DAG has an import error:
docker compose exec airflow-scheduler python /opt/airflow/dags/rag_ingestion_dag.py
```

**`make` not found on Windows**
Run the target's commands directly. Each target in the Makefile is 1–2 lines. For example, `make ingest` is just:
```bash
curl -s -X POST http://localhost:8100/ingest/all | python -m json.tool
```

---

## Demo questions

These questions all return answers with article citations from the ingested legislation:

1. What are the grounds for employment termination in Albania?
2. How long does copyright protection last after the author's death?
3. What are the requirements to register a trademark in Albania?
4. What rights does an employee have regarding minimum wage?
5. What are the penalties for criminal copyright infringement?
6. What does Albanian data protection law say about consent?
7. Can an employer terminate a pregnant employee?
8. What is the statute of limitations for civil claims in Albania?

---

## Known limitations

- **Scanned PDFs** — Several PDFs in the knowledge base are image-only and produce a single 1-chunk record. Retrieval from these documents is ineffective. Replace with digitally-native versions.
- **Language** — The system is designed for English-language questions and English-language legislation. Albanian-text PDFs are not supported without a multilingual embedding model.
- **No streaming** — Ollama responses are collected in full before being returned. With llama3.2:3b on CPU, expect 40–90 seconds per query.
- **Single-user** — The API is not hardened for concurrent requests. Simultaneous queries will queue against the single Ollama process.
- **No authentication** — The API and UI have no auth layer. Do not expose port 8100 to a network without a reverse proxy.
