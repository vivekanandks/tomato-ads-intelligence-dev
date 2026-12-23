# Deployment Guide — Tomato Ads Intelligence (`PD-04` / `D-017` / `D-019`)

## Selected Platform: Render (Docker Web Service)

Deploy the unified **FastAPI** application (`app.api.main:app`) as a self-sufficient **Docker** web service on **Render** (no login required, built-in HTTPS). A single service hosts:
- Interactive Ads & Single-Restaurant Dashboards + AI Analyst UI: `GET /`
- AI Analyst API Contract: `POST /api/ask` (`{"question": "..."}` → `{"answer", "value", "sql"}`)
- Verified Database Health Check: `GET /health`
- Two-Page Executive Readout PDF: `GET /executive-readout.pdf`
- Semantic Metric Layer JSON: `GET /api/metrics`

## Self-Sufficient Docker Build Architecture

`.gitignore` and `.dockerignore` exclude raw source CSVs (`Dataset/`) and local database files (`*.duckdb`) so raw assessment data is never committed to Git. To make Docker and Render deployments completely self-sufficient without custom build hooks:

1. **Build-Time Bootstrap (`Dockerfile`):** `RUN python scripts/bootstrap_db.py` downloads `tomato_ads_v1.zip` from the documented CloudFront URL, verifies SHA-256 (`64647657...520e`), ZIP archive integrity, and all 7 required CSVs, executes `scripts/run_pipeline.py` to build `/app/tomato_ads.duckdb`, verifies all 14 analytical tables, and deletes the temporary ZIP and raw CSVs in the **same Docker layer**.
2. **Startup Verification (`CMD`):** On container boot, `python scripts/bootstrap_db.py` checks `TOMATO_DB_PATH` (default `/app/tomato_ads.duckdb`). When the pre-built database is valid, it logs verification in `<50ms` without rebuilding and starts `uvicorn`. If `TOMATO_DB_PATH` points to an absent path (e.g. a newly attached empty disk), it bootstraps the database automatically before accepting traffic; if bootstrapping fails, the container exits non-zero with an explicit `[BOOTSTRAP ERROR]` diagnostic.
3. **Active Health Probe (`GET /health`):** Opens `tomato_ads.duckdb` in `read_only=True` mode and confirms all 14 required tables exist and core marts are non-empty (`HTTP 200` when valid; `HTTP 503` with `missing_tables` / `detail` if missing or incomplete).

## Local Docker Validation

```bash
# 1. Build self-sufficient image (no host database mount required)
docker build -t tomato-ads-intelligence:local .

# 2. Start container
docker run -d --name tomato-ads-local -p 8000:8000 tomato-ads-intelligence:local

# 3. Verify endpoints
curl http://localhost:8000/health
curl -I http://localhost:8000/executive-readout.pdf
curl -X POST http://localhost:8000/api/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the causal incremental ROAS of Boost?"}'
```

## Render Deployment Steps

1. Ensure the target GitHub branch is pushed and repository visibility is set appropriately (no secrets or raw CSVs committed).
2. In Render, select **New → Web Service → Connect GitHub repository**.
3. **Runtime:** `Docker` (auto-detects root `Dockerfile`).
4. **Health Check Path:** `/health`.
5. **Environment Variables:** None required (`PORT` is injected automatically by Render and honored by `Dockerfile` `CMD`; optional overrides: `TOMATO_DB_PATH`, `TOMATO_DATASET_URL`, `TOMATO_DATASET_SHA256`).
6. After deploy completes, open an **incognito/private browser window** and verify:
   - `https://<service>.onrender.com/` (Ads & Single-Restaurant Dashboards + AI Analyst UI)
   - `https://<service>.onrender.com/health` (`{"status":"ok","database":"read_only","tables_verified":14}`)
   - `https://<service>.onrender.com/executive-readout.pdf` (2-page Executive Readout PDF)
   - `POST https://<service>.onrender.com/api/ask`

## Security & Governance Notes

- Zero secrets, API keys, or raw dataset files are stored in Git.
- All runtime database connections use `duckdb.connect(..., read_only=True)`.
- Every AI Analyst SQL query is validated by `app/api/sql_guard.py` (single `SELECT`/`WITH`, 14 allowlisted tables, no SQL comments, no DDL/DML/file-read functions).
- The Restaurant-Facing Dashboard scopes every SQL query to a single `restaurant_id` (`WHERE restaurant_id = ?`) with no cross-restaurant peer listings; because the public submission link is login-free, this is documented as demonstration-level filtering rather than authenticated production access control.

## Continuous Integration (`.github/workflows/ci.yml`)

GitHub Actions runs automatically on pushes and pull requests to `feature/complete-platform-m2-m8` and `master` on a clean `ubuntu-latest` runner (Python 3.12) with zero local files or developer-specific environment variables:
1. Installs dependencies from `requirements.txt`.
2. Runs `python scripts/bootstrap_db.py` twice (first to build and verify `tomato_ads.duckdb`, second to verify idempotent skip).
3. Stages an ephemeral `./Dataset/` CSV fixture from the official CloudFront archive (verifying its SHA-256 digest `64647657...520e` and deleting the ZIP) so M1 staging/reconciliation tests in `tests/conftest.py` and `tests/test_reconciliation.py` can validate deduplication and source-to-mart reconciliation directly against source CSVs.
4. Executes `pytest -v` (complete test suite) and `python analysis/05_ai_analyst_eval/run_evaluation.py` (M6 multi-criteria AI Analyst evaluation).
