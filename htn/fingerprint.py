"""Keyed fingerprint codes + template building/rendering.

No per-recipient lookup table is needed: the symbol a recipient receives at
a slot is a pure function  HMAC(secret, doc, slot, epoch, recipient).
Symbols follow Tardos-style biased Bernoulli codes (bias p_i per slot, arcsine
distribution), which gives collusion-resistant accusation scores.
"""
import hashlib
import hmac
import math
import re

from . import config
from .textutil import HT_RE, norm_tokens

_SLOT_RE = re.compile(r"(\x01\d+\x02|\x03)")


def _u(key: bytes, *parts) -> float:
    h = hmac.new(key, "|".join(map(str, parts)).encode(), hashlib.sha256).digest()
    return (int.from_bytes(h[:8], "big") + 0.5) / 2 ** 64


def slot_p(key, doc_id, slot_id, epoch, t=None):
    t = config.P_CUTOFF if t is None else t
    lo, hi = math.asin(math.sqrt(t)), math.acos(math.sqrt(t))
    r = lo + _u(key, "p", doc_id, slot_id, epoch) * (hi - lo)
    return math.sin(r) ** 2


def symbol(key, doc_id, slot, recipient_id) -> int:
    p = slot_p(key, doc_id, slot["id"], slot["epoch"])
    return 1 if _u(key, "x", doc_id, slot["id"], slot["epoch"], recipient_id) < p else 0


def pair_for(slot):
    n = len(slot["pool"])
    pairs = [(0, 1)] if n <= 2 else [(i, (i + 1) % n) for i in range(n)]
    return pairs[slot["epoch"] % len(pairs)]


def slot_options(slot):
    i, j = pair_for(slot)
    return [slot["pool"][i], slot["pool"][j]]


def expected_gain(t=None):
    """Mean Tardos score per observed slot for the true recipient."""
    t = config.P_CUTOFF if t is None else t
    a = math.asin(math.sqrt(t))
    return (1 - 2 * t) / (math.pi / 2 - 2 * a)


def min_slots_needed(n_recipients, fp=None, t=None):
    """Observed slots needed so the guilty recipient clears the accusation
    threshold (noise free), for a given false-accusation budget."""
    from statistics import NormalDist
    fp = config.FALSE_ACCUSATION_RATE if fp is None else fp
    z = NormalDist().inv_cdf(1 - fp / max(n_recipients, 1))
    return math.ceil((z / expected_gain(t)) ** 2)


# ---------------------------------------------------------------- templates
def build_template(base_text, slots):
    out, pos = [], 0
    for s in sorted(slots, key=lambda s: s["start"]):
        out.append(base_text[pos:s["start"]])
        out.append(f"\x01{s['id']}\x02")
        pos = s["end"]
    out.append(base_text[pos:])
    return "".join(out)


def attach_anchors(template, slots):
    """Store up to 2 context words on each side (never crossing another slot or
    honeytoken) so a leaked excerpt can be aligned to the slot."""
    t = HT_RE.sub("\x03", template)
    parts = _SLOT_RE.split(t)
    by_id = {s["id"]: s for s in slots}
    for k, part in enumerate(parts):
        if part.startswith("\x01"):
            sid = int(part[1:-1])
            by_id[sid]["left"] = norm_tokens(parts[k - 1])[-2:] if k > 0 else []
            by_id[sid]["right"] = norm_tokens(parts[k + 1])[:2] if k + 1 < len(parts) else []
    return slots


def render(template, slots, key, doc_id, recipient_id, tamper_ids=()):
    by_id = {s["id"]: s for s in slots}

    def sub(m):
        s = by_id[int(m.group(1))]
        if not s.get("active", True):
            return s["pool"][0]
        if s["id"] in tamper_ids:
            return "xyzzy"
        return slot_options(s)[symbol(key, doc_id, s, recipient_id)]
    return re.sub(r"\x01(\d+)\x02", sub, template)
