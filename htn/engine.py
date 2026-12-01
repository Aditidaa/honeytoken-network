"""Analysis pipeline: sentences -> candidates -> quality filter -> slot selection."""
from . import config
from .fingerprint import attach_anchors, build_template
from .quality import QualityGate
from .textutil import HT_RE, WORD_RE, split_sentences
from .variants import Candidate


def _gap_words(text, a, b):
    return len(WORD_RE.findall(text[a:b])) if b > a else 0


def can_add(text, chosen, c, markers):
    """Keep slots non-adjacent (>=2 words apart) and away from honeytokens, so
    every slot keeps usable context anchors."""
    for o in chosen:
        s, e = (o["start"], o["end"]) if isinstance(o, dict) else (o.start, o.end)
        if c.start < e and s < c.end:
            return False
        gap = _gap_words(text, e, c.start) if c.start >= e else _gap_words(text, c.end, s)
        if gap < 2:
            return False
    for ms, me in markers:
        if c.start < me and ms < c.end:
            return False
        gap = _gap_words(text, me, c.start) if c.start >= me else _gap_words(text, c.end, ms)
        if gap < 1:
            return False
    return True


def analyze(base_text, generator, gate=None, max_per_sentence=None):
    gate = gate or QualityGate()
    maxps = max_per_sentence or config.MAX_SLOTS_PER_SENTENCE
    markers = [(m.start(), m.end()) for m in HT_RE.finditer(base_text)]
    selected, spares = [], []
    sentences = split_sentences(base_text)
    for si, span in enumerate(sentences):
        cands = []
        for c in generator.candidates(base_text, span):
            c.sentence = si
            f = gate.filter(base_text, span, c)
            if f:
                cands.append(f)
        cands.sort(key=lambda c: (-len(c.options), c.start))
        # non-lexical layers are placed first so they are not crowded out by the (denser) lexical layer
        cands = [c for c in cands if c.layer != "lexical"] + [c for c in cands if c.layer == "lexical"]
        picked = {}
        for c in cands:
            quota = maxps if c.layer == "lexical" else config.LAYER_QUOTA.get(c.layer, 1)
            if picked.get(c.layer, 0) < quota and can_add(base_text, selected, c, markers):
                selected.append(c)
                picked[c.layer] = picked.get(c.layer, 0) + 1
            else:
                spares.append(c)
    slots = [{"id": i, "start": c.start, "end": c.end, "pool": c.options, "epoch": 0,
              "active": True, "sentence": c.sentence, "layer": c.layer} for i, c in enumerate(selected)]
    template = build_template(base_text, slots)
    attach_anchors(template, slots)
    spare_d = [{"start": c.start, "end": c.end, "pool": c.options, "sentence": c.sentence, "layer": c.layer}
               for c in spares]
    layer_counts = {}
    for sl in slots:
        layer_counts[sl["layer"]] = layer_counts.get(sl["layer"], 0) + 1
    stats = {"sentences": len(sentences), "slots": len(slots), "layers": layer_counts, "spares": len(spare_d),
             "variants_checked": gate.stats["checked"], "variants_rejected": gate.stats["rejected"]}
    return {"base_text": base_text, "template": template, "slots": slots,
            "spares": spare_d, "stats": stats}
