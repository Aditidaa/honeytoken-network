"""Quality control for variants: semantic preservation + naturalness.

Always-on heuristics; optional model-based checks if HTN_USE_MODELS=1 and
`sentence-transformers` / `transformers` are installed (not required).
"""
import os
import re
from .variants import Candidate


class QualityGate:
    def __init__(self, use_models=None):
        self.stats = {"checked": 0, "rejected": 0}
        self.embedder = self.lm = None
        if use_models is None:
            use_models = os.environ.get("HTN_USE_MODELS") == "1"
        if use_models:
            try:
                from sentence_transformers import SentenceTransformer
                self.embedder = SentenceTransformer("all-MiniLM-L6-v2")
            except Exception:
                self.embedder = None
            try:
                import torch
                from transformers import AutoModelForCausalLM, AutoTokenizer
                self._torch = torch
                self.tok = AutoTokenizer.from_pretrained("distilgpt2")
                self.lm = AutoModelForCausalLM.from_pretrained("distilgpt2").eval()
            except Exception:
                self.lm = None

    # ---- model based (optional) ----
    def _cos(self, a, b):
        e = self.embedder.encode([a, b], normalize_embeddings=True)
        return float(e[0] @ e[1])

    def _ppl(self, s):
        ids = self.tok(s, return_tensors="pt").input_ids
        with self._torch.no_grad():
            loss = self.lm(ids, labels=ids).loss
        return float(self._torch.exp(loss))

    # ---- checks ----
    @staticmethod
    def _repeats(s):
        return len(re.findall(r"\b(\w+)\s+\1\b", s, flags=re.I))

    def _ok(self, orig_sent, var_sent, alt, orig_span, allow_digits=False):
        if alt.lower() == orig_span.lower() or len(alt.split()) > 3:
            return False
        if not allow_digits and (re.search(r"\d", alt) or re.search(r"\d", orig_span)):
            return False
        if self._repeats(var_sent) > self._repeats(orig_sent):      # "the the"
            return False
        if self.embedder and self._cos(orig_sent, var_sent) < 0.93:
            return False
        if self.lm and self._ppl(var_sent) > 1.35 * self._ppl(orig_sent):
            return False
        return True

    def filter(self, text, span, cand: Candidate):
        a, b = span
        orig_sent = text[a:b]
        keep = [cand.options[0]]
        for alt in cand.options[1:]:
            self.stats["checked"] += 1
            var = text[a:cand.start] + alt + text[cand.end:b]
            if self._ok(orig_sent, var, alt, cand.options[0], allow_digits=(cand.layer == "morph")):
                keep.append(alt)
            else:
                self.stats["rejected"] += 1
        return Candidate(cand.start, cand.end, keep, cand.sentence, cand.layer) if len(keep) >= 2 else None
