.PHONY: help up down restart logs shell setup seed ingest query validate clean

SERVICE ?= rag-api

help:
	@echo "Albanian Legal RAG — available targets:"
	@echo ""
	@echo "  up        Start all 8 Docker services in the background"
	@echo "  down      Stop and remove all containers"
	@echo "  restart   Restart all containers"
	@echo "  logs      Stream logs (set SERVICE=<name> to filter, default: rag-api)"
	@echo "  shell     Open a bash shell inside the rag-api container"
	@echo "  setup     Create Postgres schema + ChromaDB collection"
	@echo "  seed      Upload raw PDFs + generate synthetic docs to MinIO"
	@echo "  ingest    Ingest all pending MinIO documents via POST /ingest/all"
	@echo "  query     Launch the interactive rich query CLI"
	@echo "  validate  Run Great Expectations validation against document_chunks"
	@echo "  clean     Remove all containers AND named volumes (destructive)"

up:
	docker compose up -d

down:
	docker compose down

restart:
	docker compose restart

logs:
	docker compose logs -f $(SERVICE)

shell:
	docker compose exec rag-api bash

setup:
	docker compose exec rag-api python -c "\
from database import create_schema; create_schema(); print('Schema created.')"
	docker compose exec rag-api python -c "\
import chromadb; from config import settings; \
c = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port); \
c.get_or_create_collection(settings.chroma_collection); \
print('ChromaDB collection ready.')"

seed:
	pip install -q -r requirements.txt
	python scripts/document_seeder.py

ingest:
	curl -s -X POST http://localhost:8100/ingest/all | python -m json.tool

query:
	pip install -q -r requirements.txt
	python scripts/query_cli.py

validate:
	pip install -q -r requirements.txt
	python scripts/validate_documents.py

clean:
	docker compose down -v
