# IPO-AI documentation

How IPO-AI is built, how every figure is calculated, and how each feature works. Written 11 Dec 2026 from the source code (not from plan.md). `plan.md` holds decisions and status; these files hold what the code does today.

## Which file answers which question

| Question | File |
|---|---|
| What are the parts, tables, API routes, collectors, scheduler jobs, alerts, env vars? | [01-architecture-and-data.md](01-architecture-and-data.md) |
| How is a prospectus read? What does each reader extract, and when does it say "not readable"? What is the checklist, text check, anchor reader? | [02-analysis-pipeline.md](02-analysis-pipeline.md) |
| How are growth, margins, ratios, valuation, peers, industry demand, lender checks, history and price indicators calculated? | [03-financials-valuation-peers.md](03-financials-valuation-peers.md) |
| How are allotment odds, the rule signal, flags, report cards, the verdict, the planner, applications and Telegram alerts calculated? | [04-signal-odds-planner-report.md](04-signal-odds-planner-report.md) |
| How is the frontend built (routes, tabs, formatting)? How to build, deploy, test, and what is "done"? | [05-frontend-and-operations.md](05-frontend-and-operations.md) |
| Earlier review and proposal (history only) | [dashboard-review.md](dashboard-review.md) |

## Every feature entry states

Purpose, inputs and their source, the calculation (formula, constants, rounding, units), output fields, display, when it is hidden or "not readable", tests, and how to extend.

## Keeping these files true

- Change a formula, threshold or reader in code and update its doc in the same edit.
- A new feature goes in the matching file; a new area gets `docs/NN-<area>.md`, a line in this index and a row in the table in `CLAUDE.md`.
- Each file ends with a "How to extend" list; 05 ends with the "Definition of done" checklist.
- Each file has an "Oddities" section listing places where the code looks wrong or differs from plan.md. They are recorded, not fixed. When one is fixed, delete its entry.

## Open oddities worth a decision (from the five files, none fixed)

Rule-breaking: four fixed on 11 Dec 2026 (Peers "no listed peers" message, "loss-making" P/E text, unchecked live peer price, green peer-bar chip with no average); details in 03 section 12. One stays open by design:
- Verdict text uses "Apply" and "Avoid"; this is the Verdict feature (Phase 11) and is allowed only behind the personal-mode gate (04 §15). Decide whether the wording should change.

Wrong or stale behaviour:
- `offer.py` redefines `_NEG` as the pledge regex, so `check_use_of_proceeds` filters with the wrong wording (02 §9).
- `history.CATS` has no `nii`, so the non-institutional comparison never shows (03 §12).
- History loaders are never scheduled, so technicals and back-test use stale data (01 §9).
- Planner extra-lots path for undersubscribed Retail is unreachable from `/api/plan` (04 §15).
- Closing day counts as final from midnight using partial figures (04 §15).
- `save_settings` overwrites `settings.json` and can erase a `thresholds` override (04 §15).
- `netlify.toml` still has a placeholder URL (05 §7). (`render.yaml` now sets `IPO_PUBLIC_MODE=1`, fixed 11 Dec 2026.)
- `PoliteClient` sleeps 8 s inside the global lock after the last failed attempt (01 §9).

Gaps: no tests for WACA, pledge, contingent liabilities, ESOP, the five-closest-peer cut, the 730-day cash-cycle filter, performance flags, or the routes `/api/plan`, `/signal`, `/report`, settings PUT; no frontend tests.
