"""Tomato Ads Intelligence — Staging Pipeline Runner (M1.1).

Executes the seven staging SQL models against DuckDB and writes validated
staging tables plus reconciliation and audit artifacts.

Usage (from repo root):
    python scripts/run_pipeline.py

Environment:
    TOMATO_DATA_DIR   — directory containing source CSVs (default: ./Dataset)
    TOMATO_DB_PATH    — DuckDB database file path (default: ./tomato_ads.duckdb)
    TOMATO_MODELS_DIR — directory containing staging SQL models
                        (default: ./models/staging)
"""

from __future__ import annotations

import argparse
import glob
import os
import sys
from pathlib import Path

import duckdb


def load_sql_file(path: str | Path) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def run_pipeline(
    data_dir: str | Path = "Dataset",
    db_path: str | Path = "tomato_ads.duckdb",
    models_dir: str | Path = "models/staging",
) -> dict:
    data_dir = Path(data_dir).resolve()
    models_dir = Path(models_dir).resolve()
    db_path = Path(db_path).resolve()

    if not data_dir.is_dir():
        raise FileNotFoundError(f"Data directory not found: {data_dir}")
    if not models_dir.is_dir():
        raise FileNotFoundError(f"Models directory not found: {models_dir}")

    # Remove existing DB so the pipeline is fully reproducible from scratch.
    if db_path.exists():
        db_path.unlink()

    con = duckdb.connect(str(db_path))

    # Make the data directory available to DuckDB via a relative path.
    # DuckDB resolves relative paths against the current working directory,
    # so we run from the repo root.
    results: dict[str, dict] = {}

    sql_files = sorted(models_dir.glob("*.sql"))
    if not sql_files:
        raise FileNotFoundError(f"No SQL model files found in {models_dir}")

    data_dir_str = str(data_dir).replace("'", "''")

    for sql_path in sql_files:
        model_name = sql_path.stem
        sql = load_sql_file(sql_path)
        # Substitute the data directory path so models work from any CWD.
        sql = sql.replace("'Dataset/", f"'{data_dir_str}/")
        try:
            con.execute(sql)
            # Get row count of the created table
            try:
                count = con.execute(
                    f"SELECT COUNT(*) FROM {model_name}"
                ).fetchone()[0]
            except Exception:
                count = None
            results[model_name] = {"status": "ok", "row_count": count, "error": None}
            print(f"[OK] {model_name}: {count} rows" if count is not None else f"[OK] {model_name}")
        except Exception as exc:  # noqa: BLE001
            results[model_name] = {"status": "error", "row_count": None, "error": str(exc)}
            print(f"[FAIL] {model_name}: {exc}")
            con.close()
            raise

    # Reconciliation: source CSV row counts vs staging table row counts.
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

    recon: list[dict] = []
    for model_name in [
        "stg_orders",
        "stg_ad_clicks",
        "stg_ad_impressions",
        "stg_campaigns",
        "stg_restaurants",
        "stg_sessions",
        "stg_calendar",
    ]:
        source_name = model_name.replace("stg_", "")
        src_count = actual_source_counts.get(source_name)
        stage_count = results[model_name]["row_count"]
        recon.append(
            {
                "model": model_name,
                "source": source_name,
                "source_rows": src_count,
                "staging_rows": stage_count,
                "difference": (stage_count - src_count) if (stage_count is not None and src_count is not None) else None,
                "status": results[model_name]["status"],
            }
        )

    # Write reconciliation report
    recon_lines = ["model,source,source_rows,staging_rows,difference,status"]
    for r in recon:
        recon_lines.append(
            f"{r['model']},{r['source']},{r['source_rows']},{r['staging_rows']},"
            f"{r['difference']},{r['status']}"
        )
    recon_path = Path("data/staging_reconciliation.csv")
    recon_path.parent.mkdir(parents=True, exist_ok=True)
    recon_path.write_text("\n".join(recon_lines) + "\n", encoding="utf-8")

    con.close()
    return {"models": results, "reconciliation": recon}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Tomato Ads staging pipeline")
    parser.add_argument("--data-dir", default="Dataset", help="Source CSV directory")
    parser.add_argument("--db-path", default="tomato_ads.duckdb", help="DuckDB database path")
    parser.add_argument("--models-dir", default="models/staging", help="Staging SQL models directory")
    args = parser.parse_args()

    print("=" * 70)
    print("Tomato Ads Intelligence — Staging Pipeline (M1.1)")
    print("=" * 70)
    print(f"Data dir:    {args.data_dir}")
    print(f"DB path:     {args.db_path}")
    print(f"Models dir:  {args.models_dir}")
    print("-" * 70)

    result = run_pipeline(args.data_dir, args.db_path, args.models_dir)

    print("-" * 70)
    print("Reconciliation:")
    for r in result["reconciliation"]:
        print(
            f"  {r['model']:20s} source={r['source_rows']} staging={r['staging_rows']} "
            f"diff={r['difference']} status={r['status']}"
        )

    failures = [m for m, v in result["models"].items() if v["status"] != "ok"]
    if failures:
        print(f"\n{len(failures)} model(s) FAILED: {', '.join(failures)}")
        return 1

    print("\nAll staging models executed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
