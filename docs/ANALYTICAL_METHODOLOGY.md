# Analytical Methodology — Tomato Ads Intelligence

## General Approach (per handoff Section 3)

For every major analysis, follow this 9-step sequence:

1. Business question — what decision or claim are we investigating?
2. Estimand / target quantity — what exactly are we estimating?
3. Data and unit of analysis — one observation? treatment assignment level?
4. Method — why suitable for the design and data?
5. Assumptions — what must hold for valid interpretation?
6. Diagnostics — what evidence can we inspect?
7. Uncertainty — estimate, interval, sensitivity.
8. Interpretation — what can and cannot be concluded?
9. Business implication — what should Tomato do next?

Report effect sizes, confidence intervals, sample sizes, and practical
significance — not just p-values. Maintain a methodology log.

## M3 — Incrementality (Difference-in-Differences)

### Estimand
Average Treatment Effect on the Treated (ATT) for orders and GMV over the
post-treatment horizon, aggregated to total incremental orders and total
incremental GMV.

### Treatment Unit & Assignment
- **Primary unit:** restaurant (restaurants chose whether to buy Boost).
- **City-level staggered rollout:** Group 1 cities (Bengaluru, Hyderabad, Pune,
  Chennai) launched 1 June 2026; Group 2 cities (Ahmedabad, Delhi, Jaipur,
  Kolkata, Mumbai) launched 27 July 2026.
- **Actual adoption:** individual campaign start dates per restaurant (from
  campaigns.csv), which occur after city launch dates.

### Design
Staggered Difference-in-Differences with cohort-aware estimation.

### Model Specification (starting point)
Y_it = α_i + λ_t + β·D_it + ε_it

where α_i = restaurant fixed effects, λ_t = time fixed effects, D_it =
treatment exposure indicator.

### Staggered Rollout Concern
Conventional two-way fixed-effects DiD can be biased when treatment effects
vary by cohort or time. Will investigate:
- Callaway–Sant'Anna group-time ATT approach, or
- Sun–Abraham interaction-weighted event-study approach, or
- Synthetic control / synthetic DiD (if few treated aggregate units)

### Assumptions
1. Parallel trends: treated and control units would have followed similar
   trajectories absent treatment.
2. No spillovers: treatment in one city doesn't affect control cities.
3. Stable unit treatment value (SUTVA).
4. No anticipatory behavior.

### Diagnostics
- Pre-treatment event-study lead coefficients (should be ~0).
- Visual parallel trends plot.
- Placebo tests (placebo dates, placebo outcomes).
- Sensitivity to comparison-group choice, time window, influential units.

### Inference
- Cluster standard errors at treatment-assignment level (city).
- Report 95% confidence intervals.
- Bootstrap only with cluster-consistent resampling (not individual rows).
- Small-cluster caveat: only 9 cities → limited clusters.

### Comparison
Side-by-side: attributed orders/GMV/ROAS vs. incremental orders/GMV/iROAS
with confidence intervals.

## M4 — Week-21 GMV Root Cause

### Decomposition Identity
GMV = Traffic × Conversion Rate × Average Order Value

### Workflow
1. Reproduce week-21 dip from raw data (validate it exists).
2. Confirm affected city and exact comparison period (week 20 vs week 21).
3. Rule out data-quality/ingestion/join issues (duplicates, missing values).
4. Decompose GMV change into traffic, conversion, AOV contributions.
5. Drill into city, restaurant, campaign, day, weather, festivals, rollout status.
6. Compare week 21 with baseline periods (week 20, same week prior months).
7. Quantify contribution of suspected driver.
8. Use regression/statistical controls only when supported.
9. Distinguish descriptive decomposition from causal attribution.
10. State what further experiment/data needed for causality.

### Candidate Tools
Segmented decomposition, interaction analysis, regression, change-point
analysis, anomaly detection. Options, not mandatory.

## Statistical Integrity Rules

- Do not claim causality from correlation alone.
- Do not overclaim: regression adjustment ≠ causation.
- Validate all important numbers against independent calculations.
- Document all assumptions and limitations.
- Keep attributed and incremental metrics strictly separate.
- Never silently impute or drop records.
