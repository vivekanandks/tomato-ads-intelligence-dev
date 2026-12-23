"""Phase 1 regression tests: DuckDB bootstrap, archive integrity, and /health verification."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

from app.api.main import app
from scripts.bootstrap_db import (
    REQUIRED_TABLES,
    BootstrapError,
    bootstrap_database,
    verify_database,
)


def _write_minimal_dataset_zip(zip_path: Path, omit_csv: str | None = None) -> str:
    """Create a valid 7-CSV dataset ZIP archive that runs cleanly through run_pipeline.py."""
    csv_payloads = {
        "restaurants.csv": (
            "restaurant_id,name,city,cuisine,rating,avg_item_price,onboarded_at\n"
            "RBEN001,Ben Pizza 1,Bengaluru,Pizza,4.3,320,2026-01-10\n"
            "RKOL001,Kol Biryani 1,Kolkata,Biryani,4.1,280,2026-02-05\n"
        ),
        "campaigns.csv": (
            "campaign_id,restaurant_id,start_date,end_date,cpc_bid_inr,daily_budget_inr,objective\n"
            "CMP001,RBEN001,2026-06-05,2026-09-30,10.0,500.0,orders\n"
        ),
        "ad_impressions.csv": (
            "campaign_id,date,impressions,viewable_impressions\n"
            "CMP001,2026-06-06,1000,700\n"
        ),
        "ad_clicks.csv": (
            "click_id,restaurant_id,customer_id,click_ts,campaign_id,cost_inr,platform\n"
            "CLK001,RBEN001,CUST001,2026-06-06 12:00:00,CMP001,9.5,android\n"
        ),
        "orders.csv": (
            "order_id,restaurant_id,customer_id,city,order_ts,platform,app_version,payment_method,items_value_inr,delivery_fee_inr,discount_inr,status\n"
            "ORD001,RBEN001,CUST001,Bangalore,2026-06-06 13:00:00,android,7.3.5,UPI,500,40,20,delivered\n"
            "ORD002,RKOL001,CUST002,Calcutta,2026-08-25 19:00:00,android,7.4.0,UPI,450,35,0,payment_failed\n"
        ),
        "sessions.csv": (
            "city,date,platform,app_version,sessions\n"
            "Bengaluru,2026-06-06,android,7.3.5,120\n"
            "Kolkata,2026-08-25,android,7.4.0,95\n"
        ),
        "calendar.csv": (
            "date,city,rain_mm,is_festival,festival_name\n"
            "2026-04-06,Bengaluru,0.0,false,\n"
            "2026-06-06,Bengaluru,2.1,false,\n"
            "2026-08-25,Kolkata,18.4,false,\n"
            "2026-10-04,Kolkata,0.0,false,\n"
        ),
    }
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, body in csv_payloads.items():
            if name == omit_csv:
                continue
            zf.writestr(name, body)
    return hashlib.sha256(zip_path.read_bytes()).hexdigest()


def test_health_with_valid_database():
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "read_only"
    assert body["tables_verified"] == len(REQUIRED_TABLES) == 14


def test_health_fails_explicitly_when_database_missing(tmp_path, monkeypatch):
    missing_db = tmp_path / "does_not_exist.duckdb"
    monkeypatch.setenv("TOMATO_DB_PATH", str(missing_db))
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "error"
    assert body["database"] == "missing"
    assert set(body["missing_tables"]) == set(REQUIRED_TABLES)
    assert "not found" in body["detail"].lower()


def test_health_fails_explicitly_when_tables_incomplete(tmp_path, monkeypatch):
    partial_db = tmp_path / "partial.duckdb"
    con = duckdb.connect(str(partial_db))
    con.execute("CREATE TABLE dim_cities AS SELECT 'Mumbai' AS city")
    con.close()

    monkeypatch.setenv("TOMATO_DB_PATH", str(partial_db))
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "error"
    assert body["database"] == "incomplete"
    assert "fct_orders" in body["missing_tables"]
    assert "dim_cities" not in body["missing_tables"]


def test_bootstrap_skips_rebuild_when_valid_db_present():
    res = bootstrap_database()  # Uses default repo tomato_ads.duckdb
    assert res["action"] == "skipped"
    assert res["health"]["ok"] is True
    assert res["health"]["tables_verified"] == 14


def test_bootstrap_builds_missing_db_and_cleans_temp_files(tmp_path, monkeypatch):
    zip_file = tmp_path / "fixture_dataset.zip"
    sha = _write_minimal_dataset_zip(zip_file)
    target_db = tmp_path / "nested" / "bootstrapped.duckdb"
    assert not target_db.exists()

    res = bootstrap_database(
        db_path=target_db,
        dataset_url=zip_file.as_uri(),
        expected_sha256=sha,
    )
    assert res["action"] == "built"
    assert target_db.exists()
    check = verify_database(target_db)
    assert check["ok"] is True
    assert check["tables_verified"] == 14

    # Subsequent run must skip rebuild without modifying existing DB
    mtime_before = target_db.stat().st_mtime_ns
    res2 = bootstrap_database(db_path=target_db, dataset_url="https://invalid.example/should-not-download.zip")
    assert res2["action"] == "skipped"
    assert target_db.stat().st_mtime_ns == mtime_before

    # Point FastAPI at bootstrapped DB and verify /health passes
    monkeypatch.setenv("TOMATO_DB_PATH", str(target_db))
    client = TestClient(app)
    assert client.get("/health").status_code == 200


def test_bootstrap_actionable_errors_on_corrupt_or_incomplete_archive(tmp_path):
    # 1. Corrupt non-ZIP payload
    bad_zip = tmp_path / "not_a_zip.zip"
    bad_zip.write_text("not a zip archive", encoding="utf-8")
    with pytest.raises(BootstrapError, match="not a valid ZIP"):
        bootstrap_database(
            db_path=tmp_path / "out1.duckdb",
            dataset_url=bad_zip.as_uri(),
            expected_sha256="",
        )

    # 2. Missing required CSV inside valid ZIP
    incomplete_zip = tmp_path / "missing_clicks.zip"
    sha = _write_minimal_dataset_zip(incomplete_zip, omit_csv="ad_clicks.csv")
    with pytest.raises(BootstrapError, match="ad_clicks.csv"):
        bootstrap_database(
            db_path=tmp_path / "out2.duckdb",
            dataset_url=incomplete_zip.as_uri(),
            expected_sha256=sha,
        )

    # 3. SHA-256 mismatch
    valid_zip = tmp_path / "valid.zip"
    _write_minimal_dataset_zip(valid_zip)
    with pytest.raises(BootstrapError, match="SHA-256 mismatch"):
        bootstrap_database(
            db_path=tmp_path / "out3.duckdb",
            dataset_url=valid_zip.as_uri(),
            expected_sha256="0" * 64,
        )


def test_bootstrap_rejects_zip_slip_and_sibling_prefix_traversal(tmp_path):
    """Verify resolved-path containment rejects both parent traversal and sibling-prefix bypasses."""
    from scripts.bootstrap_db import _extract_and_verify_csvs

    extract_dir = tmp_path / "extracted"
    extract_dir.mkdir()

    # 1. Classic parent directory traversal (../escape.csv)
    slip_zip = tmp_path / "slip.zip"
    with zipfile.ZipFile(slip_zip, "w") as zf:
        zf.writestr("../escape.csv", "malicious")
    with pytest.raises(BootstrapError, match="Unsafe path"):
        _extract_and_verify_csvs(slip_zip, extract_dir)

    # 2. Sibling-prefix traversal (../extracted_evil/orders.csv starts with str(extract_dir)
    #    under naive string prefix checks, so only Path.is_relative_to catches it)
    sibling_zip = tmp_path / "sibling_prefix.zip"
    with zipfile.ZipFile(sibling_zip, "w") as zf:
        zf.writestr("../extracted_evil/orders.csv", "malicious")
    with pytest.raises(BootstrapError, match="Unsafe path"):
        _extract_and_verify_csvs(sibling_zip, extract_dir)

