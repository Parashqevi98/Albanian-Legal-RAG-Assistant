"""
Airflow DAG: rag_albanian_legal_ingestion
Schedule: @daily (or trigger manually)

4 tasks in sequence:
  list_pending_documents → validate_documents → ingest_documents → log_summary
"""

import logging
import os

import httpx
import psycopg2
from airflow import DAG
from airflow.exceptions import AirflowException
from airflow.operators.python import PythonOperator
from airflow.utils.dates import days_ago

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config — read from Airflow environment (same .env values injected by Docker)
# ---------------------------------------------------------------------------

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://legaluser:legalpass@postgres:5432/legaldb",
)
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "minio:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "minioadmin123")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "albanian-legal")
RAG_API_URL = os.getenv("RAG_API_URL", "http://rag-api:8000")

DEFAULT_ARGS = {
    "owner": "airflow",
    "retries": 1,
}

# ---------------------------------------------------------------------------
# Task 1: list_pending_documents
# ---------------------------------------------------------------------------


def list_pending_documents(ti, **_):
    """Query PostgreSQL for completed docs, list MinIO raw/, return pending."""
    import boto3

    conn = psycopg2.connect(DATABASE_URL)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT object_name FROM ingest_runs WHERE status='completed'")
            completed = {row[0] for row in cur.fetchall()}
    finally:
        conn.close()

    s3 = boto3.client(
        "s3",
        endpoint_url=f"http://{MINIO_ENDPOINT}",
        aws_access_key_id=MINIO_ACCESS_KEY,
        aws_secret_access_key=MINIO_SECRET_KEY,
    )
    paginator = s3.get_paginator("list_objects_v2")
    all_raw = []
    for page in paginator.paginate(Bucket=MINIO_BUCKET, Prefix="raw/"):
        for obj in page.get("Contents", []):
            all_raw.append(obj["Key"])

    pending = [k for k in all_raw if k not in completed]
    log.info("Pending documents: %d of %d", len(pending), len(all_raw))

    ti.xcom_push(key="pending_docs", value=pending)
    return pending


# ---------------------------------------------------------------------------
# Task 2: validate_documents
# ---------------------------------------------------------------------------


def validate_documents(ti, **_):
    """Basic validation: non-empty, correct extension. Pushes validated list."""
    import boto3

    pending = ti.xcom_pull(key="pending_docs", task_ids="list_pending_documents")
    if not pending:
        log.info("No pending documents to validate.")
        ti.xcom_push(key="validated_docs", value=[])
        return []

    s3 = boto3.client(
        "s3",
        endpoint_url=f"http://{MINIO_ENDPOINT}",
        aws_access_key_id=MINIO_ACCESS_KEY,
        aws_secret_access_key=MINIO_SECRET_KEY,
    )

    valid_extensions = {".pdf", ".txt", ".md"}
    validated = []
    skipped = []

    for key in pending:
        ext = os.path.splitext(key)[1].lower()
        if ext not in valid_extensions:
            log.warning("Skipping unsupported extension: %s", key)
            skipped.append(key)
            continue

        head = s3.head_object(Bucket=MINIO_BUCKET, Key=key)
        if head["ContentLength"] == 0:
            log.warning("Skipping empty file: %s", key)
            skipped.append(key)
            continue

        validated.append(key)

    log.info("Validated: %d, Skipped: %d", len(validated), len(skipped))
    ti.xcom_push(key="validated_docs", value=validated)
    return validated


# ---------------------------------------------------------------------------
# Task 3: ingest_documents
# ---------------------------------------------------------------------------


def ingest_documents(ti, **_):
    """Call POST /ingest for each validated document via the rag-api."""
    validated = ti.xcom_pull(key="validated_docs", task_ids="validate_documents")
    if not validated:
        log.info("No validated documents to ingest.")
        summary = {"ingested": 0, "failed": 0, "details": []}
        ti.xcom_push(key="ingest_summary", value=summary)
        return summary

    details = []
    ingested = 0
    failed = 0

    with httpx.Client(timeout=300.0) as client:
        for object_name in validated:
            try:
                resp = client.post(
                    f"{RAG_API_URL}/ingest",
                    json={"object_name": object_name},
                )
                resp.raise_for_status()
                result = resp.json()
                if result.get("status") == "completed":
                    ingested += 1
                    log.info("Ingested %s — %d chunks", object_name, result.get("chunk_count", 0))
                else:
                    failed += 1
                    log.error("Ingest failed for %s: %s", object_name, result.get("error_msg"))
                details.append(result)
            except Exception as exc:
                failed += 1
                log.error("Exception ingesting %s: %s", object_name, exc)
                details.append({"object_name": object_name, "status": "failed", "error_msg": str(exc)})

    summary = {"ingested": ingested, "failed": failed, "details": details}
    log.info("Ingest complete — ingested: %d, failed: %d", ingested, failed)
    ti.xcom_push(key="ingest_summary", value=summary)
    return summary


# ---------------------------------------------------------------------------
# Task 4: log_summary
# ---------------------------------------------------------------------------


def log_summary(ti, **_):
    """Log final counts. Update failed runs in Postgres. Raise on any failures."""
    summary = ti.xcom_pull(key="ingest_summary", task_ids="ingest_documents")
    if summary is None:
        log.info("No summary available.")
        return

    log.info(
        "DAG complete — ingested: %d, failed: %d",
        summary.get("ingested", 0),
        summary.get("failed", 0),
    )

    failed_details = [d for d in summary.get("details", []) if d.get("status") == "failed"]
    if failed_details:
        conn = psycopg2.connect(DATABASE_URL)
        try:
            with conn.cursor() as cur:
                for item in failed_details:
                    cur.execute(
                        """UPDATE ingest_runs
                           SET error_msg=%s, updated_at=NOW()
                           WHERE object_name=%s AND status='failed'""",
                        (item.get("error_msg", "unknown"), item.get("object_name")),
                    )
            conn.commit()
        finally:
            conn.close()

        raise AirflowException(
            f"DAG completed with {summary['failed']} failure(s): "
            + ", ".join(d.get("object_name", "?") for d in failed_details)
        )


# ---------------------------------------------------------------------------
# DAG definition
# ---------------------------------------------------------------------------

with DAG(
    dag_id="rag_albanian_legal_ingestion",
    default_args=DEFAULT_ARGS,
    description="Daily ingestion of Albanian legal documents into the RAG pipeline",
    schedule_interval="@daily",
    start_date=days_ago(1),
    catchup=False,
    tags=["rag", "albanian-legal"],
) as dag:

    t1 = PythonOperator(
        task_id="list_pending_documents",
        python_callable=list_pending_documents,
    )

    t2 = PythonOperator(
        task_id="validate_documents",
        python_callable=validate_documents,
    )

    t3 = PythonOperator(
        task_id="ingest_documents",
        python_callable=ingest_documents,
    )

    t4 = PythonOperator(
        task_id="log_summary",
        python_callable=log_summary,
    )

    t1 >> t2 >> t3 >> t4
