# Baseline comparison: similarity-only vs keyed slot matcher

50 recipients, 150 trials per row, sample business plan. Baseline = TF-IDF cosine over each recipient's copy, always names the best match (the Seminar 1 style of attribution, without its other signals). Keyed = this project's matcher at the strict 0.1% false-accusation budget.

| Excerpt | Baseline names the right person | Keyed ranks the right person first | Keyed names exactly the right person (strict) | Keyed names a wrong person |
|---|---|---|---|---|
| 4 sentences, plain | 47% | 57% | 0% | 0.0% |
| 4 sentences, retyped | 39% | 53% | 0% | 0.0% |
| 8 sentences, plain | 83% | 94% | 9% | 0.0% |
| 8 sentences, retyped | 79% | 95% | 8% | 0.0% |
| 12 sentences, plain | 97% | 99% | 40% | 0.0% |
| 12 sentences, retyped | 96% | 99% | 43% | 0.0% |
| 16 sentences, plain | 100% | 100% | 88% | 0.0% |
| 16 sentences, retyped | 100% | 100% | 82% | 0.0% |
| 24 sentences, plain | 100% | 100% | 100% | 0.0% |
| 24 sentences, retyped | 100% | 100% | 100% | 0.0% |

## Leaks that should point to nobody

| Leak | Baseline | Keyed matcher |
|---|---|---|
| unrelated text | still names recipient 12 | names nobody |
| copy with every slot normalised | still names recipient 49 | names nobody |

## How to read this

* On ranking alone the two are close; the keyed matcher ranks the right person first slightly more often on short excerpts. Do not claim the keyed matcher is far more accurate at naming someone. The difference is in what it can promise.
* What the baseline cannot do is say how sure it is or refuse to answer: it always names somebody, including for unrelated text or a normalised copy. The keyed matcher abstains unless the evidence clears a p-value threshold, and it keeps working when copies are combined by colluders (see RESULTS.md, E5).
* The two can be combined: use the keyed result as the decision and similarity as a tie-break lead.
