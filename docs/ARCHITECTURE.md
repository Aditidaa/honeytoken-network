# Architecture

```mermaid
flowchart TD
  A[Original document + [[HT:..]] markers] --> B[Sentence splitter]
  B --> C[Variant generator<br/>LLM + lexicon]
  C --> D[Quality gate<br/>semantic + fluency]
  D --> E[Slot selection<br/>non-adjacent, anchored]
  E --> F[(Revision store<br/>template, slots, spares)]
  F --> G[Keyed code engine<br/>HMAC → Tardos symbols]
  G --> H[Per-recipient render + honeytokens]
  H --> I[Recipients]
  I -. leak .-> J[Excerpt / screenshot → OCR → normalise]
  J --> K[Slot aligner]
  K --> L[Scoring: z, p-value, posterior]
  H --> M[Honeytoken + canary scan]
  L --> N[Verdict + evidence report]
  M --> N
  N --> O[Self-mutation engine]
  O --> F
  P[(Hash-chained audit log)] -.records.- N
```

## Key algorithms
**Slot extraction.** Candidates are word/phrase spans (≤3 words) with ≥2 meaning-equivalent options. Context guards
(`lexicon.py`) stop part-of-speech errors ("the *use* of" is never turned into "the *utilize* of"; "an"/"a" agreement is kept).
Slots must be ≥2 words apart and away from honeytoken markers so each keeps 1–2 context words on both sides (**anchors**).

**Code generation.** For slot *i* with epoch *e*: bias `p_i = sin²(r)`, `r ~ U[asin√t, acos√t]` (arcsine law, t=0.05);
recipient bit `x = 1[ U(HMAC(k,"x",doc,i,e,recipient)) < p_i ]`. Everything is recomputable from the key; no mapping table is stored.

**Matching.** `observe()` normalises the excerpt (case, punctuation, quotes, zero-width chars, hyphenation), then for each slot
searches `left-anchor (optionA|optionB) right-anchor`, falling back from two-sided to two-word one-sided anchors. A slot
whose context is present but whose word is neither option is flagged **tampered** and counted.
`score()` computes the Tardos accusation score per recipient, `z = S/√n`, Bonferroni p-value, and a noisy-channel
posterior. Verdict tiers: **accused** (z ≥ Φ⁻¹(1−FA/N)), **likely** (posterior ≥ 0.95 and z ≥ 3), **inconclusive**.
Expected score per slot for the true recipient is `(1−2t)/(π/2−2·asin√t) ≈ 0.80`, so the needed number of readable slots is
`n ≈ (z_thr/0.80)²` (27 for 50 recipients at a 0.1% false-accusation budget).

**Self-mutation.** Input: a traced leak. Slots observed in the leak → `epoch += 1` (new bias, new symbols, rotated word pair when
the pool has ≥3 options). Slots with ≥2 tamper sightings are retired and replaced by reserve candidates. Suspects are flagged
and excluded; a new revision is issued to everyone else. The matcher tries every issued revision, so older leaks stay traceable.

**Evidence integrity.** Each audit row stores `SHA-256(prev_hash | ts | event | payload)`; `/api/audit/verify` detects edits.
