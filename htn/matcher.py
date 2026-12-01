"""Leak matching: align excerpt to slots, then score every candidate recipient.

Two complementary scores are produced per recipient:
  * log-likelihood posterior under a noisy-channel model (single leaker)
  * Tardos accusation score / z-value (robust to collusion, with p-values)
"""
import math
import re
from statistics import NormalDist

from . import config
from .fingerprint import expected_gain, min_slots_needed, slot_options, slot_p, symbol
from .textutil import norm_string, norm_tokens

_ND = NormalDist()


def observe(leaked_text, slots):
    """-> {slot_id: ('bit', 0|1) | ('missing',) | ('ambiguous',) | ('tampered',)}"""
    s = " " + " ".join(norm_tokens(leaked_text)) + " "
    out = {}
    for slot in slots:
        if not slot.get("active", True):
            continue
        opts = [norm_string(o) for o in slot_options(slot)]
        if not all(opts) or opts[0] == opts[1]:
            continue
        L, R = slot.get("left", []), slot.get("right", [])
        configs, seen = [], set()
        for l, r in ((L[-2:], R[:2]), (L[-1:], R[:1]), (L[-2:], []), ([], R[:2]),
                     ):
            k = (tuple(l), tuple(r))
            if (l or r) and k not in seen:
                seen.add(k)
                configs.append((l, r))
        alt = "|".join(re.escape(o) for o in sorted(opts, key=len, reverse=True))
        status = ("missing",)
        for l, r in configs:
            pat = "(?<= )" + "".join(re.escape(w) + " " for w in l) + f"({alt})" + \
                  "".join(" " + re.escape(w) for w in r) + "(?= )"
            found = {m.group(1) for m in re.finditer(pat, s)}
            if len(found) == 1:
                status = ("bit", opts.index(found.pop()))
                break
            if len(found) > 1:
                status = ("ambiguous",)
                break
        if status[0] == "missing" and L and R:
            pat = "(?<= )" + re.escape(L[-1]) + r" ((?:\S+ ){1,4}?)" + re.escape(R[0]) + "(?= )"
            for m in re.finditer(pat, s):
                if m.group(1).strip() not in opts:
                    status = ("tampered",)
                    break
        out[slot["id"]] = status
    return out


def score(key, doc_id, slots, observed, recipients, fp_rate=None, eps=None):
    """recipients: list of {'id','name'}; observed: output of observe()."""
    fp_rate = config.FALSE_ACCUSATION_RATE if fp_rate is None else fp_rate
    eps = config.NOISE_EPS if eps is None else eps
    by_id = {s["id"]: s for s in slots}
    bits = {sid: st[1] for sid, st in observed.items() if st[0] == "bit"}
    n = len(bits)
    N = max(len(recipients), 1)
    thr = _ND.inv_cdf(1 - fp_rate / N)
    rows = []
    for r in recipients:
        m = mm = 0
        S = 0.0
        for sid, y in bits.items():
            slot = by_id[sid]
            x = symbol(key, doc_id, slot, r["id"])
            p = slot_p(key, doc_id, sid, slot["epoch"])
            if x == y:
                m += 1
            else:
                mm += 1
            if y == 1:
                S += math.sqrt((1 - p) / p) if x == 1 else -math.sqrt(p / (1 - p))
            else:
                S += math.sqrt(p / (1 - p)) if x == 0 else -math.sqrt((1 - p) / p)
        z = S / math.sqrt(n) if n else 0.0
        pval = min(1.0, (1 - _ND.cdf(z)) * N)
        ll = m * math.log(1 - eps) + mm * math.log(eps)
        rows.append({"recipient_id": r["id"], "name": r.get("name"), "matches": m,
                     "mismatches": mm, "tardos_score": round(S, 3), "z": round(z, 3),
                     "p_value_bonferroni": pval, "_ll": ll})
    mx = max((r["_ll"] for r in rows), default=0)
    tot = sum(math.exp(r["_ll"] - mx) for r in rows) or 1
    for r in rows:
        r["posterior"] = round(math.exp(r.pop("_ll") - mx) / tot, 4)
    rows.sort(key=lambda r: -r["z"])
    accused = [r for r in rows if r["z"] >= thr and n >= config.MIN_OBSERVED]
    ids = {r["recipient_id"] for r in accused}
    # weaker tier: one clearly dominant candidate (single-leaker model) that is
    # still individually significant (z >= LIKELY_Z) but below the strict threshold
    likely = [r for r in rows if r["recipient_id"] not in ids and r["posterior"] >= 0.95
              and r["z"] >= config.LIKELY_Z and n >= config.MIN_OBSERVED]
    return {"n_observed": n, "threshold_z": round(thr, 3), "ranking": rows,
            "accused": accused, "likely": likely,
            "slots_needed_noise_free": min_slots_needed(N, fp_rate)}


# =============================================================================================================
# v2: layer-subset scan statistic
# =============================================================================================================
def _terms(key, doc_id, slots_by_id, bits, recipient_id):
    """Per-slot Tardos terms for one recipient -> {slot_id: (term, matched)}."""
    out = {}
    for sid, y in bits.items():
        slot = slots_by_id[sid]
        x = symbol(key, doc_id, slot, recipient_id)
        p = slot_p(key, doc_id, sid, slot["epoch"])
        if y == 1:
            t = math.sqrt((1 - p) / p) if x == 1 else -math.sqrt(p / (1 - p))
        else:
            t = math.sqrt(p / (1 - p)) if x == 0 else -math.sqrt((1 - p) / p)
        out[sid] = (t, x == y)
    return out


def score_layered(key, doc_id, slots, observed, recipients, fp_rate=None, eps=None):
    """Like `score`, but robust to an attacker who neutralises one fingerprint layer.

    Slots belong to layers (lexical / morph / order).  If at least two layers have >= MIN_LAYER_SLOTS readable
    slots, every non-empty subset of those layers is scored and each recipient keeps the subset with the highest
    z-value.  A layer the attacker normalised carries no information about the recipient, so it only adds noise;
    the scan drops it automatically.

    Validity: for an innocent recipient the symbols are independent of the leaked text, so z is N(0,1) under every
    fixed subset.  Taking the maximum over K subsets is controlled by a Bonferroni factor, so the p-value is
    corrected by N (recipients) x K (subsets) and the false-accusation budget is unchanged.
    Layers with fewer readable slots than MIN_LAYER_SLOTS are always included (not scanned).
    Falls back to `score` when fewer than two layers are readable."""
    from itertools import combinations
    from collections import Counter
    fp_rate = config.FALSE_ACCUSATION_RATE if fp_rate is None else fp_rate
    eps = config.NOISE_EPS if eps is None else eps
    by_id = {s["id"]: s for s in slots}
    bits = {sid: st[1] for sid, st in observed.items() if st[0] == "bit"}
    layer_of = {sid: by_id[sid].get("layer", "lexical") for sid in bits}
    cnt = Counter(layer_of.values())
    eligible = sorted(L for L, c in cnt.items() if c >= config.MIN_LAYER_SLOTS)
    if len(eligible) < 2:
        res = score(key, doc_id, slots, observed, recipients, fp_rate, eps)
        res.update(layers={L: {"n_observed": c} for L, c in cnt.items()}, subsets_scanned=1, excluded_layers=[],
                   compromised_layers=[])
        return res
    subsets = [c for r in range(1, len(eligible) + 1) for c in combinations(eligible, r)]
    K, N = len(subsets), max(len(recipients), 1)
    thr = _ND.inv_cdf(1 - fp_rate / (N * K))
    always = [sid for sid in bits if layer_of[sid] not in eligible]
    rows = []
    for r in recipients:
        terms = _terms(key, doc_id, by_id, bits, r["id"])
        agg = {}
        for L in eligible + ["_always"]:
            ids = always if L == "_always" else [sid for sid in bits if layer_of[sid] == L]
            agg[L] = (sum(terms[i][0] for i in ids), len(ids), sum(terms[i][1] for i in ids))
        best = None
        for sub in subsets:
            parts = [agg[L] for L in sub] + [agg["_always"]]
            n = sum(p[1] for p in parts)
            S = sum(p[0] for p in parts)
            z = S / math.sqrt(n) if n else 0.0
            if best is None or z > best[0]:
                best = (z, S, n, sub, sum(p[2] for p in parts))
        z, S, n, sub, m = best
        rows.append({"recipient_id": r["id"], "name": r.get("name"), "matches": m, "mismatches": n - m,
                     "tardos_score": round(S, 3), "z": round(z, 3), "n_used": n, "_agg": agg,
                     "p_value_bonferroni": min(1.0, (1 - _ND.cdf(z)) * N * K),
                     "layers_used": list(sub),
                     "layer_z": {L: round(agg[L][0] / math.sqrt(agg[L][1]), 3) for L in eligible if agg[L][1]}})
    rows.sort(key=lambda r: -r["z"])
    # Posterior (single-leaker noisy-channel model) must compare recipients on ONE common slot set, otherwise a
    # tiny lucky subset wins.  Use the layers the leading suspect was scored on.
    common = list(rows[0]["layers_used"]) + ["_always"] if rows else []
    for r in rows:
        m = sum(r["_agg"][L][2] for L in common)
        n = sum(r["_agg"][L][1] for L in common)
        r["matches"], r["mismatches"] = m, n - m
        r["_ll"] = m * math.log(1 - eps) + (n - m) * math.log(eps)
    mx = max((r["_ll"] for r in rows), default=0)
    tot = sum(math.exp(r["_ll"] - mx) for r in rows) or 1
    for r in rows:
        r["posterior"] = round(math.exp(r.pop("_ll") - mx) / tot, 4)
        r.pop("_agg")
    accused = [r for r in rows if r["z"] >= thr and r["n_used"] >= config.MIN_OBSERVED]
    ids = {r["recipient_id"] for r in accused}
    # 'likely' must be significant after the same multiple-comparison correction (family-wise p <= LIKELY_P);
    # the posterior alone assumes the leaker is on the list and would always crown someone for an outsider's leak.
    likely = [r for r in rows if r["recipient_id"] not in ids and r["posterior"] >= 0.95
              and r["z"] >= config.LIKELY_Z and r["p_value_bonferroni"] <= config.LIKELY_P
              and r["n_used"] >= config.MIN_OBSERVED]
    # A layer is "compromised" when the leading suspect is supported by other layers, yet this layer looks
    # significantly *less* like the suspect's copy than a genuine leak would (expected z ~ gain * sqrt(n)).
    gain = expected_gain()
    compromised = []
    lead = (accused or likely or [None])[0]
    if lead:
        for L in eligible:
            n_l = cnt[L]
            zl = lead["layer_z"].get(L)
            if zl is not None and L not in lead["layers_used"] and zl < gain * math.sqrt(n_l) - config.LAYER_DECOUPLE_SD:
                compromised.append(L)
    return {"n_observed": len(bits), "threshold_z": round(thr, 3), "ranking": rows, "accused": accused,
            "likely": likely, "slots_needed_noise_free": min_slots_needed(N, fp_rate / K),
            "layers": {L: {"n_observed": c} for L, c in cnt.items()}, "subsets_scanned": K,
            "excluded_layers": [] if not lead else [L for L in eligible if L not in lead["layers_used"]],
            "compromised_layers": compromised}
