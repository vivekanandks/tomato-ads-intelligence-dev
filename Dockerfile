FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy SQL models and pipeline scripts before app/docs so the DuckDB bootstrap
# layer stays cached unless models or bootstrap scripts change.
COPY models/ ./models/
COPY scripts/run_pipeline.py scripts/bootstrap_db.py ./scripts/

# Build tomato_ads.duckdb inside the image by default so Render / Docker deployments
# are completely self-sufficient (temporary ZIP and raw CSVs are deleted in the same layer).
# Pass --build-arg BOOTSTRAP_AT_BUILD=false to test runtime startup bootstrapping.
ARG BOOTSTRAP_AT_BUILD=true
RUN if [ "$BOOTSTRAP_AT_BUILD" = "true" ]; then python scripts/bootstrap_db.py; fi

COPY . .

ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "python scripts/bootstrap_db.py && exec uvicorn app.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
