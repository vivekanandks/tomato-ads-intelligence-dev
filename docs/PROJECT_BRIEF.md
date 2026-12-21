# Project Brief — Tomato Ads Intelligence

Source: `Tomato_Ads_Intelligence_Project_Handoff.md` and `Dataset/metric_spec.md`
and `Dataset/questions.md`. This document consolidates the assessment brief.

## Project Objective

Build an end-to-end analytics product for Tomato that investigates whether its
paid restaurant advertising product, **Boost**, creates incremental business
value. The product must combine:

1. Reproducible data engineering and tested analytical models.
2. Correct answers to the 15 supplied business questions.
3. A defensible causal estimate of advertising incrementality from a staggered
   rollout.
4. A root-cause investigation of an unexplained GMV decline in week 21.
5. Two useful dashboards: one for the ads team and one for restaurants.
6. A deployed, read-only, text-to-SQL AI Analyst grounded in a semantic layer.
7. A two-page executive readout with evidence-backed recommendations.

**Core principle:** Build like a statistician who can engineer a reliable data
product. Do not add statistical complexity for appearance.

## Dataset Description

- ~1.5 million rows (actual: ~1.65M), six months (6 Apr – 4 Oct 2026), nine
  cities, staggered rollout.
- Files: orders, ad_clicks, ad_impressions, campaigns, restaurants, sessions,
  calendar, plus metric_spec.md and questions.md.
- Boost launched in Bengaluru, Hyderabad, Pune, Chennai on 1 June 2026 and in
  the other five cities on 27 July 2026. Restaurants chose whether to buy it.

## Mandatory Requirements

### M1 — Data models (12 pts)
- Star schema or dbt-style analytical models.
- Data tests: uniqueness, not-null, relationships.
- Data dictionary.
- Define ROAS, incremental ROAS, CTR, conversion rate.
- Identify ambiguities in metric spec; document decisions.

### M2 — 15 business questions (15 pts)
- Answer all 15 supplied questions.
- Include answer and query in an answer table.
- Validate against supplied definitions and data.
- Do not substitute invented questions.

### M3 — Incrementality (20 pts)
- Estimate incremental orders and incremental ROAS using staggered rollout.
- Quasi-experimental design: DiD or synthetic control.
- Check assumptions, especially parallel trends.
- Report confidence intervals.
- Compare incremental estimate with naive/attributed ROAS.
- Explain why believable and where uncertainty remains.

### M4 — Week-21 root cause (15 pts)
- Investigate unexplained GMV dip in one city in week 21.
- Decompose GMV = Traffic × Conversion × Average Order Value.
- Drill into relevant segments.
- Identify planted cause and quantify impact.
- Distinguish observed association from causal evidence.

### M5 — Dashboards (10 pts)
- Ads-team dashboard.
- Restaurant-facing dashboard.
- Consistent with documented metric definitions.

### M6 — AI Analyst (18 pts)
- Deploy text-to-SQL analyst grounded in semantic layer.
- Metric definitions in YAML.
- Return number/answer, chart, and SQL used.
- Read-only; refuse data-modifying requests.
- Ask clarifying question when ambiguous.
- Report accuracy on 20 test questions.
- General safeguards, not hardcoded answers.

**Exact API hook:** `POST /api/ask` → `{"answer": "...", "value": <num|null>, "sql": "..."}`

### M7 — Executive readout (10 pts)
- Two-page PDF.
- Explain what is true about Boost.
- Recommend pricing/targeting changes.
- Tie every recommendation to analysis and uncertainty.

## Scoring Summary

| Area | Points |
|---|---|
| Modelling and tests | 12 |
| 15 business questions | 15 |
| Incrementality | 20 |
| Root cause | 15 |
| Dashboards | 10 |
| AI Analyst | 18 |
| Executive readout | 10 |
| Bonus | +30 |

**Prioritise:** incrementality, AI Analyst, root cause, 15 business questions.

## Submission Deliverables

1. Public GitHub repository created after brief unlocked.
2. Live dashboard and AI Analyst link, accessible without login.
3. Two-page executive readout PDF link.
4. Meaningful commits across five assessment days.
5. Reproducible instructions.
6. Live links verified in incognito/private browser.
7. Live link remains up until 31 January 2027.

## Walkthrough Topics

- Why the incrementality estimate is believable.
- Correlation vs. causation in week-21 GMV dip.
- One wrong AI Analyst answer: why wrong, how detected, what safeguards.
