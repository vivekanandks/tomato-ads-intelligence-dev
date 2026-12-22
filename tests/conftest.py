"""Pytest configuration and fixtures for the Tomato Ads Intelligence staging pipeline.

Fixtures provide an isolated, in-memory DuckDB database per test (or per module)
so tests do not depend on a shared state or absolute local file paths.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "Dataset"
MODELS_DIR = REPO_ROOT / "models" / "staging"
PIPELINE_SCRIPT = REPO_ROOT / "scripts" / "run_pipeline.py"


@pytest.fixture(scope="session")
def con():
    """Session-scoped in-memory DuckDB connection with all staging models loaded."""
    con = duckdb.connect(":memory:")
    _run_pipeline_in_db(con, DATA_DIR, MODELS_DIR)
    yield con
    con.close()


@pytest.fixture
def tmp_con(tmp_path):
    """Function-scoped in-memory DuckDB connection (isolated per test)."""
    con = duckdb.connect(":memory:")
    _run_pipeline_in_db(con, DATA_DIR, MODELS_DIR)
    yield con
    con.close()


def _run_pipeline_in_db(con: duckdb.DuckDBPyConnection, data_dir: Path, models_dir: Path):
    """Execute all staging SQL files against the given connection."""
    data_dir_str = str(data_dir).replace("'", "''")
    sql_files = sorted(models_dir.glob("*.sql"))
    assert sql_files, f"No staging SQL files found in {models_dir}"
    for sql_path in sql_files:
        sql = sql_path.read_text(encoding="utf-8")
        sql = sql.replace("'Dataset/", f"'{data_dir_str}/")
        con.execute(sql)


@pytest.fixture
def staging_tables(con):
    """Return a dict of model_name -> row count for all staging tables."""
    tables = {}
    for row in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
    ).fetchall():
        name = row[0]
        if name.startswith("stg_"):
            tables[name] = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
    return tables


def pytest_configure(config):
    config.addinivalue_line("markers", "structural: schema and grain tests")
    config.addinivalue_line("markers", "data_quality: data quality decision tests")
    config.addinivalue_line("markers", "referential_integrity: foreign key tests")
    config.addinivalue_line("markers", "reconciliation: row count reconciliation tests")
