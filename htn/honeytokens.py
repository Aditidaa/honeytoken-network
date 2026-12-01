"""Per-recipient honeytokens: plausible fake facts + canary URL/e-mail.

Authors place markers in the source document:
   [[HT:codename]] [[HT:name]] [[HT:email]] [[HT:url]] [[HT:figure=4.2]]
Each recipient gets a unique, deterministic-but-unguessable value.
"""
import hashlib
import hmac
import re

from . import config
from .textutil import HT_RE

ADJ = ["Silver", "Crimson", "Quiet", "Northern", "Amber", "Iron", "Velvet", "Hollow", "Cobalt",
       "Swift", "Golden", "Lunar", "Granite", "Scarlet", "Ivory", "Distant", "Burning", "Emerald",
       "Hidden", "Rapid", "Silent", "Azure", "Copper", "Wild", "Frozen", "Bright", "Dusty", "Noble",
       "Rustic", "Gentle"]
NOUN = ["Falcon", "Harbor", "Meridian", "Lantern", "Summit", "Orchid", "Compass", "Anchor", "Beacon",
        "Canyon", "Delta", "Echo", "Forge", "Glacier", "Horizon", "Island", "Jasper", "Kestrel",
        "Lagoon", "Mosaic", "Nebula", "Oasis", "Pinnacle", "Quarry", "Ridge", "Sparrow", "Tundra",
        "Vertex", "Willow", "Zephyr"]
FIRST = ["Aarav", "Meera", "Rohan", "Kavya", "Arjun", "Isha", "Vikram", "Nisha", "Karan", "Sneha",
         "Daniel", "Priya", "Samuel", "Anika", "Nikhil", "Tara", "Rahul", "Diya", "Omar", "Leena"]
LAST = ["Deshmukh", "Kulkarni", "Bhosale", "Gaikwad", "Joshi", "Patil", "Wagh", "Rane", "Sathe",
        "Pawar", "Menon", "Iyer", "Naidu", "Shetty", "Kapoor", "Bose", "Sarkar", "Thakur", "Nair", "Rao"]


def _h(key, *parts):
    return hmac.new(key, "|".join(map(str, parts)).encode(), hashlib.sha256).digest()


def tag_for(key, doc_id, rev, recipient_id):
    return _h(key, "tag", doc_id, rev, recipient_id).hex()[:10]


def _pick(key, used, ctx, choices_fn):
    for attempt in range(500):
        v = choices_fn(int.from_bytes(_h(key, *ctx, attempt)[:8], "big"))
        if v not in used:
            return v
    raise RuntimeError("honeytoken space exhausted")


def _figure(key, ctx, base, used):
    d = len(base.split(".")[1]) if "." in base else 0
    b = float(base)
    for dec in (d + 1, d + 2, d + 3):
        step = 10 ** -dec
        K = max(int(0.05 * b / step), 3)
        vals = [f"{b + k * step:.{dec}f}" for k in range(-K, K + 1) if k != 0]
        vals = [v for v in vals if v not in used]
        if vals:
            return vals[int.from_bytes(_h(key, *ctx)[:8], "big") % len(vals)]
    raise RuntimeError("figure space exhausted")


def make_value(key, doc_id, rev, recipient_id, kind, arg, used):
    ctx = ("ht", doc_id, rev, recipient_id, kind, arg or "")
    tag = tag_for(key, doc_id, rev, recipient_id)
    if kind == "codename":
        return _pick(key, used, ctx, lambda n: f"{ADJ[n % 30]} {NOUN[(n >> 8) % 30]}")
    if kind == "name":
        return _pick(key, used, ctx, lambda n: f"{FIRST[n % 20]} {LAST[(n >> 8) % 20]}")
    if kind == "email":
        return f"proj-{tag}@{config.CANARY_DOMAIN}"
    if kind == "url":
        return f"{config.CANARY_BASE_URL}/c/{tag}"
    if kind == "figure":
        return _figure(key, ctx, arg or "1.0", used)
    raise ValueError(f"unknown honeytoken kind: {kind}")


def marker_keys(text):
    return sorted({(m.group(1), m.group(2) or "") for m in HT_RE.finditer(text)})


def apply(text, values):
    """values: {(kind,arg): value}"""
    return HT_RE.sub(lambda m: values[(m.group(1), m.group(2) or "")], text)


def scan(text, token_rows):
    """token_rows: [{recipient_id, kind, value}] -> list of hits."""
    hits = []
    for t in token_rows:
        v = t["value"]
        pat = r"(?<![\w.,])" + re.escape(v).replace(r"\ ", r"\s+") + r"(?![\w]|\.\d)"
        if re.search(pat, text, flags=re.I):
            hits.append({"recipient_id": t["recipient_id"], "kind": t["kind"], "value": v})
    return hits
