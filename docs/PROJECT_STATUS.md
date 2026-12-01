# Project status (11 Oct 2026, Seminar 2)

Percentages are the team's estimate from what is built and tested, not a measured quantity.

| Component | Status | % |
|---|---|---|
| Sentence splitting, slot finding, lexicon, quality checks | Built, tested (model-based gates never run) | 95 |
| Keyed Tardos-style codes, per-recipient copies | Built, tested | 100 |
| Matcher (z, p-value, posterior, tamper detection) | Built, tested, evaluated | 100 |
| Honeytokens + canary endpoint with live alert | Built, tested | 95 |
| Self-mutation | Built, tested | 90 |
| Audit chain + evidence report | Built, tested | 95 |
| Web dashboard, login, live feed (SSE), REST API | Built; run in a browser, 6 web tests | 90 |
| docx / pdf / screenshot (OCR) input | Built; OCR checked with Tesseract | 85 |
| Experiments (docs/RESULTS.md) | Re-run on 11 Oct 2026, identical to shipped results | 90 |
| Gemini / Claude rewriting with a real key | Code, privacy masking and parsing tested with a stub only; never run live | 65 |
| Semantic / fluency model gates | Code present, never run | 50 |
| Human naturalness study | Built into the app (/study page + results + p-value); needs 20+ participants | 55 |
| Patent draft | Claims, abstract, Figs 1-6 and a first-pass prior-art search (close IBM 2008 application found) done; professional search, attorney review and filing not done | 60 |
| Final report, slides, demo video | Synopsis doc, slide deck and a captioned demo video (docs/demo/demo_video.mp4, no audio) done | 90 |

**Engineering ~92 %. Validation evidence ~65 %. Patent ~60 %. Overall ~85 %.**
\nThe remaining ~15 % cannot be done by software alone: real study responses, a live LLM run with your own key, a professional patent search, and filing.

## Still to do
1. Run the rewriting with a Gemini/Claude key on 3-5 documents and report how many variants pass the quality checks.
2. Human study (20+ people): can they tell copies apart; which reads more naturally (docs/HUMAN_EVAL.md).
3. Prior-art search and attorney review of docs/PATENT_DRAFT.md; file a provisional application before any public talk.
4. Optional: LLM-paraphrase attack test, baseline comparison against the Seminar 1 similarity-only attributor, port the Seminar 1 privacy masking.
