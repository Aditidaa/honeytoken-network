# Synopsis vs. implementation (checked 18 Oct 2026)

| Synopsis item | Status | Evidence / caveat |
|---|---|---|
| Objective 1: several meaning-preserving versions via AI rewriting | **Mostly met** | Rule-based lexicon is the default and is tested. Gemini/Claude generators exist but were never run against a live service; model-based quality gates never run. |
| Objective 2: unique, natural, invisible per-recipient versions | **Met technically; naturalness unproven** | Copies are unique (tests). The human study (`/study`) needs 20+ participants. |
| Objective 3: matcher that identifies the source version | **Met (and exceeds)** | z-scores, Bonferroni p-values, posteriors, abstains on unrelated text. |
| Objective 4: survive copy-paste, retyping, screenshots | **Met for copy/retype; screenshots lightly tested** | Retyping in RESULTS.md E2; OCR path checked with Tesseract plus simulated noise (E3). |
| Objective 5: evaluate accuracy and naturalness on samples | **Accuracy met; naturalness pending** | Only two sample documents (three with `sample_risk_report.txt`, written by the team). |
| Tech: Python, Flask, SQLite, sample documents | **Met** | |
| "Private mapping table" of recipient -> version | **Deliberately replaced** | Keyed derivation (no table). v2 also stops storing per-recipient text. |
| "Matching that works even on small excerpts" | **Not met for very short excerpts** | 2-4 sentences carry too few bits; ~16 sentences for a strict call at 50 recipients. Honeytokens help. |
| Scope: plain text / .docx; no images; does not prevent leaks | **Met** | Also accepts text-based PDF. |

Hygiene: `data/secret.key` and `data/admin_password.txt` must never be shared or committed (v2 `.gitignore` covers both).
