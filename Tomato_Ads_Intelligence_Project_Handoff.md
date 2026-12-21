# Tomato Ads Intelligence

## Project handoff, statistical methodology and coding-agent instructions

**Assessment:** Data Analyst (Gen AI) -- Scale, Round 2\
**Prepared:** 21 December 2026\
**Submission deadline:** Sunday, 27 December 2026, 11:59 PM IST\
**Working mode:** Individual / solo project\
**Purpose:** This document is the working source of truth for
implementation with an external coding model. It consolidates the
assessment brief and the agreed statistics-first approach. The
assessment brief and dataset remain authoritative wherever this document
says to inspect or verify something.

------------------------------------------------------------------------

# 1. Project objective

Build an end-to-end analytics product for Tomato that investigates
whether its paid restaurant advertising product, **Boost**, creates
incremental business value.

The product must combine:

1.  Reproducible data engineering and tested analytical models.
2.  Correct answers to the 15 supplied business questions.
3.  A defensible causal estimate of advertising incrementality from a
    staggered rollout.
4.  A root-cause investigation of an unexplained GMV decline in week 21.
5.  Two useful dashboards: one for the ads team and one for restaurants.
6.  A deployed, read-only, text-to-SQL AI Analyst grounded in a semantic
    layer.
7.  A two-page executive readout with evidence-backed recommendations.

This is not just a dashboard exercise. The work should demonstrate
statistical reasoning, sound business analysis, reliable software
engineering, and the ability to explain uncertainty and limitations.

## Core principle

**Build this like a statistician who can engineer a reliable data
product.**

Do not add statistical complexity for appearance. Select methods based
on the data-generating process, estimand, assumptions, and available
sample size. A simpler defensible analysis is better than a
sophisticated but invalid one.

------------------------------------------------------------------------

# 2. Assessment brief: requirements that must not be missed

The dataset is described as approximately **1.5 million rows**, covering
**six months and nine cities**, with a staggered rollout. It includes
data relating to impressions, clicks, orders, restaurants, campaigns,
budgets, cities, and a calendar containing festivals and rain.

Download: - Dataset ZIP:
https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832535136-tomato_ads_v1.zip -
The ZIP is expected to contain CSV files, a metric specification, and 15
business questions. Inspect the actual contents; do not assume filenames
or schemas.

## Mandatory requirements

### M1 --- Data models

-   Build a star schema or dbt-style analytical models.
-   Include data tests for uniqueness, not-null constraints, and
    relationships.
-   Provide a data dictionary.
-   Define ROAS, incremental ROAS, CTR, and conversion rate.
-   Identify ambiguities in the metric specification, make explicit
    decisions, and document those decisions.

### M2 --- Fifteen business questions

-   Answer all 15 supplied questions.
-   Include the answer and query in an answer table.
-   Validate answers against the supplied definitions and data.
-   Do not substitute invented questions for the supplied questions.

### M3 --- Incrementality

-   Estimate incremental orders and incremental ROAS using the staggered
    rollout.
-   Use an appropriate quasi-experimental design, such as
    Difference-in-Differences (DiD) or synthetic control, depending on
    the actual data structure.
-   Check assumptions, especially parallel trends.
-   Report confidence intervals.
-   Compare the incremental estimate with naive/attributed ROAS.
-   Explain why the estimate is believable and where uncertainty
    remains.

### M4 --- Week-21 root cause

-   Investigate the unexplained GMV dip in one city in week 21.
-   Decompose GMV into traffic × conversion × order value.
-   Drill into relevant segments.
-   Identify the planted cause and quantify its impact.
-   Distinguish observed association from causal evidence.

### M5 --- Dashboards

-   Ads-team dashboard.
-   Restaurant-facing dashboard.
-   Dashboards must be useful, understandable, and consistent with the
    documented metric definitions.

### M6 --- AI Analyst

-   Deploy a text-to-SQL analyst grounded in a semantic layer.
-   Metric definitions must be represented in YAML.
-   It must return a number/answer, a chart, and the SQL used.
-   It must be read-only and refuse requests that modify data.
-   It must ask a clarifying question when a request is ambiguous.
-   Report accuracy on 20 test questions.
-   Expect hidden questions, so implement general semantic and SQL
    safeguards rather than hardcoding only the visible questions.

**Exact automated test hook --- preserve exactly:**

`POST /api/ask`

Request:

``` json
{"question": "..."}
```

Response:

``` json
{"answer": "<text>", "value": <the headline number or label, or null>, "sql": "<the SQL you ran>"}
```

Ratios may be returned as fractions or percentages. Refuse anything that
changes data. Ask back when a question is ambiguous.

Do not change the route, method, request field, or response field
names/types. Additional response fields should only be added if they do
not break the required contract.

### M7 --- Executive readout

-   Produce a two-page executive readout as a PDF.
-   Explain what is true about Boost.
-   Recommend what Tomato should change in pricing or targeting.
-   Tie every important recommendation to analysis and uncertainty.

## Submission deliverables

1.  Public GitHub repository, created after the brief unlocked.
2.  Live dashboard and AI Analyst link, accessible without login.
3.  Two-page executive readout PDF link.

The repository must be public, contain the work and commits across the
assessment period, and include reproducible instructions.

## Assessment scoring

  Area                      Points
  ----------------------- --------
  Modelling and tests           12
  15 business questions         15
  Incrementality                20
  Root cause                    15
  Dashboards                    10
  AI Analyst                    18
  Executive readout             10
  Bonus                        +30

Prioritise correctness of incrementality, AI Analyst, root cause, and
the 15 business questions before bonus features or dashboard polish.

## Walkthrough topics

Be ready to explain: - Why the incrementality estimate is believable. -
Correlation versus causation in the week-21 GMV dip. - One wrong answer
produced by the AI Analyst, why it was wrong, how it was detected, and
what safeguards address that failure.

The brief also states: - Solo work; no teams. - AI tools are allowed. -
Start a fresh repository after the brief unlocks; do not submit
previously written code as if it were created during the assessment. -
Commits should be spread across the five assessment days. - Links lock
after submission. Check them carefully. - The live link must remain
available until 31 January. - Late submissions are not accepted.

------------------------------------------------------------------------

# 3. Statistics-first analytical approach

For every major analysis, follow this sequence:

1.  **Business question:** What decision or claim are we investigating?
2.  **Estimand / target quantity:** What exactly are we trying to
    estimate?
3.  **Data and unit of analysis:** What is one observation? At what
    level is treatment assigned?
4.  **Method:** Why is this method suitable for the design and data?
5.  **Assumptions:** What must hold for interpretation to be valid?
6.  **Diagnostics:** What evidence can we inspect?
7.  **Uncertainty:** What is the estimate, interval, and sensitivity?
8.  **Interpretation:** What can and cannot be concluded?
9.  **Business implication:** What should Tomato do next?

Maintain a methodology log in the repository. Do not report only
p-values. Report effect sizes, confidence intervals, sample sizes, and
practical significance.

## 3.1 Exploratory data analysis

Before modelling: - Inventory every file, row count, column, data type,
grain, and key. - Inspect duplicates, nulls, invalid values, impossible
dates, and join cardinality. - Profile distributions of impressions,
clicks, orders, spend, and GMV. - Report mean, median, standard
deviation, quantiles, skewness, and relevant outliers. - Examine time
trends, day-of-week patterns, seasonality, and city/restaurant/campaign
heterogeneity. - Inspect whether a small number of restaurants or
campaigns dominate totals. - Check whether aggregations and joins
accidentally multiply records. - Investigate missingness patterns; do
not silently impute or drop records.

Use plots that answer specific questions. Record denominators alongside
rates. A rate without its denominator is incomplete.

## 3.2 Metric definitions and ambiguity register

The metric specification is intentionally ambiguous in places. Do not
silently resolve ambiguities.

Create a metric decision register with: - Original wording from the
specification. - Ambiguity or competing interpretations. - Chosen
operational definition. - Reason for the choice. - Sensitivity analysis
if the alternative definition materially changes results. - Models,
dashboards, and AI semantic definitions affected.

At minimum define: - **ROAS:** clarify whether numerator is attributed
GMV/revenue and denominator is spend; use the specification's chosen
basis and label it clearly. - **Incremental ROAS:** incremental GMV
attributable to treatment divided by the corresponding ad spend, unless
the supplied metric specification defines another
numerator/denominator. - **CTR:** clicks divided by impressions, with
deduplication and event-grain rules explicitly stated. - **Conversion
rate:** define the conversion event and denominator (for example,
orders/clicks or orders/sessions) based on the actual data and metric
specification. Never assume the denominator.

Keep attributed ROAS and incremental ROAS separate everywhere. Never
label attributed sales as incremental sales.

------------------------------------------------------------------------

# 4. Incrementality: primary causal analysis

This is the highest-weighted analytical requirement (20 points) and
should receive substantial attention.

## 4.1 First understand the experiment-like design

Before estimating effects, establish from the data: - Which cities
received Boost and which did not, if that is how rollout was assigned. -
The actual treatment adoption date for each treated unit/cohort. -
Whether rollout is assigned at city, restaurant, campaign, or another
level. - Whether units can switch treatment status. - Whether there are
untreated or not-yet-treated comparison units. - Whether outcome data
are available at a consistent time grain. - Whether there are concurrent
changes, spillovers, or contamination. - Which outcomes are measured
before and after treatment.

Do not assume the treatment unit is a city until the files confirm it.

## 4.2 Define the estimand

State the target explicitly. For example, the average treatment effect
on treated units (ATT) for orders or GMV over a specified post-treatment
horizon.

Define: - Treatment unit. - Treatment date/adoption cohort. - Outcome. -
Pre-treatment and post-treatment windows. - Aggregation level. - Target
population. - Whether the estimate is an average effect per unit, total
incremental orders, or total incremental GMV.

Do not move between unit-level effects and total effects without showing
the aggregation.

## 4.3 Difference-in-Differences

A basic two-way fixed-effects specification can be used as a
descriptive/diagnostic starting point:

\[ Y\_{it} = `\alpha`{=tex}*i + `\lambda`{=tex}*t +
`\beta `{=tex}D*{it} + `\epsilon`{=tex}*{it} \]

where: - (Y\_{it}) is the outcome for unit (i) at time (t). -
(`\alpha`{=tex}\_i) represents unit fixed effects. - (`\lambda`{=tex}*t)
represents time fixed effects. - (D*{it}) indicates treatment
exposure. - (`\beta`{=tex}) is the estimated treatment effect under the
model's assumptions.

However, rollout is staggered. Conventional two-way fixed-effects DiD
can be misleading when treatment effects vary by cohort or over time. Do
not automatically treat its coefficient as the final causal estimate.

Investigate a cohort-aware estimator, such as group-time ATT approaches
(for example, Callaway--Sant'Anna) or an interaction-weighted
event-study approach (for example, Sun--Abraham), if the data structure
and available implementation support it. Explain the estimator actually
used.

Synthetic control or synthetic DiD may be considered if there are few
treated aggregate units and a credible donor pool. Choose based on the
design; do not run methods mechanically.

## 4.4 Parallel trends and event study

-   Plot treated and comparison group outcome trends before treatment.
-   Estimate an event-study specification where feasible.
-   Inspect pre-treatment lead coefficients and their intervals.
-   Discuss whether pre-treatment trajectories are substantively
    comparable.
-   Do not claim that a non-significant pre-trend test proves parallel
    trends. Such tests can have low power.
-   If pre-trends are materially different, change the design,
    comparison group, or interpretation; do not hide the result.

## 4.5 Inference and robustness

-   Cluster standard errors at the treatment-assignment level when
    justified by the assignment process and number of clusters.
-   If the number of clusters is small, acknowledge limitations and
    consider suitable small-sample or randomisation-based methods where
    defensible.
-   Use bootstrap procedures only with a resampling unit consistent with
    the design; do not bootstrap individual rows when treatment is
    assigned at a higher cluster level.
-   Report 95% confidence intervals (unless the brief or analysis
    explicitly motivates another level).
-   Test sensitivity to comparison-group choice, outcome definition,
    time window, and influential units.
-   Consider placebo dates or placebo outcomes when meaningful.
-   Investigate spillovers and concurrent events.

## 4.6 Compare naive and incremental returns

Show side by side: - Attributed orders and GMV. - Naive/attributed
ROAS. - Estimated incremental orders and GMV. - Incremental ROAS. -
Confidence intervals / uncertainty for causal estimates. - The
difference between attributed and estimated incremental outcomes.

State the spend denominator and time window used. Do not present a point
estimate without its uncertainty and caveats.

------------------------------------------------------------------------

# 5. Week-21 GMV root-cause investigation

The required decomposition is:

\[ GMV = Traffic `\times `{=tex}Conversion
`\times `{=tex}Average Order Value \]

First verify how each component can be constructed from the available
data. The identity only holds when the component definitions and
denominators align.

Suggested workflow: 1. Reproduce the reported week-21 dip from raw data.
2. Confirm the affected city and exact comparison period. 3. Validate
that the decline is not a data-quality, ingestion, or join issue. 4.
Decompose the GMV change into traffic, conversion, and average order
value contributions. 5. Drill into relevant dimensions available in the
dataset: city, restaurant, campaign, day, customer/order attributes,
weather, festivals, and rollout status. 6. Compare week 21 with suitable
baseline periods; account for day-of-week and calendar effects where
possible. 7. Quantify the contribution of the suspected driver and show
the calculation. 8. Use regression or other statistical controls only
when appropriate and supported by the data. 9. Distinguish a descriptive
decomposition from a causal attribution. 10. State what further
experiment or data would be needed to establish causality.

Candidate tools include segmented decomposition, interaction analysis,
regression, change-point analysis, and anomaly detection. These are
options, not mandatory techniques. The actual planted cause must be
discovered from the data, not guessed from the mention of rain or
festivals.

------------------------------------------------------------------------

# 6. Other statistical analysis and optional bonuses

## Campaign and restaurant performance

-   Compare CTR, conversion, spend, orders, GMV, and ROAS with clear
    denominators.
-   Account for different sample sizes when ranking rates.
-   Use confidence intervals or suitable rate comparisons where useful.
-   Examine heterogeneity by city, restaurant, and campaign.
-   Investigate budget utilisation and possible diminishing returns, but
    do not infer a response curve from observational data without
    discussing confounding.

## Forecasting (bonus)

Only after mandatory work is complete: - Define the forecasting target
and horizon. - Use time-aware train/validation splits; never
random-split time series. - Compare against simple baselines. - Backtest
across multiple forecast origins if data permit. - Report prediction
intervals and forecast error metrics. - Explain whether weather,
festivals, or campaign variables are known at forecast time.

## Budget optimiser (bonus)

-   Make constraints and objective explicit.
-   Use estimated incremental response rather than naive attributed ROAS
    where defensible.
-   Include budget caps, minimums, eligibility, and operational
    constraints found in the data.
-   Show current allocation versus proposed allocation and expected
    uncertainty.
-   Do not imply causal optimality if the response estimates are
    observational and confounded.

## Anomaly alerts (bonus)

-   Define alert thresholds and expected false-positive trade-offs.
-   Account for seasonality and exposure volume.
-   Make alerts explainable and distinguish data-quality alerts from
    business anomalies.

Bonus work must not jeopardise mandatory requirements.

------------------------------------------------------------------------

# 7. Data architecture and engineering

The following is a proposed starting point, not a fixed requirement.
Inspect the dataset and deployment constraints before finalising
choices.

## Candidate stack

  -----------------------------------------------------------------------
  Layer                               Candidate
  ----------------------------------- -----------------------------------
  Data processing                     Python; Polars or Pandas depending
                                      on measured needs

  Analytical database                 DuckDB

  Modelling                           SQL / dbt-style models

  Statistical analysis                Python, statsmodels and appropriate
                                      causal-inference libraries

  API                                 FastAPI

  Semantic layer                      YAML metric definitions

  Dashboard                           Streamlit or another stack that can
                                      meet the live-link requirements

  Charts                              Plotly or equivalent

  Tests                               Pytest plus SQL/data tests

  Version control                     Public GitHub

  Deployment                          Select a free/low-cost host that
                                      supports the required API,
                                      dashboard, persistence, and public
                                      access
  -----------------------------------------------------------------------

Do not add cloud infrastructure or paid services unless needed. Keep the
application deployable on a free tier if feasible.

## Data modelling

-   Establish the grain of every source table before joining.
-   Identify fact and dimension candidates.
-   Avoid accidental many-to-many joins.
-   Build staging models that preserve source meaning.
-   Build analytical fact/dimension or dbt-style models.
-   Add unique, not-null, and relationship tests.
-   Add business-rule tests for valid ranges and reconciliation totals
    where appropriate.
-   Record source-to-model lineage.
-   Create a data dictionary with column name, definition, type, grain,
    source, units, null behaviour, and transformations.

## Reproducibility

-   Use deterministic transformations where possible.
-   Keep raw input data immutable.
-   Store analysis scripts/notebooks and generated outputs in the
    repository.
-   Document setup, commands, environment variables, and deployment.
-   Never commit secrets, API keys, private credentials, or local
    environment files.
-   Include dependency versions or a lock file.
-   Add a clean-start test from a fresh clone.

------------------------------------------------------------------------

# 8. AI Analyst: semantic, safe, testable

The AI Analyst is a product feature, not a free-form SQL chatbot.

## Required flow

1.  Receive a natural-language question.
2.  Determine the metric and dimensions from the semantic layer.
3.  Detect ambiguity and ask for clarification rather than guessing.
4.  Generate a SQL query restricted to approved tables, columns, and
    operations.
5.  Parse and validate the SQL before execution.
6.  Execute using a read-only database connection and a read-only
    database role where supported.
7.  Enforce query time/row/resource limits.
8.  Return the answer, headline value, executed SQL, and a chart
    representation for the UI.
9.  Log the question, semantic interpretation, SQL, execution status,
    and relevant validation outcome without leaking secrets or sensitive
    data.

## Safety requirements

-   Reject INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, TRUNCATE, and
    any other write or administrative operation.
-   Use a read-only database connection/role; a prompt instruction alone
    is not a security boundary.
-   Allow only SELECT statements (and safe read-only CTEs) after
    parsing.
-   Restrict access to approved schemas, tables, and columns.
-   Prevent multiple statements and SQL comment/prompt-injection tricks.
-   Parameterise values where possible.
-   Apply execution timeouts and result-size limits.
-   Never execute model-generated SQL before validation.
-   Never invent results or claim SQL ran if execution failed.
-   If the question is underspecified, ask a question instead of
    selecting an arbitrary interpretation.
-   Keep a clear distinction between descriptive metrics and
    causal/incrementality metrics.

## Semantic YAML

The semantic layer should define, at minimum: - Canonical metric name
and aliases. - Business definition. - SQL expression or approved
calculation. - Numerator and denominator. - Grain and aggregation
behaviour. - Allowed dimensions and filters. - Time field and date
semantics. - Caveats and interpretation. - Whether the metric is
descriptive, attributed, or causal.

Do not duplicate metric logic inconsistently across dashboards, API
prompts, and SQL. The semantic layer should be the canonical source.

## AI Analyst test suite

Create 20 test questions and expected outcomes. Include: -
Straightforward metric questions. - Grouped and filtered questions. -
Date-range and comparison questions. - Questions involving ambiguous
terms. - Questions requiring a clarification. - Questions about
incrementality. - Questions that should be refused because they request
writes or unsafe access. - Questions where the correct result is null /
unavailable rather than fabricated.

Evaluate at least: - Numerical correctness. - SQL correctness and
execution. - Metric-definition adherence. - Correct use of filters and
grain. - Clarification behaviour. - Refusal behaviour. - Chart
suitability. - Robustness to misleading or adversarial phrasing.

Report a transparent accuracy measure and explain the denominator and
scoring rules. Do not report a single accuracy percentage without
defining what counts as correct.

The walkthrough explicitly asks about one wrong answer. Preserve a
documented failure example with: - Original question. - Incorrect
answer/SQL. - Why it failed. - How the error was identified. - Correct
answer. - Preventive or mitigating control. Do not conceal failures.

------------------------------------------------------------------------

# 9. Dashboards

## Ads-team dashboard

Possible sections: - Overall spend, attributed GMV, attributed ROAS,
estimated incremental GMV and incremental ROAS. - Trends over time. -
Campaign and city performance. - Budget utilisation. - Incrementality
summary with uncertainty and design caveats. - Week-21 investigation. -
Filters with clear defaults and consistent metric definitions.

## Restaurant-facing dashboard

Possible sections: - Restaurant's own spend and campaign activity where
available. - Impressions, clicks, orders, GMV, CTR, conversion rate, and
clearly labelled ROAS. - Time trends and comparisons. - Clear
explanation of attribution versus incrementality. - Avoid exposing other
restaurants' private or identifiable performance data.

The dataset's actual fields and the assessment's intended audience
determine which sections are feasible. Do not invent metrics or imply
that a restaurant-specific causal estimate exists if the design cannot
support it.

------------------------------------------------------------------------

# 10. Executive readout (two-page PDF)

The executive document should answer:

1.  Is Boost generating incremental value, or mainly capturing demand
    that would have happened anyway?
2.  What is the best estimate of incremental orders, GMV, and
    incremental ROAS?
3.  How certain is the estimate, and what assumptions/limitations
    matter?
4.  What explains the week-21 GMV dip, and how large is the impact?
5.  Which pricing, targeting, or budget decisions should Tomato change?
6.  What should be tested next to improve confidence?

Use concise charts and numbers. Every recommendation must trace to an
analysis in the repository. Avoid causal language where the design only
supports association.

Suggested structure: - **Page 1:** Executive conclusion, incrementality
result, comparison with naive ROAS, confidence interval, key caveats. -
**Page 2:** Week-21 root cause, segment findings, pricing/targeting
recommendations, next experiments.

Do not write conclusions before the analysis is complete.

------------------------------------------------------------------------

# 11. Proposed execution sequence

The schedule below reflects the assessment window and is a
prioritisation guide, not permission to skip validation.

  -----------------------------------------------------------------------
  Date                                Main objective
  ----------------------------------- -----------------------------------
  21 Dec                              Download/unpack dataset; inspect
                                      files, schemas, grains, metric
                                      spec, and 15 questions; create data
                                      audit

  22 Dec                              Data models, tests, dictionary,
                                      metric decisions, and answers to 15
                                      business questions

  23 Dec                              Incrementality design, estimator,
                                      diagnostics, confidence intervals,
                                      robustness

  24 Dec                              Week-21 decomposition, segment
                                      investigation, planted-cause sizing

  25 Dec                              Dashboards, semantic YAML, AI
                                      Analyst API, safety, 20-question
                                      evaluation

  26 Dec                              Deployment, end-to-end tests,
                                      executive PDF, walkthrough
                                      preparation

  27 Dec                              Final public-link verification and
                                      submission before 11:59 PM IST
  -----------------------------------------------------------------------

Commit meaningful work regularly across the five assessment days, as the
brief requires. The brief says links lock after submission, so verify
each link in an incognito/private browser before submitting.

------------------------------------------------------------------------

# 12. Repository structure: suggested, not mandatory

Adapt this to the actual chosen stack. Keep it understandable and avoid
unnecessary abstraction.

``` text
tomato-ads-intelligence/
├── README.md
├── pyproject.toml                 # or requirements/lock files
├── .env.example
├── .gitignore
├── data/
│   ├── README.md                  # explain how to obtain data
│   └── processed/                 # generated, non-sensitive outputs if appropriate
├── docs/
│   ├── assessment-requirements.md
│   ├── data-dictionary.md
│   ├── metric-decisions.md
│   ├── statistical-methodology.md
│   ├── limitations.md
│   └── executive-readout.pdf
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

Do not commit the raw assessment dataset unless its terms permit it and
doing so is necessary. Prefer documented download/setup instructions and
derived reproducible outputs.

------------------------------------------------------------------------

# 13. Instructions to the coding model

Use the following as the operating contract when implementing this
project.

## Role

Act as a senior analytics engineer, statistician, and pragmatic
full-stack engineer. Help implement the Tomato Ads Intelligence
assessment. Optimise for correctness, reproducibility, defensibility,
and on-time delivery.

## Mandatory operating rules

1.  **Inspect before changing.** Start by listing repository files,
    reading existing documentation, inspecting the dataset and metric
    specification, and understanding the current state. Do not overwrite
    or recreate working code without checking it.
2.  **Treat the assessment brief as authoritative.** Preserve every
    mandatory requirement and the exact `/api/ask` contract.
3.  **Do not invent data.** Never invent schemas, columns, results,
    planted causes, answer-key values, or model performance. Derive them
    from source files and executed analysis.
4.  **Do not guess metric definitions.** Record ambiguities and proposed
    resolutions in a metric decision register. If the data or brief does
    not resolve an ambiguity, state it and ask for a decision where it
    materially affects results.
5.  **Statistics before storytelling.** Define estimands, units,
    assumptions, diagnostics, uncertainty, and limitations before making
    causal claims.
6.  **Do not overclaim causality.** Correlation, decomposition, and
    regression adjustment do not automatically establish causation.
7.  **Validate all important numbers.** Reconcile SQL outputs with
    independent calculations or tests where practical. Record the
    query/script and data scope.
8.  **Protect the AI Analyst.** Model-generated SQL must be parsed,
    allowlisted, read-only validated, and executed with database-level
    read-only permissions. Prompt instructions alone are insufficient.
9.  **Preserve the exact API hook.** `POST /api/ask` accepts
    `{"question": "..."}` and returns JSON with `answer`, `value`, and
    `sql` in the required types. Do not break it.
10. **Keep costs low.** Prefer local/open-source tools and free hosting
    where feasible. Do not introduce paid services without explaining
    why and getting approval.
11. **Work incrementally.** Make small, testable changes. Run relevant
    tests after each milestone. Do not leave the repository in a broken
    state.
12. **Report honestly.** At the end of each task, summarise files
    changed, commands/tests run, pass/fail status, known issues, and the
    next highest-priority task.
13. **Do not claim deployment or test success without evidence.** If a
    service, credential, or deployment is unavailable, report the
    blocker and provide reproducible steps.
14. **Do not silently change the stack.** Explain meaningful
    architecture changes and trade-offs before implementing them.
15. **Do not spend time on bonus features until mandatory requirements
    are demonstrably complete.**

## First task for the coding model

Do not immediately start building the dashboard or AI Analyst.

First perform a read-only discovery/audit: - Inspect the repository and
working tree. - Locate and inspect the downloaded dataset ZIP and
extract it safely. - List all files in the archive. - Read the metric
specification and all 15 business questions in full. - Inspect every
CSV: row count, columns, types, sample rows, nulls, duplicates,
candidate keys, grain, date range, and relationships. - Identify rollout
assignment and adoption timing from actual fields. - Identify how week
21 is represented. - Produce a concise data audit and a list of
unresolved metric/design questions. - Recommend a data model and causal
design only after this audit. - Do not fabricate missing information or
commit large generated files. - Then stop and present findings and
proposed implementation plan for review before making broad
architectural changes.

------------------------------------------------------------------------

# 14. Completion checklist

## Data and modelling

-   [ ] All source files inventoried and understood.
-   [ ] Data grain and joins documented.
-   [ ] Star schema/dbt-style models implemented.
-   [ ] Unique, not-null, relationship, and relevant business tests
    pass.
-   [ ] Data dictionary complete.
-   [ ] Metric definitions and ambiguity decisions documented.

## Business questions and statistics

-   [ ] All 15 business questions answered with SQL.
-   [ ] Answers independently checked/reconciled.
-   [ ] Incrementality estimand and treatment unit defined.
-   [ ] Staggered adoption handled appropriately.
-   [ ] Parallel-trends/event-study diagnostics reported.
-   [ ] Confidence intervals and inference limitations reported.
-   [ ] Sensitivity/robustness checks completed.
-   [ ] Naive ROAS compared with incremental ROAS.
-   [ ] Week-21 GMV dip reproduced and decomposed.
-   [ ] Planted cause identified from evidence and impact sized.
-   [ ] Correlation and causal claims clearly separated.

## Product and AI

-   [ ] Ads dashboard deployed.
-   [ ] Restaurant dashboard deployed.
-   [ ] YAML semantic layer implemented.
-   [ ] Exact `POST /api/ask` contract verified.
-   [ ] Read-only enforcement exists at SQL and database layers.
-   [ ] Ambiguous questions trigger clarification.
-   [ ] 20-question AI evaluation completed and reported.
-   [ ] One failure case documented for walkthrough.

## Submission

-   [ ] Public GitHub repository.
-   [ ] Meaningful commits across the required five days.
-   [ ] Live dashboard/AI Analyst opens without login.
-   [ ] Executive readout is exactly two pages and available as PDF.
-   [ ] All links tested in an incognito/private browser.
-   [ ] Final submission completed before 27 December 2026, 11:59 PM
    IST.
-   [ ] Live link expected to remain up until 31 January.

------------------------------------------------------------------------

# 15. Model and tool context

The coding model is being used as an implementation assistant. It is not
the source of truth for the assessment, metric definitions, or
statistical results.

Based on the previously discussed configuration, the model may be
**NVIDIA Nemotron 3.5 Super VL 120B A12B** (the exact configured model
identifier previously discussed was
`nvidia/nemotron-3.5-super-vl-120b-a12b`). Verify the active
model/provider in the local coding tool before relying on this
identification.

Keep two roles separate: - **Coding model:** helps inspect, write, test,
and debug the project. - **Application AI Analyst model:** the
model/provider used by the deployed product to answer end-user
analytical questions. This may be different and must be chosen based on
availability, latency, cost, and evaluation performance.

Do not hardwire the coding model as the deployed analyst model unless
there is a deliberate, tested reason.

------------------------------------------------------------------------

# 16. Final standard

The submission should be judged by whether another analyst can reproduce
the numbers, whether the statistical conclusions survive reasonable
scrutiny, whether the application behaves safely, and whether the
business recommendations follow from the evidence.

The key interview question to prepare for is:

**"Why should we believe your conclusion?"**

The repository, methodology, tests, dashboards, AI Analyst, and
executive readout should collectively provide the answer.
