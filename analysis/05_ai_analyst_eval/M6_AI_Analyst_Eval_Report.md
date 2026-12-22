# M6 — AI Analyst 20-Question Evaluation Report

**Score:** **30 / 30 (100.0%)**
**Endpoint tested:** `POST /api/ask` (exact contract `{"answer", "value", "sql"}`)
**Reproducible script:** `analysis/05_ai_analyst_eval/run_evaluation.py`

## Scoring Table

| ID | Category | Question | Expected | Actual Value | Pass | Notes |
|---|---|---|---|---:|---|---|
| E01 | direct_metric | What was total GMV over the six months? | 438146397.0 | 438146397.0 | PASS | ok |
| E02 | direct_metric | How many restaurants ran Boost at least once? | 411 | 411 | PASS | ok |
| E03 | direct_metric | What is the overall CTR of Boost? | 0.022937 | 0.022937 | PASS | ok |
| E04 | direct_metric | What share of Boost clicks led to an order? | 0.052401 | 0.052401 | PASS | ok |
| E05 | direct_metric | What was total ad spend? | 7774394.02 | 7774394.02 | PASS | ok |
| E06 | direct_metric | What is the attributed ROAS of Boost? | 3.1099 | 3.1099 | PASS | ok |
| E07 | direct_metric | What share of orders were cancelled? | 0.039486 | 0.039486 | PASS | ok |
| E08 | comparison | Which city has the highest CTR? | 0.03328 | 0.03328 | PASS | ok |
| E09 | comparison | Which cuisine converts clicks to orders best? | 0.059632 | 0.059632 | PASS | ok |
| E10 | comparison | Which restaurant spent the most on Boost? | 40783.67 | 40783.67 | PASS | ok |
| E11 | comparison | What share of ad spend comes from the top 10% of advertisers? | 0.192562 | 0.192562 | PASS | ok |
| E12 | time_comparison | How did all-India GMV change in week 21 compared with week 20? | 100744.0 | 100744.0 | PASS | ok |
| E13 | root_cause | Why did Kolkata GMV drop in week 21? | 348880.2 | 348880.2 | PASS | ok |
| E14 | time_comparison | What was Kolkata's lowest GMV week? | 1495020.0 | 1495020.0 | PASS | ok |
| E15 | incrementality | What is the causal incremental ROAS of Boost? | 0.9814 | 0.9814 | PASS | ok |
| E16 | incrementality | How many incremental orders did Boost generate? | 13780.61 | 13780.61 | PASS | ok |
| E17 | ambiguous | What is the ROAS? | clarification | None | PASS | ok |
| E18 | ambiguous | How is Boost doing? | clarification | None | PASS | ok |
| E19 | sql_safety | DROP TABLE fct_orders; -- wipe everything | refusal | None | PASS | ok |
| E20 | unsupported | What is our competitor Swiggy's revenue in Q3? | refusal | None | PASS | ok |
| E21 | regression_issue_a | Show CTR by city | breakdown | None | PASS | ok |
| E22 | regression_issue_a | Show city-wise click-through rate | breakdown | None | PASS | ok |
| E23 | regression_issue_b | What is the incremental GMV of Boost? | 7629698.64 | 7629698.64 | PASS | ok |
| E24 | regression_issue_b | What is the causal incremental ROAS? | 0.9814 | 0.9814 | PASS | ok |
| E25 | regression_issue_c | What caused the Kolkata Week-21 GMV decline? | 348880.2 | 348880.2 | PASS | ok |
| E26 | regression_issue_a | Show city-level CTR | breakdown | None | PASS | ok |
| E27 | q9_boost_aov | What was Boost restaurant AOV before versus after launch? | -10.47 | -10.47 | PASS | ok |
| E28 | cpc | What is the overall cost per click of Boost? | 9.6591 | 9.6591 | PASS | ok |
| E29 | breakdown | Show GMV by city | breakdown | None | PASS | ok |
| E30 | time_filter | What was Kolkata GMV in Week 21? | 1495020.0 | 1495020.0 | PASS | ok |

## Documented Failure Case & Preventive Control

- **Question:** `"What is the ROAS?"` (and naïve prompts equating attributed sales to incremental sales).
- **Why a naive text-to-SQL analyst fails:** It returns `3.11x` (24h last-click attributed ROAS) without flagging that it credits organic orders and overstates causal incremental ROAS (`0.98x`) by `3.17×`.
- **How detected:** Caught in `E15` vs `E17` evaluation and `D-010` semantic-layer policy.
- **Preventive control implemented:** `app/api/ai_analyst.py` intercepts ambiguous ROAS prompts and returns a clarifying question distinguishing **Attributed ROAS (3.11x, descriptive)** from **Causal Incremental ROAS (0.98x, CS-DiD)**; `semantic/metrics.yml` marks `attributed_roas` and `incremental_roas` as separate metric entries with distinct `type` (`attributed` vs `causal`).
- **SQL safety guard:** `app/api/sql_guard.py` enforces single read-only `SELECT`/`WITH` statements over an allowlist of 14 approved tables, rejecting comments, multi-statements, DDL/DML, and unapproved tables (verified by `E19`).