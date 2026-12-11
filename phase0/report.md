# Phase 0 report (8 Dec 2026)

Details of every source test are in `sources.md`. This file is the summary and the Ollama result.

## Done

| Item | Result |
|---|---|
| Laptop check | 31 GB RAM, 4-core i7, no usable GPU, 107 GB disk free |
| Data sources | NSE public endpoints work and give live NSE+BSE combined subscription by category; BSE APIs blocked and dropped |
| Chittorgarh | Usable for **personal** cross-checks only. Its disclaimer says the contents may not be used "for public or commercial purposes" without permission, so the public version must not depend on it |
| Rules check | One plan error found and fixed: bNII lottery winners get the minimum NII allotment, not the size bid (Integris RHP p. 88 and p. 645). Quotas vary by issue (Integris is 75/15/10 under Reg 6(2)) |
| Shared scripts | One `backend/skills/scripts/` set merged from the five zips; `backend/tests/test_calc.py` passes (3 tests) |
| Golden RHP #1 | Integris Medtech RHP saved in `data/ipos/integris/` (685 pages); page finder works on it |
| Ollama | Installed (0.40.21, installer signature valid); two models tested |

## Ollama benchmark on this laptop (CPU only)

Four narrow questions on single RHP pages, answer and quote requested as JSON, quote checked against the page text, one retry asking for a word-for-word copy (`bench_ollama.py`, Integris RHP).

| Model | Size | Answers right | Quotes verified | Total time | Speed |
|---|---|---|---|---|---|
| llama3.2:3b | 2.0 GB | 4 / 4 | 2 / 4 (retry did not fix the other 2) | 79 s | about 5–12 words a second |
| llama3.1:8b | 4.9 GB | 4 / 4 | 3 / 4 (retry did not fix the other 1) | 337 s | about 3–5 words a second |

What this means:

- **Both models get these answers right; neither quotes reliably.** The quote check (is the quote really on the page?) is what keeps wrong or reworded text out. Items that fail it show "Read this page", not an answer.
- **The 8B is about four times slower for one extra verified quote.** Default plan: the 3B for the first pass, the 8B only on items whose quote failed. A full skill run is still a background job of well under a few hours.
- **This is a small test:** one RHP, four text questions on pages with plain sentences. Table-heavy pages and the 3 golden RHPs are tested in Phase 3a/3b. Treat these numbers as a first look, not a measured accuracy.

## Carried forward

1. Registrar status pages and SEBI circular pages (Phases 2–4, when needed).
2. NSE's own terms of use for redistribution, before any public version.
3. NSE anchor-allocation file, to parse in Phase 2.
4. Repeat the Ollama test on 3 golden RHPs and table-heavy pages (Phase 3a/3b).
