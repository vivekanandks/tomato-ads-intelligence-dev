"""Self-sufficient DuckDB bootstrap and health verification for Tomato Ads Intelligence.

Ensures `tomato_ads.duckdb` exists and contains all 14 required analytical tables:
  1. If a valid database already exists at `TOMATO_DB_PATH` (default `./tomato_ads.duckdb`),
     verification succeeds in read-only mode and no rebuild is performed.
  2. If the database is absent (or `--force` is passed), downloads the official dataset
     archive from `TOMATO_DATASET_URL` into an isolated temporary directory, verifies
     ZIP integrity and all 7 required source CSVs, runs `scripts/run_pipeline.py` to build
     the database atomically, verifies all 14 analytical tables, and removes the temporary
     ZIP and raw CSV files unconditionally.
  3. Any download, archive, extraction, pipeline, or validation failure raises an explicit,
     actionable `BootstrapError` and exits non-zero.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import duckdb

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.run_pipeline import run_pipeline  # noqa: E402

DEFAULT_DATASET_URL = (
    "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832535136-tomato_ads_v1.zip"
)
OFFICIAL_DATASET_SHA256 = (
    "64647657e72c85864ff12d0c97c4c4aed2d914c246ba5d445dc35df0cbef520e"
)

REQUIRED_CSVS: tuple[str, ...] = (
    "orders.csv",
    "ad_clicks.csv",
    "ad_impressions.csv",
    "campaigns.csv",
    "restaurants.csv",
    "sessions.csv",
    "calendar.csv",
)

REQUIRED_TABLES: tuple[str, ...] = (
    "dim_cities",
    "dim_restaurants",
    "dim_campaigns",
    "dim_calendar",
    "fct_orders",
    "fct_ad_clicks",
    "fct_ad_impressions",
    "fct_sessions",
    "int_dates",
    "int_orders",
    "int_clicks",
    "int_attribution",
    "mart_daily_metrics",
    "mart_incrementality",
)

NON_EMPTY_CORE_TABLES: tuple[str, ...] = (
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
)


class BootstrapError(RuntimeError):
    """Explicit, actionable database bootstrap failure."""


def get_db_path(db_path: str | Path | None = None) -> Path:
    if db_path is not None:
        return Path(db_path)
    env_path = os.environ.get("TOMATO_DB_PATH")
    return Path(env_path) if env_path else (REPO_ROOT / "tomato_ads.duckdb")


def verify_database(db_path: str | Path | None = None) -> dict[str, Any]:
    """Verify DuckDB file existence, readability, required tables, and non-empty marts."""
    target = get_db_path(db_path)
    if not target.exists() or not target.is_file():
        return {
            "ok": False,
            "status": "error",
            "database": "missing",
            "missing_tables": list(REQUIRED_TABLES),
            "detail": (
                f"DuckDB database not found at '{target}'. "
                "Run 'python scripts/bootstrap_db.py' or mount a valid tomato_ads.duckdb."
            ),
        }

    if target.stat().st_size == 0:
        return {
            "ok": False,
            "status": "error",
            "database": "corrupt",
            "missing_tables": list(REQUIRED_TABLES),
            "detail": f"DuckDB database at '{target}' is 0 bytes.",
        }

    try:
        con = duckdb.connect(str(target), read_only=True)
        try:
            present = {
                row[0].lower()
                for row in con.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
                ).fetchall()
            }
            missing = [t for t in REQUIRED_TABLES if t.lower() not in present]
            if missing:
                return {
                    "ok": False,
                    "status": "error",
                    "database": "incomplete",
                    "missing_tables": missing,
                    "detail": (
                        f"Database at '{target}' is missing {len(missing)} required table(s): "
                        f"{', '.join(missing)}."
                    ),
                }

            empty_tables = []
            for tbl in NON_EMPTY_CORE_TABLES:
                cnt = con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
                if not cnt or int(cnt) <= 0:
                    empty_tables.append(tbl)

            if empty_tables:
                return {
                    "ok": False,
                    "status": "error",
                    "database": "empty",
                    "missing_tables": [],
                    "empty_tables": empty_tables,
                    "detail": (
                        f"Database at '{target}' has empty core table(s): {', '.join(empty_tables)}."
                    ),
                }

            return {
                "ok": True,
                "status": "ok",
                "database": "read_only",
                "tables_verified": len(REQUIRED_TABLES),
            }
        finally:
            con.close()
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "status": "error",
            "database": "unreadable",
            "missing_tables": list(REQUIRED_TABLES),
            "detail": f"Failed to open or query DuckDB at '{target}': {exc}",
        }


def _download_archive(url: str, dest_zip: Path, expected_sha256: str | None = None) -> None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "tomato-ads-bootstrap/1.0"})
        with urllib.request.urlopen(req, timeout=180) as resp, open(dest_zip, "wb") as out_fh:
            shutil.copyfileobj(resp, out_fh)
    except urllib.error.HTTPError as exc:
        raise BootstrapError(
            f"Dataset download failed with HTTP {exc.code} from '{url}'. "
            "Verify TOMATO_DATASET_URL or network connectivity."
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise BootstrapError(
            f"Failed to download dataset archive from '{url}': {exc}. "
            "Set TOMATO_DATASET_URL to a reachable archive or mount tomato_ads.duckdb."
        ) from exc

    if not dest_zip.exists() or dest_zip.stat().st_size == 0:
        raise BootstrapError(f"Downloaded archive from '{url}' is empty.")

    if expected_sha256:
        digest = hashlib.sha256(dest_zip.read_bytes()).hexdigest()
        if digest.lower() != expected_sha256.lower():
            raise BootstrapError(
                f"Dataset SHA-256 mismatch for '{url}': expected {expected_sha256}, got {digest}."
            )


def _extract_and_verify_csvs(zip_path: Path, extract_root: Path) -> Path:
    if not zipfile.is_zipfile(zip_path):
        raise BootstrapError(f"Downloaded file '{zip_path.name}' is not a valid ZIP archive.")

    with zipfile.ZipFile(zip_path, "r") as zf:
        corrupt_member = zf.testzip()
        if corrupt_member is not None:
            raise BootstrapError(f"Corrupt member '{corrupt_member}' detected inside dataset ZIP.")

        root_resolved = extract_root.resolve()
        for member in zf.infolist():
            target_path = (extract_root / member.filename).resolve()
            if not str(target_path).startswith(str(root_resolved)):
                raise BootstrapError(f"Unsafe path '{member.filename}' rejected during ZIP extraction.")
        zf.extractall(extract_root)

    # Locate directory containing orders.csv (handles flat or single-folder archives)
    candidates = list(extract_root.rglob("orders.csv"))
    if not candidates:
        raise BootstrapError(
            "Extracted ZIP archive does not contain 'orders.csv'. "
            f"Expected CSVs: {', '.join(REQUIRED_CSVS)}."
        )
    csv_dir = candidates[0].parent

    missing_or_empty = []
    for csv_name in REQUIRED_CSVS:
        p = csv_dir / csv_name
        if not p.exists() or not p.is_file() or p.stat().st_size == 0:
            missing_or_empty.append(csv_name)

    if missing_or_empty:
        raise BootstrapError(
            "Dataset extraction integrity check failed; missing or empty CSV file(s): "
            f"{', '.join(missing_or_empty)}."
        )

    return csv_dir


def bootstrap_database(
    db_path: str | Path | None = None,
    dataset_url: str | None = None,
    expected_sha256: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Ensure a valid DuckDB exists at `db_path`, bootstrapping from `dataset_url` if absent."""
    target_db = get_db_path(db_path).resolve()

    if not force and target_db.exists():
        check = verify_database(target_db)
        if check["ok"]:
            print(
                f"[bootstrap] Existing valid DuckDB verified at '{target_db}' "
                f"({check['tables_verified']} tables); skipping rebuild."
            )
            return {"action": "skipped", "db_path": str(target_db), "health": check}
        raise BootstrapError(
            f"Existing DuckDB at '{target_db}' failed validation ({check['detail']}). "
            "Remove the invalid file or pass --force to rebuild."
        )

    url = dataset_url or os.environ.get("TOMATO_DATASET_URL") or DEFAULT_DATASET_URL
    sha = expected_sha256 if expected_sha256 is not None else os.environ.get("TOMATO_DATASET_SHA256")
    if sha is None and url == DEFAULT_DATASET_URL:
        sha = OFFICIAL_DATASET_SHA256

    print(f"[bootstrap] DuckDB not found at '{target_db}'. Bootstrapping from '{url}'...")
    target_db.parent.mkdir(parents=True, exist_ok=True)
    tmp_root = Path(tempfile.mkdtemp(prefix="tomato_bootstrap_"))
    try:
        zip_path = tmp_root / "tomato_ads_v1.zip"
        extract_dir = tmp_root / "extracted"
        extract_dir.mkdir(parents=True, exist_ok=True)
        tmp_db = tmp_root / "tomato_ads_build.duckdb"

        _download_archive(url, zip_path, expected_sha256=sha)
        csv_dir = _extract_and_verify_csvs(zip_path, extract_dir)

        prev_cwd = Path.cwd()
        try:
            os.chdir(tmp_root)
            run_pipeline(
                data_dir=csv_dir,
                db_path=tmp_db,
                models_dir=REPO_ROOT / "models" / "staging",
                int_models_dir=REPO_ROOT / "models" / "intermediate",
                marts_models_dir=REPO_ROOT / "models" / "marts",
            )
        finally:
            os.chdir(prev_cwd)

        check = verify_database(tmp_db)
        if not check["ok"]:
            raise BootstrapError(
                f"Pipeline completed but generated DuckDB failed verification: {check['detail']}"
            )

        if target_db.exists():
            target_db.unlink()
        shutil.move(str(tmp_db), str(target_db))
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)

    final_check = verify_database(target_db)
    if not final_check["ok"]:
        raise BootstrapError(f"Post-move verification failed for '{target_db}': {final_check['detail']}")

    print(
        f"[bootstrap] Successfully built and verified '{target_db}' "
        f"({final_check['tables_verified']} tables). Temporary ZIP and raw CSVs removed."
    )
    return {"action": "built", "db_path": str(target_db), "health": final_check}


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap and verify tomato_ads.duckdb")
    parser.add_argument("--db-path", default=None, help="Path to tomato_ads.duckdb")
    parser.add_argument("--dataset-url", default=None, help="Override dataset ZIP URL")
    parser.add_argument("--sha256", default=None, help="Optional expected SHA-256 of dataset ZIP")
    parser.add_argument("--force", action="store_true", help="Force rebuild even if DB exists")
    args = parser.parse_args()

    try:
        bootstrap_database(
            db_path=args.db_path,
            dataset_url=args.dataset_url,
            expected_sha256=args.sha256,
            force=args.force,
        )
        return 0
    except BootstrapError as exc:
        print(f"[BOOTSTRAP ERROR] {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"[BOOTSTRAP UNEXPECTED ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
