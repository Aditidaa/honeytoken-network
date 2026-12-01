# Self-Mutating Honeytoken Network
**An AI-based, leak-source traceable document system** — Ramdeobaba University, B.Tech CSE (2024-28), Semester V.
Team: Saniya Jawarkar, Pranaya Chandekar, Deepika Pampati, Aditi Langde · Guide: Prof. Gulrukh Nazneen

One confidential document goes in; every recipient gets a **different but equally natural-sounding copy**. If any
excerpt leaks — even a retyped paragraph — the system works out **whose copy it was**, reports a
statistical confidence, and then **mutates** the document so the remaining recipients can be tracked with fresh codes.

## What makes it different
| Layer | Idea |
|---|---|
| **Wording fingerprint** | Meaning-preserving word/phrase swaps ("use" ↔ "utilize") chosen by an LLM (or an offline lexicon). The swaps live in the *words*, so they survive copy-paste, retyping and screenshots. |
| **Keyed collusion-resistant codes** | Each recipient's swap pattern is a Tardos-style code derived with `HMAC(secret, doc, slot, epoch, recipient)`. **No lookup table to steal**, and colluders who mix copies can still be accused with a p-value. |
| **Probabilistic matcher** | Aligns an excerpt to slots using context anchors, then outputs z-scores, Bonferroni p-values and posteriors for every recipient (not a yes/no). |
| **Honeytokens** | Per-recipient fake-but-plausible facts (codename, figure, name) and canary URL / e-mail that phone home when opened — an independent second layer. |
| **Self-mutation** | After a leak: slots exposed in the leak are re-keyed, slots attackers keep normalising are retired and replaced from a reserve, suspects are excluded, and a new revision is issued. Old revisions stay traceable. |
| **Evidence chain** | Hash-chained audit log + HTML evidence report with confidence figures. |

## Quick start
```bash
pip install -r requirements.txt
python demo.py                          # full pipeline in ~2 seconds (no web server)
python -m pytest -q                     # 21 tests (12 core + 9 web)
python experiments/baseline_vs_keyed.py # similarity-only vs keyed matcher -> docs/BASELINE.md
python experiments/run_experiments.py   # regenerates docs/RESULTS.md (~1 min, deterministic)
python run.py                           # live dashboard at http://localhost:8000
```
On the first visit choose **Create account** (username, email, password). Sign in later with username or email.
Optional: set `HTN_ADMIN_PASSWORD` to also enable a built-in `admin` login; otherwise one is generated in `data/admin_password.txt`.
On the dashboard press **Load demo case**, then follow the numbered steps on the Overview page.
Optional: `export GEMINI_API_KEY=...` (or `ANTHROPIC_API_KEY`) makes the **LLM generator** produce context-specific variants (falls back
to the offline lexicon automatically). `HTN_SECRET_KEY` sets the master key (otherwise `data/secret.key` is created).
`HTN_CANARY_BASE_URL` must be the public URL of your server for canary links to work.

### Marking honeytokens in your document
`[[HT:codename]]  [[HT:name]]  [[HT:email]]  [[HT:url]]  [[HT:figure=4.2]]` — replaced per recipient at distribution time.

### CLI
```bash
python -m htn.cli add-doc data/sample_business_plan.txt
python -m htn.cli add-recipient "Asha" --email asha@corp.test
python -m htn.cli distribute 1 --out out/
python -m htn.cli trace leaked.txt --doc 1
python -m htn.cli mutate 1 <leak_id>
```

### REST API (login required except the canary link)
`POST /signup` · `POST /login` · `POST /api/documents` (JSON or .txt/.docx/.pdf upload) · `POST /api/recipients` · `POST /api/documents/{id}/distribute` ·
`GET /api/documents/{id}/versions/{rid}` · `GET /api/documents/{id}/compare?a=&b=` · `POST /api/trace` (`persist:false` = live preview) ·
`POST /api/trace/image` (OCR; API only, no button in the dashboard) · `POST /api/simulate/leak` · `POST /api/documents/{id}/mutate` · `GET /api/leaks/{id}/report` ·
`GET /study` (public reading-study page) · `GET /api/study/results` · `GET /api/stream` (live events, SSE) · `GET /api/stats` · `GET /c/{tag}` (public canary) · `GET /api/audit/verify`

## Project layout
```
htn/        lexicon.py variants.py quality.py engine.py fingerprint.py matcher.py
            honeytokens.py mutation.py service.py db.py audit.py report.py ocr.py ingest.py web.py cli.py static/
run.py      starts the dashboard
data/       sample_business_plan.txt, sample_memo.txt
tests/      21 tests (core pipeline, collusion, mutation, audit, web API, live events, Gemini parsing)
experiments/run_experiments.py   reproducible evaluation -> docs/RESULTS.md
docs/       ARCHITECTURE.md  RESULTS.md  BASELINE.md  PATENT_DRAFT.md  PROJECT_STATUS.md  HUMAN_EVAL.md
```

## Honest limitations
* **Short excerpts carry few bits.** With the sample plan (65 slots), ~16 sentences give a strict accusation for 50
  recipients and ~12 sentences a "likely" call; 2–4 sentences are not enough. Longer documents = more capacity.
* **Canonicalisation attack:** if an attacker rewrites every swappable word back to one form (or runs the whole text
  through an LLM paraphraser), the wording fingerprint is erased. The system then accuses nobody (no false
  accusation — see E6) and you rely on honeytokens. LLM-generated context-specific variants make this harder than a
  public synonym list, but no text watermark is paraphrase-proof.
* Collusion by 3+ people needs the *full* document to produce a statistically strong accusation (see E5).
* The optional model-based quality gates (sentence-transformers / distilgpt2) and the LLM generators (Gemini / Claude) are implemented
  but were **never run against a live service** (no model downloads / API key in the build sandbox); the Gemini response-parsing is tested with a stub. The rule-based path is fully tested.
* The dashboard uses a single admin login and SQLite: a prototype, not an enterprise deployment. Put it behind HTTPS if exposed.
* Output is **probabilistic technical evidence**, not proof of guilt.

## v2 (multi-layer, attack-adaptive)
Adds morph (contractions / number words) and order (coordinated-item order) fingerprint layers, a layer-subset scan
matcher (`matcher.score_layered`), layer-adaptive self-mutation, and table-free copy storage. See `docs/V2_CHANGES.md`,
`docs/LAYERED_RESULTS.md` (`python experiments/layered_attack.py 50 100 300`, ~10 min) and `docs/SYNOPSIS_COMPLIANCE.md`.
Switches: `HTN_LAYERS=0` (v1 behaviour), `HTN_STORE_COPIES=1`, `HTN_MORPH_SPELLING=1`, `HTN_MORPH_NUMERALS=0`.
`python -m pytest -q` now runs 30 tests. Never share `data/secret.key` or `data/admin_password.txt`.


## UI changes (latest)
* Removed the "How many people can this protect?" capacity panel from *Protect Document*.
* Removed the *Screenshot (OCR)* button from *Investigate Leak* (the OCR API endpoint is still available).
* Removed the "How we worked this out" panel from the leak result.
* Removed the "For reviewers · patent support" line from *Technology & evidence*; related claim/card text updated.
* Removed the "System architecture" diagram and the "The core idea in one formula" box from *Technology & evidence*.


## Presentation build (simplified UI + PAWS text helper)

The UI is simplified to keep the main workflow prominent: Dashboard, Protect Document,
Copies & Honeytokens, Investigate Leak, and Self-Mutation. Supporting/advanced navigation
items and top-bar extras are hidden for the presentation build.

### Prepare a longer PAWS text document
1. Keep `make_paws_document.py` beside `test-00000-of-00001-ce9a1995272f601d.parquet`.
2. Run `py -m pip install pandas pyarrow` if needed.
3. Run `py make_paws_document.py`.
4. Upload `paws_long_document.txt` under Protect Document.
5. Check the slot-map count before distributing copies. PAWS is paraphrase data, not recipient-attribution ground truth.
6. Add recipients and issue copies. Use the issued copy text as a source for the leak test.

Do not report a recipient as identified unless the app verdict is `accused`. `likely` and
`inconclusive` are not confirmed identifications. Do not lower the statistical threshold
just to force a positive result; that would increase false accusations.

### Validation
Core and layer tests passed in the build environment (21 tests). The web tests could not be
collected there because Flask was not installed in that environment. Run `py -m pip install -r requirements.txt`
then `py -m pytest -q` on the target Windows machine.

## Final presentation cleanup
* Kept the complete document-protection, recipient-copy, leak-investigation, self-mutation, and audit workflows.
* Simplified the Self-Mutation screen by removing the large per-slot numbered grid and its legend; mutation totals remain visible.
* Shortened repeated explanatory text in the mutation result cards.
* Removed the guided 60-second demo controls as requested; the sample-data loading button remains available.
* No Remote Desktop control or 60-minute demo option was present in this source build.

## Run the final project (Windows PowerShell)
Open PowerShell in the folder containing this README and `requirements.txt`, then run:
```powershell
python -m pip install -r requirements.txt
python -m pytest -q
python run.py
```
Open `http://localhost:8000`. For the demo, sign in, choose **Load demo data**, then use **Investigate Leak → Leak it → Self-Mutation → Audit Chain**.
