# Experimental results

Document: sample business plan, 35 sentences, **65 fingerprint slots**. 50 recipients, 150 trials per row, false-accusation budget 0.1% (Bonferroni over 50). Wording layer only (honeytokens excluded). Generated 2026-10-11 by `experiments/run_experiments.py`.

| Experiment | Setting | Top-1 correct | Guilty accused (strict) | Accused or likely | False accusation (strict) | False accused/likely | Mean readable slots |
|---|---|---|---|---|---|---|---|
| E1 excerpt length | 2 sentences | 25% | 0% | 0% | 0.0% | 0.0% | 4.1 |
| E1 excerpt length | 4 sentences | 61% | 0% | 5% | 0.0% | 0.0% | 8.2 |
| E1 excerpt length | 6 sentences | 77% | 3% | 23% | 0.0% | 0.0% | 12.0 |
| E1 excerpt length | 8 sentences | 91% | 11% | 51% | 0.0% | 0.0% | 15.9 |
| E1 excerpt length | 12 sentences | 99% | 43% | 93% | 0.0% | 0.0% | 24.5 |
| E1 excerpt length | 16 sentences | 100% | 82% | 100% | 0.0% | 0.0% | 32.3 |
| E1 excerpt length | 24 sentences | 100% | 100% | 100% | 0.0% | 0.0% | 47.0 |
| E1 excerpt length | 35 sentences | 100% | 100% | 100% | 0.0% | 0.0% | 65.0 |
| E2 retyping (lowercase, no punctuation) | 12 sentences | 99% | 47% | 93% | 0.0% | 0.0% | 24.6 |
| E3 OCR-like character noise | 1% chars, 12 sentences | 98% | 31% | 83% | 0.0% | 0.0% | 22.8 |
| E3 OCR-like character noise | 3% chars, 12 sentences | 98% | 17% | 75% | 0.0% | 0.0% | 19.1 |
| E4 attacker edits slot words | 0% of slots changed, full doc | 100% | 100% | 100% | 0.0% | 0.0% | 65.0 |
| E4 attacker edits slot words | 25% of slots changed, full doc | 100% | 100% | 100% | 0.0% | 0.0% | 49.1 |
| E4 attacker edits slot words | 50% of slots changed, full doc | 100% | 83% | 100% | 0.7% | 0.7% | 33.5 |
| E4 attacker edits slot words | 75% of slots changed, full doc | 94% | 10% | 59% | 0.0% | 0.0% | 17.1 |
| E5 collusion (random mix) | 2 colluders, full doc | 99% | 34% | 86% | 0.0% | 0.0% | 65.0 |
| E5 collusion (random mix) | 3 colluders, full doc | 89% | 5% | 40% | 0.0% | 1.3% | 65.0 |
| E5 collusion (random mix) | 4 colluders, full doc | 79% | 3% | 17% | 0.0% | 2.0% | 65.0 |
| E5 collusion (majority vote) | 3 colluders, full doc | 98% | 11% | 51% | 0.0% | 0.0% | 65.0 |
| E6 canonicalisation attack (all slots normalised) | full doc | 0% | 0% | 0% | 0.0% | 0.0% | 65.0 |

## Capacity: readable slots needed for the guilty recipient to clear the threshold (noise free)

| Recipients | Slots needed (FA budget 0.1%) |
|---|---|
| 10 | 22 |
| 50 | 27 |
| 200 | 31 |
| 1000 | 35 |
| 10000 | 42 |

## How to read this

* *Top-1 correct*: highest-scoring recipient is a guilty one. *Guilty accused*: at least one guilty recipient clears the statistical threshold. *False accusation*: some innocent recipient clears it. *Likely* is a weaker tier (posterior >= 0.95 and z >= 3) meant as an investigative lead.
* E6 shows the main limitation: an attacker who canonicalises every swappable word erases the wording fingerprint. The system correctly accuses nobody (no false accusation), and the honeytoken layer plus LLM-generated, context-specific variants are the countermeasures.
