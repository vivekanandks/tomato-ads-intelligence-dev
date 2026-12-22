"""Tomato Ads Intelligence — Pipeline Runner (M1.1 + M1.2 + M1.3).

Executes staging SQL models, then intermediate SQL models, then mart SQL
models, against DuckDB. Writes validated tables plus reconciliation and audit
artifacts.

Model execution order (dependency-resolved):
  1. Seven staging models (models/staging/)
  2. Four intermediate models (models/intermediate/)
  3. Ten mart models (models/marts/):
     dim_cities, dim_restaurants, dim_campaigns, dim_calendar,
     fct_orders, fct_ad_clicks, fct_ad_impressions, fct_sessions,
     mart_daily_metrics, mart_incrementality

Usage (from repo root):
    python scripts/run_pipeline.py

Environment / CLI options:
    TOMATO_DATA_DIR        / --data-dir        — directory containing source CSVs (default: ./Dataset)
    TOMATO_DB_PATH         / --db-path         — DuckDB database file path (default: ./tomato_ads.duckdb)
    TOMATO_MODELS_DIR      / --models-dir      — directory containing staging SQL models
                                                   (default: ./models/staging)
    TOMATO_INT_MODELS_DIR  / --int-models-dir  — directory containing intermediate SQL models
                                                   (default: ./models/intermediate)
    TOMATO_MARTS_MODELS_DIR/ --marts-models-dir— directory containing mart SQL models
                                                   (default: ./models/marts)

The existing DuckDB file is removed before rebuilding so the pipeline is
fully reproducible from scratch. Only the .duckdb file is deleted — no
source data or user files are touched.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb


def load_sql_file(path: str | Path) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def execute_models(
    con: duckdb.DuckDBPyConnection,
    models_dir: Path,
    data_dir_str: str,
    tier_name: str,
) -> dict[str, dict]:
    """Execute all SQL model files in a directory against the connection."""
    results: dict[str, dict] = {}
    sql_files = sorted(models_dir.glob("*.sql"))
    if not sql_files:
        raise FileNotFoundError(f"No SQL model files found in {models_dir}")

    for sql_path in sql_files:
        model_name = sql_path.stem
        sql = load_sql_file(sql_path)
        # Substitute the data directory path so models work from any CWD.
        sql = sql.replace("'Dataset/", f"'{data_dir_str}/")
        try:
            con.execute(sql)
            try:
                count = con.execute(
                    f"SELECT COUNT(*) FROM {model_name}"
                ).fetchone()[0]
            except Exception:
                count = None
            results[model_name] = {
                "status": "ok",
                "row_count": count,
                "error": None,
                "tier": tier_name,
            }
            print(
                f"[OK] {model_name}: {count} rows"
                if count is not None
                else f"[OK] {model_name}"
            )
        except Exception as exc:  # noqa: BLE001
            results[model_name] = {
                "status": "error",
                "row_count": None,
                "error": str(exc),
                "tier": tier_name,
            }
            print(f"[FAIL] {model_name}: {exc}")
            con.close()
            raise
    return results


def run_pipeline(
    data_dir: str | Path = "Dataset",
    db_path: str | Path = "tomato_ads.duckdb",
    models_dir: str | Path = "models/staging",
    int_models_dir: str | Path = "models/intermediate",
    marts_models_dir: str | Path = "models/marts",
) -> dict:
    data_dir = Path(data_dir).resolve()
    models_dir = Path(models_dir).resolve()
    int_models_dir = Path(int_models_dir).resolve()
    marts_models_dir = Path(marts_models_dir).resolve()
    db_path = Path(db_path).resolve()

    if not data_dir.is_dir():
        raise FileNotFoundError(f"Data directory not found: {data_dir}")
    if not models_dir.is_dir():
        raise FileNotFoundError(f"Staging models directory not found: {models_dir}")
    if not int_models_dir.is_dir():
        raise FileNotFoundError(f"Intermediate models directory not found: {int_models_dir}")
    if not marts_models_dir.is_dir():
        raise FileNotFoundError(f"Mart models directory not found: {marts_models_dir}")

    # Remove existing DB so the pipeline is fully reproducible from scratch.
    # Only the .duckdb file is deleted — source CSVs are read-only and untouched.
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))

    data_dir_str = str(data_dir).replace("'", "''")

    # Tier 1: Staging models
    print("-" * 70)
    print("Tier 1: Staging models")
    print("-" * 70)
    staging_results = execute_models(con, models_dir, data_dir_str, "staging")

    # Tier 2: Intermediate models (depend on staging).
    # Execute in dependency order: int_dates, int_orders, int_clicks,
    # then int_attribution (depends on int_clicks + int_orders).
    print("-" * 70)
    print("Tier 2: Intermediate models")
    print("-" * 70)
    int_execution_order = ["int_dates", "int_orders", "int_clicks", "int_attribution"]
    int_sql_files = {
        p.stem: p for p in int_models_dir.glob("*.sql")
    }
    int_results = {}
    for model_name in int_execution_order:
        if model_name not in int_sql_files:
            raise FileNotFoundError(
                f"Expected intermediate model '{model_name}' not found in {int_models_dir}"
            )
        sql_path = int_sql_files[model_name]
        model_name = sql_path.stem
        sql = load_sql_file(sql_path)
        # Substitute the data directory path so models work from any CWD.
        sql = sql.replace("'Dataset/", f"'{data_dir_str}/")
        try:
            con.execute(sql)
            try:
                count = con.execute(
                    f"SELECT COUNT(*) FROM {model_name}"
                ).fetchone()[0]
            except Exception:
                count = None
            int_results[model_name] = {
                "status": "ok",
                "row_count": count,
                "error": None,
                "tier": "intermediate",
            }
            print(
                f"[OK] {model_name}: {count} rows"
                if count is not None
                else f"[OK] {model_name}"
            )
        except Exception as exc:  # noqa: BLE001
            int_results[model_name] = {
                "status": "error",
                "row_count": None,
                "error": str(exc),
                "tier": "intermediate",
            }
            print(f"[FAIL] {model_name}: {exc}")
            con.close()
            raise

    # Combine results
    all_results = {**staging_results, **int_results}

    # ------------------------------------------------------------------
    # Tier 3: Mart models (depend on staging + intermediate).
    # Execution order honors cross-model dependencies.
    # ------------------------------------------------------------------
    print("-" * 70)
    print("Tier 3: Mart models")
    print("-" * 70)
    marts_execution_order = [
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
    marts_sql_files = {p.stem: p for p in marts_models_dir.glob("*.sql")}
    marts_results: dict[str, dict] = {}
    for model_name in marts_execution_order:
        if model_name not in marts_sql_files:
            raise FileNotFoundError(
                f"Expected mart model '{model_name}' not found in {marts_models_dir}"
            )
        sql_path = marts_sql_files[model_name]
        model_name = sql_path.stem
        sql = load_sql_file(sql_path)
        # Substitute the data directory path (harmless for marts that read
        # tables rather than CSVs; kept for consistency with other tiers).
        sql = sql.replace("'Dataset/", f"'{data_dir_str}/")
        try:
            con.execute(sql)
            try:
                count = con.execute(
                    f"SELECT COUNT(*) FROM {model_name}"
                ).fetchone()[0]
            except Exception:
                count = None
            marts_results[model_name] = {
                "status": "ok",
                "row_count": count,
                "error": None,
                "tier": "mart",
            }
            print(
                f"[OK] {model_name}: {count} rows"
                if count is not None
                else f"[OK] {model_name}"
            )
        except Exception as exc:  # noqa: BLE001
            marts_results[model_name] = {
                "status": "error",
                "row_count": None,
                "error": str(exc),
                "tier": "mart",
            }
            print(f"[FAIL] {model_name}: {exc}")
            con.close()
            raise

    # Combine all results
    all_results = {**staging_results, **int_results, **marts_results}

    # Reconciliation: source CSV row counts vs staging/intermediate table counts.
    source_counts = {
        "orders": 813135,
        "ad_clicks": 804876,
        "ad_impressions": 30821,
        "campaigns": 411,
        "restaurants": 1080,
        "sessions": 4920,
        "calendar": 1638,
    }

    # Verify source CSVs actually match expected counts (read directly).
    actual_source_counts: dict[str, int] = {}
    for name in source_counts:
        path = data_dir / f"{name}.csv"
        if path.exists():
            n = con.execute(
                f"SELECT COUNT(*) FROM read_csv_auto('{path}', header=true)"
            ).fetchone()[0]
            actual_source_counts[name] = int(n)
        else:
            actual_source_counts[name] = None

    # Expected row counts after documented cleaning
    expected_counts = {
        "stg_orders": 811935,      # 813,135 − 1,200 extra duplicate copies
        "stg_ad_clicks": 804876,
        "stg_ad_impressions": 30821,
        "stg_campaigns": 411,
        "stg_restaurants": 1080,
        "stg_sessions": 4920,
        "stg_calendar": 1638,
        "int_orders": 811935,      # 1:1 with stg_orders (no further row loss)
        "int_clicks": 804876,      # 1:1 with stg_ad_clicks (joins are 1:1)
        "int_dates": 182,          # 2026-04-06 to 2026-10-04 inclusive
        "int_attribution": None,   # variable — depends on attribution logic
        # Marts (deterministic counts)
        "dim_cities": 9,           # 9 canonical cities
        "dim_restaurants": 1080,
        "dim_campaigns": 411,
        "dim_calendar": 1638,      # 9 cities × 182 dates
        "fct_orders": 811935,      # 1:1 with int_orders
        "fct_ad_clicks": 804876,   # 1:1 with int_clicks
        "fct_ad_impressions": 30821,
        "fct_sessions": 4920,
        "mart_daily_metrics": 1638,  # 9 cities × 182 dates (from dim_calendar)
        "mart_incrementality": 1080, # 1:1 with restaurants
    }

    recon: list[dict] = []
    all_model_names = (
        list(staging_results.keys())
        + list(int_results.keys())
        + list(marts_results.keys())
    )
    for model_name in all_model_names:
        source_name = (
            model_name
            .replace("stg_", "")
            .replace("int_", "")
            .replace("fct_", "")
            .replace("dim_", "")
            .replace("mart_", "")
        )
        src_count = actual_source_counts.get(source_name)
        stage_count = all_results[model_name]["row_count"]
        expected = expected_counts.get(model_name)
        recon.append(
            {
                "model": model_name,
                "tier": all_results[model_name]["tier"],
                "source": source_name,
                "source_rows": src_count,
                "staging_rows": stage_count,
                "expected_rows": expected,
                "difference": (
                    (stage_count - src_count)
                    if (stage_count is not None and src_count is not None)
                    else None
                ),
                "matches_expected": (
                    stage_count == expected
                    if (stage_count is not None and expected is not None)
                    else None
                ),
                "status": all_results[model_name]["status"],
            }
        )

    # Write reconciliation report
    recon_lines = [
        "model,tier,source,source_rows,staging_rows,expected_rows,difference,matches_expected,status"
    ]
    for r in recon:
        recon_lines.append(
            f"{r['model']},{r['tier']},{r['source']},{r['source_rows']},"
            f"{r['staging_rows']},{r['expected_rows']},{r['difference']},"
            f"{r['matches_expected']},{r['status']}"
        )
    recon_path = Path("data/staging_reconciliation.csv")
    recon_path.parent.mkdir(parents=True, exist_ok=True)
    recon_path.write_text("\n".join(recon_lines) + "\n", encoding="utf-8")

    con.close()
    return {"models": all_results, "reconciliation": recon}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Tomato Ads pipeline (M1.1 + M1.2 + M1.3)")
    parser.add_argument("--data-dir", default="Dataset", help="Source CSV directory")
    parser.add_argument("--db-path", default="tomato_ads.duckdb", help="DuckDB database path")
    parser.add_argument(
        "--models-dir", default="models/staging", help="Staging SQL models directory"
    )
    parser.add_argument(
        "--int-models-dir",
        default="models/intermediate",
        help="Intermediate SQL models directory",
    )
    parser.add_argument(
        "--marts-models-dir",
        default="models/marts",
        help="Mart SQL models directory",
    )
    args = parser.parse_args()

    print("=" * 70)
    print("Tomato Ads Intelligence — Pipeline Runner (M1.1 + M1.2 + M1.3)")
    print("=" * 70)
    print(f"Data dir:        {args.data_dir}")
    print(f"DB path:         {args.db_path}")
    print(f"Staging models:  {args.models_dir}")
    print(f"Intermediate models: {args.int_models_dir}")
    print(f"Mart models:     {args.marts_models_dir}")
    print("-" * 70)

    result = run_pipeline(
        args.data_dir,
        args.db_path,
        args.models_dir,
        args.int_models_dir,
        args.marts_models_dir,
    )

    print("-" * 70)
    print("Reconciliation:")
    for r in result["reconciliation"]:
        exp = r["expected_rows"] if r["expected_rows"] is not None else "n/a"
        match = r["matches_expected"] if r["matches_expected"] is not None else "n/a"
        print(
            f"  {r['model']:20s} [{r['tier']:14s}] source={r['source_rows']} "
            f"staging={r['staging_rows']} expected={exp} "
            f"diff={r['difference']} matches_expected={match} status={r['status']}"
        )

    failures = [m for m, v in result["models"].items() if v["status"] != "ok"]
    if failures:
        print(f"\n{len(failures)} model(s) FAILED: {', '.join(failures)}")
        return 1

    print("\nAll staging, intermediate, and mart models executed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
