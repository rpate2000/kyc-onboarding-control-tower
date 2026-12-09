# KYC Onboarding Control Tower

An event-driven banking operations case study that turns a synthetic KYC onboarding process into an SLA scorecard and a case workbench. Built with Python, SQLite, and browser-native JavaScript. No client records, employer data, or real screening results are used.

**[Open the live dashboard](https://kyc-onboarding-control-tower-rp.guidingporcupine32.chatgpt.site)** · [Offline HTML](index.html) · [Inspect the SQL](sql/operations.sql) · [Case snapshot CSV](data/case_snapshot.csv)

## The operating decision

**What should the onboarding lead review first, and which bottleneck is worth improving?** The demo deliberately separates today's open queue from the outcomes of prior intake cohorts. A historical delay is not necessarily today's bottleneck.

| Snapshot measure | Result |
|---|---:|
| Intake cases / recorded stage events | 1,660 / 9,401 |
| Open backlog | 105 |
| Open overdue / due within 24 hours | 24 / 7 |
| Resolved cases on time | 1,117 of 1,555 (71.8%) |
| Median time to resolution | 82 calendar hours |
| Largest overdue queue by current stage | Screening: 8 of 24 |

*Snapshot: 1 December 2026, 00:00 UTC. These are synthetic results, not business benchmarks.*

### Try a 90-second walkthrough

1. **Triage the queue.** Click **Screening** under *Where open cases sit*. The workbench switches to open Screening cases. Select **Overdue** to narrow it to the eight cases needing the first review.
2. **Make a traceable handoff.** Clear the queue filters and search **KYC-01336**. It's an SME desk case that is **77 hours beyond SLA**, waiting on proof of address. Open the record to see its queue owner, timing, and suggested next action. Export the filtered case rather than copying the entire queue.
3. **Test a process idea.** Return to the full scope and set **What-if replay** to **24 hours**. Shortening document wait by up to that amount changes **88 of the 438** late resolved cases to on time in the simulation. This tests a historical intervention separately from today's Screening queue. It is not a prediction or proof of a causal effect.

## Rebuild and test

Open the included `index.html` in a modern browser for the standalone demo. It runs offline, with all controls and CSV export available without packages or API keys. The public demo link above runs the same standalone dashboard.

```sh
python3 build.py
python3 -m unittest -v
node test_dashboard.cjs
```

Requires Python 3.10+ with SQLite window-function support. Node.js is needed only for the logic smoke tests. Both layers use standard libraries. The seed, intake period and snapshot date are fixed for reproducibility; rebuilding regenerates the CSVs and HTML.

## Model and controls

```text
cases.csv (one row per case)      events.csv (case, sequence)
              +------------------------------+
                             |
           SQLite window functions: LEAD + ROW_NUMBER
                             |
     case_snapshot.csv (one row per case, as of UTC cutoff)
                             |
          KPIs • aged intake cohorts • case workbench
                     • scenario replay
```

- **Grain:** `case_id` is unique in the case master. `(case_id, seq)` is unique in the event log. Latest stage is chosen by sequence after excluding events after the cutoff. Repeated document requests are intentional, not duplicate cases.
- **Aging:** calendar hours from intake to closure or snapshot. Standard SLA = 96h; enhanced SLA = 168h. At the exact deadline, a resolution is on time; a still-open case has zero buffer and becomes overdue only after the deadline. Document holds do not pause the illustrative clock.
- **Cohorts:** the weekly table compares complete 7-day intake cohorts that had at least the maximum 168h to mature. It counts unresolved overdue cases as misses. It does not share the resolved-only KPI denominator, so an aging open backlog cannot hide behind a healthy closure count.
- **Replay:** for each late resolved case, subtract the lesser of the selected time savings and all recorded document-wait hours. Flag cases whose adjusted elapsed time is at or below their original SLA. No other processing time changes. Assumes time saved propagates one-to-one and makes no capacity, staffing, or causal claims.
- **Handoff:** a control operator can inspect or export a case. The tool does not change cases, make onboarding decisions, or verify identity.

## Data dictionary

| File | Fields and grain |
|---|---|
| `data/cases.csv` | `case_id`, segment, intake channel, owning team, route, receipt hour and SLA hours. One row per case. |
| `data/events.csv` | `case_id`, `seq`, event hour, stage and reason. One row per stage entry. Hours in both inputs are UTC elapsed hours since 2 Sep 2026, 00:00. |
| `data/case_snapshot.csv` | Case attributes, current stage, UTC timestamps, elapsed hours, open stage age, signed SLA buffer, reason and document-wait totals. Blank closure means open; blank stage age means already resolved. |
| `sql/operations.sql` | Point-in-time fact and SLA-state logic, with document waits derived from adjacent event intervals. |
| `dashboard.template.html` / `index.html` | Editable source and generated, self-contained demo. |

## What I'd validate before using this in production

Agree the clock definitions with Operations and Compliance, instrument routing and ownership changes, define holiday and stop-clock policy, reconcile source-system event coverage, and validate any document follow-up intervention in a controlled rollout. Production access, audit and retention controls are intentionally outside this portfolio example.
