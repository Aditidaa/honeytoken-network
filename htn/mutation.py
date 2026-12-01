"""Self-mutation: after a leak, re-key and re-shape the document.

* slots whose symbols were exposed in the leak get a new epoch (new bias p,
  new recipient symbols and, if the pool allows, a different word pair)
* slots that attackers keep normalising away (tamper count) are retired and
  replaced by fresh slots taken from the spare-candidate reserve
"""
import copy

from . import config
from .engine import can_add
from .fingerprint import attach_anchors, build_template
from .textutil import HT_RE


def mutate_revision(rev: dict, burned_ids, tampered_counts: dict, compromised_layers=()):
    """compromised_layers (v2): layers an attacker was seen to neutralise.  Their slots are swapped for reserve
    candidates from *healthy* layers wherever a reserve candidate fits, so the new revision carries more
    fingerprint capacity in the layers the attacker cannot (yet) remove."""
    compromised_layers = set(compromised_layers)
    base = rev["base_text"]
    markers = [(m.start(), m.end()) for m in HT_RE.finditer(base)]
    kept, retired = [], []
    for s in rev["slots"]:
        s = copy.deepcopy(s)
        if tampered_counts.get(s["id"], 0) >= config.TAMPER_DEACTIVATE_AT:
            retired.append(s["id"])
            continue
        if s["id"] in burned_ids:
            s["epoch"] += 1
        kept.append(s)
    next_id = max([s["id"] for s in rev["slots"]] + [-1]) + 1
    spares, added = list(rev["spares"]), []
    target = len(rev["slots"])

    class _C:  # duck-typed candidate
        def __init__(self, sp):
            self.start, self.end = sp["start"], sp["end"]

    def _healthy(sp):
        return sp.get("layer", "lexical") not in compromised_layers

    def _take(sp):
        nonlocal next_id
        kept.append({"id": next_id, "start": sp["start"], "end": sp["end"], "pool": sp["pool"], "epoch": 0,
                     "active": True, "sentence": sp["sentence"], "layer": sp.get("layer", "lexical")})
        added.append(next_id)
        next_id += 1
        spares.remove(sp)

    # 1) move slots out of compromised layers into healthy-layer reserve candidates
    moved = []
    for s in [s for s in kept if s.get("layer", "lexical") in compromised_layers]:
        rest = [k for k in kept if k is not s]
        for sp in [x for x in spares if _healthy(x)]:
            if can_add(base, rest, _C(sp), markers):
                kept.remove(s)
                retired.append(s["id"])
                moved.append(s["id"])
                _take(sp)
                break
    # 2) refill to the original size, healthy layers first
    spares.sort(key=lambda sp: not _healthy(sp))
    for sp in list(spares):
        if len(kept) >= target:
            break
        if can_add(base, kept, _C(sp), markers):
            _take(sp)
    kept.sort(key=lambda s: s["start"])
    template = build_template(base, kept)
    attach_anchors(template, kept)
    new = {"base_text": base, "template": template, "slots": kept, "spares": spares,
           "stats": dict(rev.get("stats", {}), slots=len(kept), spares=len(spares))}
    return new, {"rekeyed": sorted(burned_ids & {s["id"] for s in kept}),
                 "retired": retired, "added": added, "moved_out_of_layers": moved}
