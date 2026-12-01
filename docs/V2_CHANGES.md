# v2: multi-layer, attack-adaptive fingerprint

## Why
v1 hides the whole fingerprint in synonym choice. One synonym normaliser (or an LLM paraphrase of the lexical words)
erases it (RESULTS.md, E6). v2 adds independent layers and makes both the matcher and the self-mutation layer-aware.

## What changed
| Area | Change |
|---|---|
| `htn/layers.py` (new) | `MorphGenerator` (contractions, number words vs digits, optional US/UK spelling) and `OrderGenerator` (order of coordinated nouns/adjectives and of the first two items in a 3-item list). Conservative guards: never swaps action sequences, keeps a/an agreement, never touches sentence-final "we are", `$3`, `3%`, `3,000`, `section 3`. |
| `variants.py`, `engine.py` | `Candidate.layer`, per-layer quotas, slot and spare records carry `layer`. `HTN_LAYERS=0` restores v1 behaviour. |
| `matcher.score_layered` | Scans every non-empty subset of layers that have >= 4 readable slots; each recipient keeps the best-z subset. p-values corrected by recipients x subsets. Reports `excluded_layers` and `compromised_layers`. Posterior computed on one common slot set. `likely` tier needs a family-wise p <= 0.05. |
| `mutation.mutate_revision` | `compromised_layers`: slots of a neutralised layer are swapped for reserve candidates in healthy layers. |
| `service.py`, `db.py` | **No per-recipient text is stored** (table `issued` records only who holds which revision); copies are recomputed from the key. `HTN_STORE_COPIES=1` restores storage. |
| `quality.py` | Digit rule relaxed for the morph layer only (number words). |
| tests | `tests/test_layers.py` (9 tests). Existing 21 tests unchanged and passing. |
| experiments | `experiments/layered_attack.py` -> `docs/LAYERED_RESULTS.md`. |

## Statistical argument (for the report / attorney)
For an innocent recipient the keyed symbols are independent of the leaked text, so the Tardos z-score is ~N(0,1) under
any *fixed* subset of layers. The subset is chosen from the leaked text and the recipient's own scores, so the maximum over
K subsets is corrected by a factor K (union bound) on top of the factor N for recipients. The false-accusation budget is
therefore preserved. `docs/LAYERED_RESULTS.md` includes an empirical null check (leaks of a copy that belongs to nobody on the list).

## Limits (read before claiming anything)
* A layer only helps if the document has enough slots in it. The 35-sentence plan has 11 morph slots and no order slots, so
  after a lexical-layer attack it improves *ranking* but cannot reach a strict accusation. ~76 sentences were enough in our test.
* An attacker who neutralises every layer (or paraphrases with an LLM) still wins; honeytokens remain the fallback.
* Mixed "3"/"three" or "we're"/"we are" inside one copy can look slightly inconsistent; check it in the human study.
* The attack model is synthetic (recipient-independent canonical form); no real normaliser or LLM paraphraser was tested.
* `sample_risk_report.txt` was written by the team to contain these constructs; results on it are illustrative.

## Calibration finding (found during v2 testing)
On leaks from an outsider (all 50 recipients innocent) the **v1** `likely` tier fired in 13-18 of 300 trials (4-6%), because
the posterior assumes the leaker is on the list and z >= 3 is uncorrected. The strict `accused` tier never fired (0/300).
v2's `score_layered` additionally requires a family-wise p <= 0.05, bringing `likely` to 1-3 of 300. Treat `likely` as a
lead, never as evidence; `accused` is the only tier with a stated error budget. (`matcher.score` itself is unchanged.)
