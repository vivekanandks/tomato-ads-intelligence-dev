# Milestone Tracker — Tomato Ads Intelligence

| Milestone | Target Date | Status | Deliverables | Notes |
|---|---|---|---|---|
| M0: Data inspection & documentation | 21 Dec 2026 | Complete | Data audit, AGENTS.md, README.md, docs/*, project-management/* | Git init + first commit done |
| M1: Data models & tests | 22 Dec 2026 | Complete | Staging, intermediate, and mart models, data tests, data dictionary, metric decisions | 7 staging + 4 intermediate + 10 mart models; 152 tests passing |
| M2: 15 business questions | 22 Dec 2026 | Complete | Answer table with SQL for all 15 questions + sensitivity checks | `analysis/02_business_questions/*` (Q01–Q15 verified) |
| M3: Incrementality (DiD) | 22 Dec 2026 | Complete | CS-DiD estimator, panel, parallel trends, CIs, placebo, naive vs iROAS | `analysis/03_incrementality/*`; iROAS 0.98x vs attributed 3.11x (`D-016`) |
| M4: Week-21 root cause | 22 Dec 2026 | Complete | LMDI decomposition, Android 7.4.0 UPI bug isolated (~₹349k loss) | `analysis/04_root_cause/*` |
| M5: Dashboards + AI Analyst | 22 Dec 2026 | Complete | FastAPI unified Ads/Restaurant dashboards, semantic YAML, `POST /api/ask`, SQL guard | `semantic/metrics.yml`, `app/api/*` |
| M6: AI Analyst evaluation | 23 Dec 2026 | Complete | 26/26 evaluation suite passing (20 original + 6 regression checks), failure case & D-018 fixes verified | `analysis/05_ai_analyst_eval/*`, `tests/test_ai_analyst_regressions.py` |
| M7: Deployment + executive PDF | 22 Dec 2026 | Implemented (live deploy pending) | Dockerfile, Procfile, `docs/DEPLOYMENT.md`, `requirements.txt`, 2-page PDF (`docs/Tomato_Ads_Executive_Readout.pdf`) | Local Docker validated; live Render deploy requires external account |
| M8: Final verification + submission | 23 Dec 2026 | Ready for live deploy | Local pipeline, Docker container, and 186/186 pytest verified; public link check pending after Render deploy | Do not mark submitted until live link verified in incognito |

**Scoring priority:** Incrementality (20), AI Analyst (18), Root cause (15), 15 business questions (15) before bonus features.
