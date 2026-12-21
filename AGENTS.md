# AGENTS.md — Tomato Ads Intelligence Project

## Purpose

This file establishes the operating contract for every AI coding agent and human
collaborator working on the Tomato Ads Intelligence project. The repository is
the single source of truth. No collaborator should assume knowledge of another
collaborator's conversation history.

## Operating Principles

1. **Read before acting.** Always read the project brief, the latest
   `project-management/PROJECT_LEDGER.md`, and existing implementations before
   starting a new task.
2. **Inspect before creating.** Do not overwrite or recreate working code
   without checking what already exists.
3. **Preserve architectural decisions.** Do not change established stack,
   models, or API contracts without a documented reason and ledger update.
4. **Never fabricate.** Never invent dataset findings, analytical results,
   schemas, columns, planted causes, answer-key values, or test outcomes.
   Derive everything from source files and executed analysis.
5. **Consistent definitions.** Keep analytical metric definitions identical
   across SQL, Python, APIs, and dashboards. The semantic YAML layer is the
   canonical source for metric definitions.
6. **Statistics before storytelling.** Define estimands, units, assumptions,
   diagnostics, uncertainty, and limitations before making causal claims.
   Report effect sizes, confidence intervals, sample sizes, and practical
   significance — not just p-values.
7. **Validate with tests.** Every meaningful change must be accompanied by or
   validated against appropriate tests (pytest, SQL/data tests).
8. **Document decisions.** Record every meaningful implementation decision in
   `docs/DECISIONS.md` with rationale.
9. **Update the ledger.** After every meaningful development session, update
   `project-management/PROJECT_LEDGER.md` with files changed, commands/tests
   run, pass/fail status, known issues, and next steps.
10. **No scope creep.** Do not silently change scope or introduce unnecessary
    dependencies. Bonus features only after mandatory requirements are
    demonstrably complete.
11. **No destructive Git operations.** Avoid force pushes, history rewriting,
    or branch deletions without team coordination.
12. **No secrets.** Never commit credentials, API keys, private keys, or
    sensitive data. Use `.env.example` and `.gitignore`.

## Required Files Every Agent Should Read First

1. `project-management/PROJECT_LEDGER.md` — current status and next steps
2. `docs/PROJECT_BRIEF.md` — assessment requirements and mandatory items
3. `docs/DECISIONS.md` — recorded metric and architectural decisions
4. `docs/DATA_DICTIONARY.md` — schema, grains, keys
5. `docs/METRIC_DEFINITIONS.md` — ROAS, CTR, conversion rate, incremental ROAS
6. `docs/ANALYTICAL_METHODOLOGY.md` — statistical approach and estimands
7. `AGENTS.md` — this file

## Repository Structure

```
tomato-ads-intelligence/
├── AGENTS.md
├── README.md
├── docs/
│   ├── PROJECT_BRIEF.md
│   ├── ARCHITECTURE.md
│   ├── DATA_DICTIONARY.md
│   ├── METRIC_DEFINITIONS.md
│   ├── ANALYTICAL_METHODOLOGY.md
│   └── DECISIONS.md
├── project-management/
│   ├── PROJECT_LEDGER.md
│   ├── MILESTONE_TRACKER.md
│   ├── TASKS.md
│   └── BLOCKERS.md
├── data/
│   ├── README.md
│   └── processed/
├── models/
│   ├── staging/
│   ├── intermediate/
│   └── marts/
├── semantic/
│   └── metrics.yml
├── analysis/
│   ├── 01_data_audit/
│   ├── 02_business_questions/
│   ├── 03_incrementality/
│   └── 04_week21_root_cause/
├── app/
│   ├── api/
│   ├── dashboards/
│   └── shared/
├── tests/
│   ├── data/
│   ├── metrics/
│   ├── api/
│   └── ai_analyst/
└── scripts/
```

## AI Analyst API Contract (Preserve Exactly)

**Route:** `POST /api/ask`
**Request:** `{"question": "..."}`
**Response:** `{"answer": "<text>", "value": <number or null>, "sql": "<the SQL>"}`

Do not change route, method, request field, or response field names/types.
Additional response fields are allowed only if they do not break the contract.

## Commit Hygiene

- Commits should be spread across the five assessment days (21–27 Dec 2026).
- Each commit should have a clear message describing what was done.
- Do not commit raw assessment dataset unless terms permit it.
- Verify all links in an incognito/private browser before submission.
