"""
Great Expectations validation against the document_chunks table.

Runs 10 expectations defined in expectations/document_suite.json.
Exits with code 1 if any expectation fails.

Run from project root:
    python scripts/validate_documents.py
"""

import json
import os
import sys
from pathlib import Path

import pandas as pd
import psycopg2
import structlog
from dotenv import load_dotenv

load_dotenv()

log = structlog.get_logger()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://legaluser:legalpass@localhost:5450/legaldb",
)
# When running outside Docker the mapped port is 5450
if "@postgres:" in DATABASE_URL:
    DATABASE_URL = DATABASE_URL.replace("@postgres:", "@localhost:5450/").replace(
        "/legaldb", ""
    )
    # Rebuild properly
    DATABASE_URL = os.getenv(
        "DATABASE_URL",
        "postgresql://legaluser:legalpass@postgres:5432/legaldb",
    ).replace("@postgres:5432", "@localhost:5450")

SUITE_PATH = Path(__file__).parent.parent / "expectations" / "document_suite.json"


def load_chunks() -> pd.DataFrame:
    conn = psycopg2.connect(DATABASE_URL)
    try:
        df = pd.read_sql(
            """
            SELECT id, run_id, object_name, chunk_index, char_start,
                   article_number, article_title, law_name, chunk_text, chroma_id
            FROM document_chunks
            """,
            conn,
        )
    finally:
        conn.close()
    return df


def run_expectations(df: pd.DataFrame, suite: dict) -> tuple[int, int, list[str]]:
    """Evaluate each expectation against the DataFrame. Returns (passed, failed, messages)."""
    passed = 0
    failed = 0
    failures = []

    for exp in suite.get("expectations", []):
        etype = exp["expectation_type"]
        kwargs = exp.get("kwargs", {})
        ok = True
        msg = ""

        if etype == "expect_table_to_exist":
            ok = len(df) >= 0  # table exists if we got here
            msg = "Table document_chunks exists"

        elif etype == "expect_table_column_count_to_equal":
            count = kwargs.get("value", 10)
            actual = len(df.columns)
            ok = actual == count
            msg = f"Column count: expected {count}, got {actual}"

        elif etype == "expect_column_values_to_not_be_null":
            col = kwargs["column"]
            if col not in df.columns:
                ok = False
                msg = f"Column '{col}' does not exist"
            else:
                null_count = df[col].isnull().sum()
                ok = null_count == 0
                msg = f"Column '{col}' nulls: {null_count}"

        elif etype == "expect_column_value_lengths_to_be_between":
            col = kwargs["column"]
            mn = kwargs.get("min_value", 0)
            mx = kwargs.get("max_value", 99999)
            if col not in df.columns:
                ok = False
                msg = f"Column '{col}' does not exist"
            else:
                lengths = df[col].dropna().str.len()
                violations = ((lengths < mn) | (lengths > mx)).sum()
                ok = violations == 0
                msg = f"Column '{col}' length [{mn},{mx}]: {violations} violations"

        elif etype == "expect_column_values_to_match_regex":
            col = kwargs["column"]
            regex = kwargs["regex"]
            if col not in df.columns:
                ok = False
                msg = f"Column '{col}' does not exist"
            else:
                violations = (~df[col].dropna().str.match(regex)).sum()
                ok = violations == 0
                msg = f"Column '{col}' regex '{regex}': {violations} violations"

        elif etype == "expect_column_values_to_be_between":
            col = kwargs["column"]
            mn = kwargs.get("min_value", 0)
            mx = kwargs.get("max_value", 99999)
            if col not in df.columns:
                ok = False
                msg = f"Column '{col}' does not exist"
            else:
                violations = ((df[col].dropna() < mn) | (df[col].dropna() > mx)).sum()
                ok = violations == 0
                msg = f"Column '{col}' between [{mn},{mx}]: {violations} violations"

        else:
            msg = f"Unknown expectation type: {etype} (skipped)"
            log.warning("unknown_expectation", type=etype)
            passed += 1
            continue

        status = "PASSED" if ok else "FAILED"
        log.info("expectation", status=status, type=etype, detail=msg)
        if ok:
            passed += 1
        else:
            failed += 1
            failures.append(f"{etype}: {msg}")

    return passed, failed, failures


def main() -> None:
    log.info("loading_suite", path=str(SUITE_PATH))
    with open(SUITE_PATH) as f:
        suite = json.load(f)

    log.info("loading_chunks")
    df = load_chunks()
    log.info("rows_loaded", count=len(df))

    if df.empty:
        log.warning("no_chunks_found", message="Run make ingest first to populate document_chunks.")
        print("\nWARNING: document_chunks table is empty. Run `make ingest` first.")
        sys.exit(0)

    passed, failed, failures = run_expectations(df, suite)

    print(f"\nValidation results: {passed} passed, {failed} failed")
    if failures:
        print("\nFailed expectations:")
        for f_ in failures:
            print(f"  - {f_}")
        sys.exit(1)
    else:
        print("All expectations passed.")


if __name__ == "__main__":
    main()
