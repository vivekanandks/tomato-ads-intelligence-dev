# Interview Walkthrough Notes — Tomato Ads Intelligence

Reference brief for defending the methodology, statistical conclusions, and AI Analyst safeguards in a technical walkthrough (*"Why should we believe your conclusion?"*). All figures trace directly to executed scripts and persisted artifacts in this repository.

---

## 1. Callaway–Sant'Anna DiD Methodology & Credibility (M3 — 20 pts)

### Core Conclusion
- **Sales' attributed ROAS (`3.11x`) overstates Boost's causal return by `3.17×`.**
- Under our primary **Callaway–Sant'Anna (2021) group-time `ATT(g, t)`** estimator (`D-016`), Boost generated:
  - **ATT GMV:** `+₹1,499.25 / restaurant-week` (restaurant-clustered 95% CI: `[₹1,071.66, ₹1,926.84]`, `p = 6.32e-12`; city-clustered SE = `₹152.99`; Rademacher wild cluster bootstrap `B = 999` SE = `₹155.50`).
  - **ATT Delivered Orders:** `+2.71 orders / restaurant-week` (95% CI: `[2.09, 3.33]`, `p = 1.55e-17`).
  - **Total Incremental GMV (`5,089` treated post-adoption restaurant-weeks):** `₹7,629,698.64` (95% CI: `[₹5,453,691.61, ₹9,805,705.67]`).
  - **Total Incremental Orders:** `13,781` (95% CI: `[10,612, 16,950]`).
  - **Causal Incremental ROAS (iROAS):** **`0.9814x` (`0.98x`)** against total ad spend `₹7,774,394.02` (restaurant-clustered 95% CI: `[0.70x, 1.26x]`; city-clustered 95% CI: `[0.79x, 1.18x]`; in-flight spend sensitivity `0.9818x`).

### Why This Design & Estimator Are Defensible
1. **Treatment unit matches the data-generating process (`D-009`):** Boost launched in two city waves (Group 1: Bengaluru, Chennai, Hyderabad, Pune on `2026-06-01`; Group 2: Ahmedabad, Delhi, Jaipur, Kolkata, Mumbai on `2026-07-27`), and individual restaurants chose whether to buy campaigns across **6 staggered adoption cohorts** (W9–W11 and W17–W19). Our balanced panel has `1,080 × 26 = 28,080` restaurant-weeks (`411` treated, `669` never-treated controls across all 9 cities) and reconciles exactly to `fct_orders` (`₹438,146,397.00` GMV) and `fct_ad_clicks` (`₹7,774,394.02` spend).
2. **Avoids TWFE negative-weighting bias:** Conventional TWFE (`₹1,632.70/wk`) uses already-treated Group 1 units as implicit controls for later Group 2 cohorts when treatment effects vary by cohort (`W9–W11: ₹1,266.58/wk` vs `W17–W19: ₹1,814.77/wk`). Callaway–Sant'Anna `ATT(g, t)` with universal base period `g − 1` and clean never-treated controls eliminates forbidden comparisons; TWFE is retained strictly as a diagnostic.
3. **Diagnostics pass cleanly:**
   - **Pre-trends joint Wald test (`e = −8 … −2`):** GMV `χ²(7) = 8.17, p = 0.3181`; Orders `χ²(7) = 7.68, p = 0.3618` (no pre-trend violation).
   - **Placebo test (`−6w` shifted cohorts on pre-actual weeks):** ATT = `₹325.77/wk`, `p = 0.1459` (statistically indistinguishable from zero).
   - **Mechanism check (AOV):** ATT AOV = `+₹0.48/order`, `p = 0.9135` — Boost increases order volume, not basket size (consistent with descriptive M2 Q9 diff of `-₹0.43`).
   - **Control-group & window robustness:** Not-yet-treated (`₹1,482.61/wk`), same-city never-treated (`₹1,521.12/wk`), and active-campaign-only weeks (`₹1,672.99/wk`, `4,573` unit-weeks) all tell the same business story: Boost is near break-even on GMV (`~1.0x`), nowhere near `3.11x`.

### Remaining Uncertainty & Limitations to State Proactively
1. **Self-selection within cities:** Restaurant fixed effects absorb time-invariant quality/size differences, but unobserved time-varying shocks coinciding with campaign start dates (e.g., a restaurant launching a new menu the same week it buys Boost) cannot be fully ruled out in observational DiD.
2. **Few city clusters (`UQ-02`):** Only 9 cities exist, so we report restaurant-clustered analytical influence-function SEs (primary, `1,080` units) alongside city-clustered SEs and Rademacher wild cluster bootstrap SEs (`B = 999`).
3. **SUTVA / intra-city cannibalization:** If Boost ads divert orders from nearby control restaurants in the same city, `ATT` would be biased *upward* — meaning true platform-level net iROAS could be even lower than `0.98x`.
4. **Recommended next step:** Run a randomized geo/restaurant holdout experiment before scaling spend, and test targeted CPC caps where cohort lift is strongest.

*Source artifacts:* `analysis/03_incrementality/run_incrementality.py`, `M3_Incrementality_Report.md`, `incrementality_summary.json`, `incrementality_robustness.csv`, `tests/test_m2_m3.py`.

---

## 2. Week-21 Root-Cause Investigation & Correlation vs. Causation (M4 — 15 pts)

### Core Finding
- All-India delivered GMV actually **rose `+₹100,744.00` (`+0.59%`)** from Week 20 to Week 21 (`₹17,169,724 → ₹17,270,468`), masking a sharp localized drop in **Kolkata**: **`−₹391,147.00` (`−20.74%` WoW, `₹1,886,167 → ₹1,495,020`)** during Week 21 (`2026-08-24` to `2026-08-30`).
- **Exact 4-Factor LMDI Decomposition** (`GMV = Sessions × (Attempts/Sessions) × (Delivered/Attempts) × AOV`, summing exactly to `−₹391,147.00`):
  - **Delivery Success Rate (`Delivered / Attempts`):** `94.92% → 77.59%` (`−18.26%`) → **`−₹339,282.13` (`86.7%` of total drop)**.
  - **AOV:** `₹564.05 → ₹552.89` (`−1.98%`) → `−₹33,612.71` (`8.6%`).
  - **Sessions (Traffic):** `19,664 → 19,382` (`−1.43%`) → `−₹24,310.88` (`6.2%`).
  - **Attempt Rate (`Attempts / Sessions`):** `17.92% → 17.98%` (`+0.36%`) → `+₹6,058.72` (`−1.5%`).
- **Segment Isolation:** Drilling into `city × platform × app_version × payment_method` isolates **`Android v7.4.0 × UPI` in Kolkata (`2026-08-24`–`2026-08-29`)**:
  - **`606` payment failures out of `940` attempts (`64.47%`)** vs Kolkata Week-20 UPI baseline (`1.29%`).
  - **`593.9` excess failures** × average failed-attempt GMV → **`₹348,880.20` estimated direct lost GMV** (`~89.2%` of the total `−₹391,147` WoW decline).
  - Every other segment stayed near baseline: `Android 7.3.5` (`1.06%`), `Android 7.4.1` (`1.61%` overall; `1.92%` on UPI on `2026-08-30`), `iOS 7.3.4` (`1.68%`), `web` (`0.78%`), and non-UPI payment methods on `Android 7.4.0` (`COD 2.29%`, `card 1.64%`, `wallet 1.14%`).

### Correlation vs. Causation Defense
1. **Why rainfall was a classic confounder:** Weekly rainfall in Kolkata jumped from `90.8 mm` (W20) to `240.7 mm` (W21) — a naive time-series correlation would blame monsoon weather.
2. **Natural falsification inside the data:**
   - **Temporal decoupling on `2026-08-30`:** Rainfall remained high (`29.1 mm`), yet overall payment failures collapsed from `25.47%` (`2026-08-29`) to `1.54%` the exact day `Android v7.4.1` rolled out.
   - **Interaction specificity:** Weather affects all platforms and payment methods equally, whereas the `64.47%` failure spike hit **only** the `Android 7.4.0 × UPI` interaction in Kolkata (the only city receiving `v7.4.0`).
   - **Data-quality & festival checks ruled out:** `0` festival days in Kolkata during Week 21; duplicate orders and city aliases (`Calcutta → Kolkata`) were already cleaned in M1 staging.
3. **Why we still avoid overclaiming experimental causation:** Because the dataset lacks app-release deployment timestamps, payment-gateway HTTP error codes, and rollback/A-B canary logs, this remains an **observational incident isolation**. Formal causal proof requires correlating gateway error logs and deployment timestamps (or a controlled canary rollback).

*Source artifacts:* `analysis/04_root_cause/run_root_cause.py`, `M4_Week21_Root_Cause_Report.md`, `root_cause_summary.json`, `tests/test_m4_m7.py`.

---

## 3. AI Analyst Failure Case, Limitations & Safeguards (M6 — 18 pts)

### Documented Failure Cases (Honest Walkthrough Examples)
1. **Failure Case A — Causal vs. Attributed ROAS Conflation & SQL Mismatch (Detected pre-`D-010`/`D-018`):**
   - *Question:* `"What is the ROAS?"` and `"What is the causal incremental ROAS of Boost?"`
   - *What went wrong:* A naive text-to-SQL system returns `3.11x` (24h last-click attributed ROAS) without disclosing that it credits organic orders. Even after wiring the persisted M3 JSON value (`0.9814x`) into `answer`, an earlier version returned attributed-ROAS reference SQL (`SUM(campaign_attributed_gmv) / SUM(attributable_spend)`) in the `sql` field — meaning `value` (`0.9814`) disagreed with the executed `sql` (`~3.11`).
   - *How detected:* Manual API inspection + automated regression check (`E15`, `E17`, `E24`) asserting SQL/value agreement and forbidding `attributed_gmv` in causal SQL.
   - *Preventive control:* (a) Ambiguous `"What is the ROAS?"` returns a clarifying question (`value: null, sql: ""`); (b) causal queries return transparent read-only CTE SQL combining the exact persisted M3 CS-DiD ATT (`provenance` column) with live `mart_incrementality` cohort counts (`411`/`669`) and live `fct_ad_clicks` spend (`₹7,774,394.02`) so `sql`, `value`, and `answer` agree exactly (`0.9814x`, 95% CI `[0.7015x, 1.2613x]`).
2. **Failure Case B — City-Level CTR Breakdown Misrouted to Portfolio Scalar (`E21`, `E22`, `E26`):**
   - *Question:* `"Show CTR by city"` / `"Show city-level CTR"`
   - *What went wrong:* Prior to `D-018`, only `"highest CTR"` city intent existed, so generic city breakdown requests fell through to scalar overall CTR (`2.2937%`).
   - *Preventive control:* Dedicated breakdown intent aggregating `fct_ad_clicks` and `fct_ad_impressions` in independent CTEs before joining (zero fan-out, D-002 total served impressions), guarded by 6 parametrized regression tests in `tests/test_ai_analyst_regressions.py`.
3. **Failure Case C — `EXTRACT(MONTH FROM col)` Blocked by SQL Guard During Phase 3 Testing:**
   - *How detected:* Caught immediately by `tests/test_phase3_ai_analyst_coverage.py` when `sql_guard.py`'s `FROM\s+(\w+)` allowlist regex flagged `click_date` inside `EXTRACT(MONTH FROM click_date)`.
   - *Preventive control:* Switched month extraction to DuckDB's `MONTH(col)` function rather than weakening `sql_guard.py`'s table allowlist.

### Defense-in-Depth Safeguards
- **Semantic Grounding (`semantic/metrics.yml`):** Canonical definitions, grains, caveats, and `descriptive` / `attributed` / `causal` metric types keep SQL, dashboards, and AI Analyst aligned.
- **SQL Safety Guard (`app/api/sql_guard.py`):** Enforces single `SELECT`/`WITH` statements over 14 allowlisted tables; blocks comments (`--`, `/*`), multi-statements, DDL/DML (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `CREATE`), `PRAGMA`, and file-read functions (`READ_CSV`, `READ_PARQUET`).
- **Database-Level Read-Only Mode:** Every runtime connection uses `duckdb.connect(..., read_only=True)`, and Docker containers run with verified read-only queries.
- **Ambiguity, Out-of-Range & Unsupported-Grain Refusals:** Ambiguous prompts ask for clarification; destructive prompts, competitor queries (`Swiggy`), out-of-range dates (`Week 40`, `January`, `2024`), and invalid metric grains (`CTR by payment method`, since `fct_ad_impressions` has no `payment_method`) are explicitly refused (`value: null, sql: ""`).
- **Continuous Verification:** `32/32 (100%)` multi-criteria evaluation (`20/20` core benchmark + 12 regression/coverage cases across all 7 dimensions) and full `pytest` suite wired into `.github/workflows/ci.yml`.

### Honest Architectural Limitations
1. **Deterministic Semantic Router vs. Open-Ended LLM:** By design, `app/api/ai_analyst.py` uses deterministic semantic routing rather than an unconstrained LLM API. This guarantees zero schema/metric hallucinations, zero external API keys/cost, and deterministic latency, at the trade-off of refusing novel ad-hoc multi-hop questions outside supported patterns.
2. **Causal Inference in SQL:** Callaway–Sant'Anna influence-function SEs and wild cluster bootstrap are computed in Python (`analysis/03_incrementality/run_incrementality.py`); the AI Analyst transparently exposes the persisted ATT inside a provenance CTE joined to live mart spend and cohort counts rather than pretending a naive SQL aggregation estimates causal lift.
3. **Restaurant Dashboard Scoping:** Single-restaurant filtering (`WHERE restaurant_id = ?`) prevents cross-restaurant peer leakage in the UI/API, but is documented as demonstration-level filtering for login-free submission review rather than authenticated production access control.
