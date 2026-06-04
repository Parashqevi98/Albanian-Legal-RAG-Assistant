from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://legaluser:legalpass@postgres:5432/legaldb"

    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin123"
    minio_bucket: str = "albanian-legal"

    chroma_host: str = "chromadb"
    chroma_port: int = 8000
    chroma_collection: str = "albanian_laws"

    ollama_host: str = "http://host.docker.internal:11434"
    ollama_model: str = "llama3.2:3b"

    embedding_model: str = "all-MiniLM-L6-v2"
    chunk_max_chars: int = 800
    chunk_overlap_chars: int = 80
    top_k: int = 5

    class Config:
        env_file = ".env"


settings = Settings()
