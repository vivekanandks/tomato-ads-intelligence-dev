"""Pytest configuration and fixtures for the Tomato Ads Intelligence pipeline.

Fixtures provide an isolated, in-memory DuckDB database per test (or per session)
so tests do not depend on a shared state or absolute local file paths.

Both staging and intermediate models are loaded; intermediate models execute
in dependency order (int_dates, int_orders, int_clicks, int_attribution).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "Dataset"
STAGING_DIR = REPO_ROOT / "models" / "staging"
INTERMEDIATE_DIR = REPO_ROOT / "models" / "intermediate"
MARTS_DIR = REPO_ROOT / "models" / "marts"
PIPELINE_SCRIPT = REPO_ROOT / "scripts" / "run_pipeline.py"

INT_EXECUTION_ORDER = ["int_dates", "int_orders", "int_clicks", "int_attribution"]
MARTS_EXECUTION_ORDER = [
    "dim_cities",
    "dim_restaurants",
    "dim_campaigns",
    "dim_calendar",
    "fct_orders",
    "fct_ad_clicks",
    "fct_ad_impressions",
    "fct_sessions",
    "mart_daily_metrics",
    "mart_incrementality",
]


def _execute_sql_files(
    con: duckdb.DuckDBPyConnection,
    models_dir: Path,
    data_dir_str: str,
    execution_order: list[str] | None = None,
) -> None:
    """Execute SQL model files against the connection, optionally in a given order."""
    sql_files = {p.stem: p for p in models_dir.glob("*.sql")}
    assert sql_files, f"No SQL model files found in {models_dir}"

    order = execution_order or sorted(sql_files.keys())
    for model_name in order:
        if model_name not in sql_files:
            raise FileNotFoundError(
                f"Expected model '{model_name}' not found in {models_dir}"
            )
        sql_path = sql_files[model_name]
        sql = sql_path.read_text(encoding="utf-8")
        sql = sql.replace("'Dataset/", f"'{data_dir_str}/")
        con.execute(sql)


@pytest.fixture(scope="session")
def con():
    """Session-scoped in-memory DuckDB connection with all staging +
    intermediate and mart models loaded."""
    con = duckdb.connect(":memory:")
    data_dir_str = str(DATA_DIR).replace("'", "''")
    _execute_sql_files(con, STAGING_DIR, data_dir_str)
    _execute_sql_files(con, INTERMEDIATE_DIR, data_dir_str, INT_EXECUTION_ORDER)
    _execute_sql_files(con, MARTS_DIR, data_dir_str, MARTS_EXECUTION_ORDER)
    yield con
    con.close()


@pytest.fixture
def tmp_con(tmp_path):
    """Function-scoped in-memory DuckDB connection (isolated per test)."""
    con = duckdb.connect(":memory:")
    data_dir_str = str(DATA_DIR).replace("'", "''")
    _execute_sql_files(con, STAGING_DIR, data_dir_str)
    _execute_sql_files(con, INTERMEDIATE_DIR, data_dir_str, INT_EXECUTION_ORDER)
    _execute_sql_files(con, MARTS_DIR, data_dir_str, MARTS_EXECUTION_ORDER)
    yield con
    con.close()


@pytest.fixture
def all_tables(con):
    """Return a dict of table_name -> row count for all staging, intermediate
    and mart tables."""
    tables = {}
    for row in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
    ).fetchall():
        name = row[0]
        if name.startswith(("stg_", "int_", "fct_", "dim_", "mart_")):
            tables[name] = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
    return tables


def pytest_configure(config):
    config.addinivalue_line("markers", "structural: schema and grain tests")
    config.addinivalue_line("markers", "data_quality: data quality decision tests")
    config.addinivalue_line("markers", "referential_integrity: foreign key tests")
    config.addinivalue_line("markers", "reconciliation: row count reconciliation tests")
    config.addinivalue_line("markers", "intermediate: intermediate model tests")
    config.addinivalue_line("markers", "attribution: attribution model tests")
    config.addinivalue_line("markers", "date_dimension: date dimension tests")
    config.addinivalue_line("markers", "mart: analytical mart tests")
    config.addinivalue_line("markers", "fact: fact table tests")
    config.addinivalue_line("markers", "dimension: dimension table tests")
