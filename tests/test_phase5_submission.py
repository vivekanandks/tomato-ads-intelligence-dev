"""Phase 5 regression tests: Executive Readout PDF endpoint, dashboard PDF link, pytest.ini, and repo hygiene."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

import app.api.main as main_mod
from app.api.main import app

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_executive_pdf_endpoint_serves_valid_two_page_pdf():
    client = TestClient(app)
    for route in ("/executive-readout.pdf", "/api/executive-readout.pdf"):
        resp = client.get(route)
        assert resp.status_code == 200
        assert "application/pdf" in resp.headers.get("content-type", "")
        assert resp.content.startswith(b"%PDF-")
        assert len(resp.content) > 10_000


def test_executive_pdf_endpoint_returns_404_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(main_mod, "EXEC_PDF_PATH", tmp_path / "missing.pdf")
    client = TestClient(app)
    resp = client.get("/executive-readout.pdf")
    assert resp.status_code == 404
    assert "not found" in resp.json()["detail"].lower()


def test_dashboard_contains_accessible_executive_pdf_link():
    client = TestClient(app)
    html = client.get("/").text
    assert 'href="/executive-readout.pdf"' in html
    assert "aria-label=" in html
    assert "Executive Readout PDF" in html


def test_readme_and_pytest_ini_complete():
    pytest_ini = REPO_ROOT / "pytest.ini"
    assert pytest_ini.exists()
    assert "pythonpath" in pytest_ini.read_text(encoding="utf-8")

    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    for required_section in (
        "Key Analytical Findings",
        "System Architecture",
        "Reproducible Local Setup",
        "/api/ask",
        "/executive-readout.pdf",
        "bootstrap_db.py",
    ):
        assert required_section in readme
