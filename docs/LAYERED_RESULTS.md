# v2 results: layered fingerprint vs layer-neutralising attacker

50 recipients, 100 trials per cell, false-accusation budget 0.1%. Generated 2026-10-18 by `experiments/layered_attack.py`. 'Old matcher' = `matcher.score` (all slots pooled); 'Layered' = `matcher.score_layered` (layer-subset scan, Bonferroni over recipients x subsets).

## business plan only (35 sentences)

Slots per layer: {'lexical': 53, 'morph': 11}.  Total 64.

| Attack | Matcher | Top-1 correct | Guilty accused (strict) | Accused or likely | False accusation | Mean readable slots | Layer flagged compromised |
|---|---|---|---|---|---|---|---|
| no attack | old | 100% | 100% | 100% | 0.0% | 64.0 | - |
| no attack | layered | 100% | 100% | 100% | 0.0% | 64.0 | 0% |
| lexical layer neutralised | old | 12% | 0% | 3% | 0.0% | 64.0 | - |
| lexical layer neutralised | layered | 78% | 0% | 9% | 0.0% | 64.0 | 9% |
| lexical neutralised, half-document excerpt | old | 10% | 0% | 0% | 0.0% | 33.4 | - |
| lexical neutralised, half-document excerpt | layered | 23% | 0% | 0% | 0.0% | 33.4 | 0% |
| lexical + morph neutralised (only 'order' left) | old | 1% | 0% | 0% | 0.0% | 64.0 | - |
| lexical + morph neutralised (only 'order' left) | layered | 1% | 0% | 0% | 0.0% | 64.0 | 0% |
| all layers neutralised | old | 1% | 0% | 0% | 0.0% | 64.0 | - |
| all layers neutralised | layered | 3% | 0% | 0% | 0.0% | 64.0 | 0% |

## plan + risk report (76 sentences)

Slots per layer: {'lexical': 75, 'morph': 34, 'order': 7}.  Total 116.

| Attack | Matcher | Top-1 correct | Guilty accused (strict) | Accused or likely | False accusation | Mean readable slots | Layer flagged compromised |
|---|---|---|---|---|---|---|---|
| no attack | old | 100% | 100% | 100% | 0.0% | 115.5 | - |
| no attack | layered | 100% | 100% | 100% | 0.0% | 115.5 | 0% |
| lexical layer neutralised | old | 78% | 9% | 38% | 0.0% | 115.0 | - |
| lexical layer neutralised | layered | 100% | 82% | 100% | 0.0% | 115.0 | 100% |
| lexical neutralised, half-document excerpt | old | 43% | 3% | 24% | 0.0% | 59.9 | - |
| lexical neutralised, half-document excerpt | layered | 84% | 16% | 64% | 0.0% | 59.9 | 61% |
| lexical + morph neutralised (only 'order' left) | old | 2% | 0% | 2% | 0.0% | 115.0 | - |
| lexical + morph neutralised (only 'order' left) | layered | 24% | 0% | 0% | 0.0% | 115.0 | 0% |
| all layers neutralised | old | 0% | 0% | 0% | 0.0% | 115.0 | - |
| all layers neutralised | layered | 0% | 0% | 0% | 0.0% | 115.0 | 0% |

## Null check: leak of a copy that belongs to nobody on the list (all 50 recipients innocent)

| Neutralised layers | Matcher | Any recipient accused | Any accused or likely |
|---|---|---|---|
| none | old | 0/300 | 13/300 |
| none | layered | 0/300 | 3/300 |
| ['lexical'] | old | 0/300 | 18/300 |
| ['lexical'] | layered | 0/300 | 1/300 |

Unrelated text (contains contractions / numerals / pairs by design): false accusation 0.0% over 100 trials.

