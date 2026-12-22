# Deployment Guide — Tomato Ads Intelligence (`PD-04` Resolved)

## Selected Platform: Render (Free / Low-Cost Web Service)

**Decision (`PD-04`):** Deploy the unified **FastAPI** application (`app.api.main:app`) — which serves the interactive Ads & Restaurant dashboards at `/`, the health check at `/health`, the semantic layer at `/api/metrics`, and the exact AI Analyst hook at `POST /api/ask` — as a Dockerized web service on **Render** (no login required, free/low-cost tier, built-in HTTPS).

## Local Run

```bash
python scripts/run_pipeline.py
uvicorn app.api.main:app --host 0.0.0.0 --port 8000
```

- Dashboard UI: `http://localhost:8000/`
- Health check: `http://localhost:8000/health`
- AI Analyst hook: `POST http://localhost:8000/api/ask` with `{"question": "..."}`
- OpenAPI docs: `http://localhost:8000/docs`

## Render Deployment Steps

1. Push the repository (without secrets or raw datasets if restricted by terms) to GitHub.
2. In Render, click **New → Web Service → Connect repository**.
3. Runtime: **Docker** (uses repository `Dockerfile`).
4. Build command: auto-detected from `Dockerfile`.
5. Health check path: `/health`.
6. Environment variables: none required (read-only DuckDB path defaults to `./tomato_ads.duckdb`).
7. Because `.gitignore` excludes `Dataset/` and `*.duckdb`, build `tomato_ads.duckdb` from the documented dataset URL during Render build/startup (or attach a Render persistent disk containing `tomato_ads.duckdb`). Example build step:
   ```bash
   curl -L -o tomato_ads_v1.zip https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832535136-tomato_ads_v1.zip && unzip -q tomato_ads_v1.zip && python scripts/run_pipeline.py && rm -f tomato_ads_v1.zip
   ```

## Security Notes

- No secrets or API keys are committed to Git.
- DuckDB is opened in strict `read_only=True` mode by all API endpoints.
- All AI Analyst queries pass through `app/api/sql_guard.py` (single `SELECT`/`WITH`, allowlisted tables, no comments or DDL/DML).
