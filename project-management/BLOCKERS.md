# Blockers & Dependencies — Tomato Ads Intelligence

## Active Blockers

| ID | Blocker | Impact | Resolution Needed | Owner |
|---|---|---|---|---|
| B-01 | No git repository initialized | Cannot create commits across assessment days (required by brief) | Run `git init`, add files, make first commit | — |
| B-02 | No Python available on local machine | Cannot run pandas/statsmodels-based analysis locally | Install Python or use DuckDB SQL + PowerShell for analysis | — |
| B-03 | No deployment platform selected | Cannot create live dashboard/AI Analyst links without login | Evaluate Streamlit Cloud, Render, Railway, or similar free tier | — |

## Dependencies

| ID | Dependency | Blocks | Status |
|---|---|---|---|
| D-01 | git init + first commit | All subsequent commits | Pending |
| D-02 | Staging data models | Intermediate/mart models, all analysis | Pending |
| D-03 | Data tests pass | Model reliability | Pending |
| D-04 | Mart models | 15 business questions, incrementality, root cause, dashboards | Pending |
| D-05 | AI Analyst API | AI Analyst evaluation, deployment | Pending |
| D-06 | Deployment platform | Live links, submission | Pending |

## Resolved Blockers (none yet)

## Risks

| ID | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R-01 | Only 9 cities → few clusters for DiD standard errors | High | Medium | Acknowledge limitation, use cluster-robust SEs, consider randomization inference |
| R-02 | Restaurant-level self-selection (not random assignment) | High | High | Clearly label estimate as observational, discuss confounding, use city-level rollout as quasi-experimental variation |
| R-03 | Duplicate order_ids inflate GMV if not deduplicated | High | High | Deduplicate in staging; verify row counts before/after |
| R-04 | Attribution window not defined in spec | Medium | Medium | Document 24h assumption, run sensitivity analysis |
| R-05 | Late submission not accepted | Low | Critical | Track deadline (27 Dec 11:59 PM IST), prioritize mandatory over bonus |
