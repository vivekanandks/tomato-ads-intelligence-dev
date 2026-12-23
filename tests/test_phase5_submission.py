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


def test_ci_workflow_walkthrough_notes_and_expanded_m6_report():
    import yaml

    ci_path = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_path.exists()
    ci_cfg = yaml.safe_load(ci_path.read_text(encoding="utf-8"))
    assert ci_cfg["jobs"]["verify"]["runs-on"] == "ubuntu-latest"
    steps_blob = "\n".join(str(s.get("run", "")) for s in ci_cfg["jobs"]["verify"]["steps"])
    assert "bootstrap_db.py" in steps_blob
    assert "pytest" in steps_blob
    assert "run_evaluation.py" in steps_blob

    walkthrough = (REPO_ROOT / "docs" / "WALKTHROUGH_NOTES.md").read_text(encoding="utf-8")
    for topic in ("Callaway", "Week-21", "Correlation vs. Causation", "AI Analyst Failure Case"):
        assert topic in walkthrough

    m6_report = (REPO_ROOT / "analysis" / "05_ai_analyst_eval" / "M6_AI_Analyst_Eval_Report.md").read_text(
        encoding="utf-8"
    )
    for dim in (
        "Numerical Accuracy",
        "SQL Execution & Read-Only Guard",
        "Semantic-Layer Adherence",
        "Grain & Filter Accuracy",
        "Ambiguity Handling",
        "Adversarial & Out-of-Scope Safety",
        "Chart & Table Suitability",
    ):
        assert dim in m6_report

