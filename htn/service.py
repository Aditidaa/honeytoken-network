"""Orchestration layer used by the API, CLI, demo and tests."""
import hashlib
import json

from . import audit, config, honeytokens, matcher
from .db import Database, now
from .engine import analyze
from .fingerprint import min_slots_needed, render
from .mutation import mutate_revision
from .quality import QualityGate
from .report import evidence_html
from .textutil import HT_RE
from .variants import default_generator


ISSUED = ("(SELECT doc_id,rev,recipient_id FROM issued UNION "
          "SELECT doc_id,rev,recipient_id FROM versions)")      # versions = legacy / HTN_STORE_COPIES rows


class Service:
    def __init__(self, db_path=None, key=None, generator=None):
        db_path = db_path or config.DB_PATH
        if str(db_path) != ":memory:":
            config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.db = Database(db_path)
        self.key = key or config.load_secret_key()
        self.generator = generator or default_generator()

    # ------------------------------------------------------------ documents
    def add_document(self, name, text):
        rev = analyze(text, self.generator, QualityGate())
        doc_id = self.db.execute("INSERT INTO documents(name,created) VALUES(?,?)", (name, now())).lastrowid
        self._save_rev(doc_id, 1, rev)
        audit.log(self.db, "document_added", {"doc_id": doc_id, "name": name, **rev["stats"]})
        return {"doc_id": doc_id, "rev": 1, **rev["stats"],
                "min_slots_for_50_recipients": min_slots_needed(50)}

    def _save_rev(self, doc_id, rev_no, rev):
        self.db.execute("INSERT INTO revisions VALUES(?,?,?,?)", (doc_id, rev_no, Database.dumps(rev), now()))

    def get_rev(self, doc_id, rev=None):
        row = (self.db.one("SELECT * FROM revisions WHERE doc_id=? AND rev=?", (doc_id, rev)) if rev else
               self.db.one("SELECT * FROM revisions WHERE doc_id=? ORDER BY rev DESC LIMIT 1", (doc_id,)))
        if not row:
            raise KeyError("document/revision not found")
        return row["rev"], json.loads(row["data"])

    def list_documents(self):
        return self.db.query("SELECT d.*, (SELECT MAX(rev) FROM revisions r WHERE r.doc_id=d.id) AS latest_rev "
                             "FROM documents d ORDER BY id")

    # ------------------------------------------------------------ recipients
    def add_recipient(self, name, email=""):
        rid = self.db.execute("INSERT INTO recipients(name,email,created) VALUES(?,?,?)",
                              (name, email, now())).lastrowid
        audit.log(self.db, "recipient_added", {"id": rid, "name": name})
        return {"id": rid, "name": name, "email": email}

    def list_recipients(self):
        return self.db.query("SELECT * FROM recipients ORDER BY id")

    # ------------------------------------------------------------ distribution
    def _honeytokens_for(self, doc_id, rev_no, rid, text):
        existing = {(r["kind"]): r for r in self.db.query(
            "SELECT * FROM honeytokens WHERE doc_id=? AND rev=? AND recipient_id=?", (doc_id, rev_no, rid))}
        values = {}
        for kind, arg in honeytokens.marker_keys(text):
            label = f"{kind}={arg}" if arg else kind
            if label in existing:
                values[(kind, arg)] = existing[label]["value"]
                continue
            used = {r["value"] for r in self.db.query(
                "SELECT value FROM honeytokens WHERE doc_id=? AND rev=? AND kind=?", (doc_id, rev_no, label))}
            v = honeytokens.make_value(self.key, doc_id, rev_no, rid, kind, arg, used)
            self.db.execute("INSERT INTO honeytokens(doc_id,rev,recipient_id,kind,value,tag) VALUES(?,?,?,?,?,?)",
                            (doc_id, rev_no, rid, label, v, honeytokens.tag_for(self.key, doc_id, rev_no, rid)))
            values[(kind, arg)] = v
        return values

    def _copy_text(self, doc_id, rev_no, rev, rid):
        """A recipient's copy is a pure function of (key, doc, revision, recipient): recomputed, not looked up."""
        text = render(rev["template"], rev["slots"], self.key, doc_id, rid)
        if HT_RE.search(text):
            text = honeytokens.apply(text, self._honeytokens_for(doc_id, rev_no, rid, text))
        return text

    def distribute(self, doc_id, recipient_ids=None, rev_no=None):
        """Issue a revision.  Only the fact *that* a recipient holds a revision is recorded (table `issued`);
        the wording each recipient received is NOT stored unless HTN_STORE_COPIES=1."""
        rev_no, rev = self.get_rev(doc_id, rev_no)
        rs = [r for r in self.list_recipients() if r["status"] == "active"
              and (recipient_ids is None or r["id"] in recipient_ids)]
        out = {}
        for r in rs:
            row = self.db.one("SELECT text FROM versions WHERE doc_id=? AND rev=? AND recipient_id=?",
                              (doc_id, rev_no, r["id"]))
            text = row["text"] if row else self._copy_text(doc_id, rev_no, rev, r["id"])
            if config.STORE_COPIES and not row:
                self.db.execute("INSERT INTO versions VALUES(?,?,?,?,?)", (doc_id, rev_no, r["id"], text, now()))
            self.db.execute("INSERT OR IGNORE INTO issued VALUES(?,?,?,?)", (doc_id, rev_no, r["id"], now()))
            out[r["id"]] = text
        audit.log(self.db, "distributed", {"doc_id": doc_id, "rev": rev_no, "recipients": sorted(out)})
        return {"doc_id": doc_id, "rev": rev_no, "versions": out}

    def get_version(self, doc_id, recipient_id, rev_no=None):
        if rev_no is None:
            row = self.db.one(f"SELECT MAX(rev) m FROM {ISSUED} WHERE doc_id=? AND recipient_id=?",
                              (doc_id, recipient_id))
            rev_no = row["m"] if row else None
            if rev_no is None:
                return None
        elif not self.db.one(f"SELECT 1 x FROM {ISSUED} WHERE doc_id=? AND rev=? AND recipient_id=?",
                             (doc_id, rev_no, recipient_id)):
            return None
        stored = self.db.one("SELECT text FROM versions WHERE doc_id=? AND rev=? AND recipient_id=?",
                             (doc_id, rev_no, recipient_id))
        if stored:
            return stored["text"]
        _, rev = self.get_rev(doc_id, rev_no)
        return self._copy_text(doc_id, rev_no, rev, recipient_id)

    # ------------------------------------------------------------ tracing
    def trace(self, leaked_text, doc_id=None, persist=True):
        docs = [doc_id] if doc_id else [d["id"] for d in self.list_documents()]
        names = {r["id"]: r["name"] for r in self.list_recipients()}
        best = None
        for d in docs:
            for rrow in self.db.query("SELECT rev FROM revisions WHERE doc_id=?", (d,)):
                _, rev = self.get_rev(d, rrow["rev"])
                holders = [{"id": v["recipient_id"], "name": names.get(v["recipient_id"])}
                           for v in self.db.query(f"SELECT recipient_id FROM {ISSUED} WHERE doc_id=? AND rev=?",
                                                  (d, rrow["rev"]))]
                if not holders:
                    continue
                obs = matcher.observe(leaked_text, rev["slots"])
                res = matcher.score_layered(self.key, d, rev["slots"], obs, holders)
                res.update(doc_id=d, rev=rrow["rev"], n_slots_total=len(rev["slots"]),
                           n_tampered=sum(1 for s in obs.values() if s[0] == "tampered"),
                           _tampered_ids=[i for i, s in obs.items() if s[0] == "tampered"],
                           _burned_ids=[i for i, s in obs.items() if s[0] == "bit"])
                top = res["ranking"][0]["z"] if res["ranking"] else -9
                key = (res["n_observed"] >= config.MIN_OBSERVED, top, res["n_observed"])
                if best is None or key > best[0]:
                    best = (key, res)
        if best is None:
            res = {"doc_id": doc_id, "rev": None, "n_observed": 0, "ranking": [], "accused": [], "likely": [],
                   "n_slots_total": 0, "n_tampered": 0, "_tampered_ids": [], "_burned_ids": []}
        else:
            res = best[1]
        # honeytoken layer
        tok_rows = self.db.query("SELECT * FROM honeytokens" + (" WHERE doc_id=?" if doc_id else ""),
                                 (doc_id,) if doc_id else ())
        hits = honeytokens.scan(leaked_text, tok_rows)
        for h in hits:
            h["name"] = names.get(h["recipient_id"])
        res["honeytoken_hits"] = hits
        res.setdefault("likely", [])
        res["verdict"] = ("accused" if res["accused"] or hits else
                          "likely" if res["likely"] else "inconclusive")
        public = {k: v for k, v in res.items() if not k.startswith("_")}
        public["observed_slot_ids"] = res["_burned_ids"]
        if not persist:                     # live preview: nothing is written
            public["leak_id"] = None
            return public
        for sid in res["_tampered_ids"]:
            self.db.execute("INSERT INTO slot_stats VALUES(?,?,1) ON CONFLICT(doc_id,slot_id) "
                            "DO UPDATE SET tamper_count=tamper_count+1", (res["doc_id"], sid))
        sha = hashlib.sha256(leaked_text.encode()).hexdigest()
        leak_id = self.db.execute("INSERT INTO leaks(ts,doc_id,rev,text_sha256,result) VALUES(?,?,?,?,?)",
                                  (now(), res["doc_id"], res["rev"], sha, json.dumps(public, default=str))).lastrowid
        audit.log(self.db, "leak_traced", {"leak_id": leak_id, "verdict": res["verdict"],
                                            "accused": [a["recipient_id"] for a in res["accused"]],
                                            "names": [a["name"] for a in res["accused"]]})
        public["leak_id"] = leak_id
        return public

    # ------------------------------------------------------------ self-mutation
    def mutate(self, doc_id, leak_id, suspect_ids=None):
        """Re-key the document after a leak and re-issue to non-suspect recipients."""
        leak = self.db.one("SELECT * FROM leaks WHERE id=?", (leak_id,))
        if not leak:
            raise KeyError("leak not found")
        result = json.loads(leak["result"])
        rev_no, rev = self.get_rev(doc_id, leak["rev"])
        burned = set(result.get("observed_slot_ids", []))
        stats = {r["slot_id"]: r["tamper_count"] for r in
                 self.db.query("SELECT * FROM slot_stats WHERE doc_id=?", (doc_id,))}
        new_rev, changes = mutate_revision(rev, burned, stats, result.get("compromised_layers", []))
        latest, _ = self.get_rev(doc_id)
        new_no = latest + 1
        self._save_rev(doc_id, new_no, new_rev)
        if suspect_ids is None:
            suspect_ids = [a["recipient_id"] for a in result.get("accused", [])] + \
                          [h["recipient_id"] for h in result.get("honeytoken_hits", [])]
        for rid in set(suspect_ids):
            self.db.execute("UPDATE recipients SET status='suspect' WHERE id=?", (rid,))
        issued = self.distribute(doc_id, None, new_no)
        audit.log(self.db, "mutated", {"doc_id": doc_id, "from_rev": rev_no, "to_rev": new_no,
                                       "suspects": sorted(set(suspect_ids)), **{k: v for k, v in changes.items()}})
        return {"doc_id": doc_id, "new_rev": new_no, "changes": changes,
                "suspects_flagged": sorted(set(suspect_ids)), "reissued_to": sorted(issued["versions"])}

    # ------------------------------------------------------------ evidence
    def evidence_report(self, leak_id):
        leak = self.db.one("SELECT * FROM leaks WHERE id=?", (leak_id,))
        if not leak:
            raise KeyError("leak not found")
        head = audit.verify(self.db).get("head", "n/a")
        return evidence_html(leak, json.loads(leak["result"]), head)

    def record_canary_hit(self, tag, ip="", ua=""):
        self.db.execute("INSERT INTO canary_hits(tag,ts,ip,user_agent) VALUES(?,?,?,?)", (tag, now(), ip, ua))
        row = self.db.one("SELECT recipient_id, doc_id FROM honeytokens WHERE tag=? LIMIT 1", (tag,))
        audit.log(self.db, "canary_hit", {"tag": tag, "ip": ip, "recipient_id": row and row["recipient_id"]})
        return row

    def canary_hits(self):
        return self.db.query("SELECT c.*, h.recipient_id, h.doc_id FROM canary_hits c "
                             "LEFT JOIN (SELECT DISTINCT tag, recipient_id, doc_id FROM honeytokens) h "
                             "ON h.tag=c.tag ORDER BY c.id DESC")

    # ------------------------------------------------------------ dashboard helpers
    def stats(self):
        q = lambda sql: self.db.one(sql)["n"]
        return {"documents": q("SELECT COUNT(*) n FROM documents"),
                "recipients": q("SELECT COUNT(*) n FROM recipients"),
                "suspects": q("SELECT COUNT(*) n FROM recipients WHERE status='suspect'"),
                "copies": q(f"SELECT COUNT(*) n FROM {ISSUED}"),
                "leaks": q("SELECT COUNT(*) n FROM leaks"),
                "canary_hits": q("SELECT COUNT(*) n FROM canary_hits"),
                "audit_events": q("SELECT COUNT(*) n FROM audit_log"),
                "audit": audit.verify(self.db)}

    def recent_events(self, limit=40):
        rows = self.db.query("SELECT ts,event,payload,hash FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))
        return [{"ts": r["ts"], "event": r["event"], "payload": json.loads(r["payload"]),
                 "hash": r["hash"]} for r in reversed(rows)]

    def compare(self, doc_id, a, b, rev=None):
        """Word-level diff of two recipients' copies (what makes them unique)."""
        import difflib
        ta, tb = self.get_version(doc_id, a, rev), self.get_version(doc_id, b, rev)
        if ta is None or tb is None:
            raise KeyError("version not issued")
        wa, wb = ta.split(), tb.split()
        sm = difflib.SequenceMatcher(None, wa, wb, autojunk=False)
        sa, sb, n = [], [], 0
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            same = tag == "equal"
            n += 0 if same else 1
            sa.append({"t": " ".join(wa[i1:i2]), "d": not same})
            sb.append({"t": " ".join(wb[j1:j2]), "d": not same})
        return {"a": [x for x in sa if x["t"]], "b": [x for x in sb if x["t"]], "differences": n}

    def simulate_leak(self, doc_id, recipient_id, sentences=12, mode="retype", start=None, seed=None):
        """Demo helper: build a realistic leak from one recipient's copy, then trace it (persisted)."""
        import random
        import re
        from .textutil import split_sentences
        text = self.get_version(doc_id, recipient_id)
        if text is None:
            raise KeyError("version not issued")
        sp = split_sentences(text)
        rnd = random.Random(seed)
        k = max(1, min(sentences, len(sp)))
        i0 = start if start is not None else rnd.randint(0, len(sp) - k)
        leak = text[sp[i0][0]:sp[i0 + k - 1][1]]
        if mode == "retype":          # lower-case, no punctuation, collapsed whitespace
            leak = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", leak)).lower()
        elif mode == "ocr_noise":     # ~1% character errors like a screenshot OCR
            chars = list(leak)
            for _ in range(max(1, len(chars) // 100)):
                j = rnd.randrange(len(chars))
                if chars[j].isalpha():
                    chars[j] = rnd.choice("aeiourstnl")
            leak = "".join(chars)
        res = self.trace(leak, doc_id)
        res["simulated"] = {"true_recipient": recipient_id, "mode": mode, "sentences": k, "leak_text": leak}
        return res

    # ------------------------------------------------------------ human naturalness study
    def study_item(self, doc_id=None, seed=None):
        """Two different recipients' copies of the same passage (>=2 differing sentences), order randomised."""
        import random
        from .textutil import split_sentences
        rnd = random.Random(seed)
        docs = [doc_id] if doc_id else [d["id"] for d in self.list_documents()]
        for _ in range(60):
            d = rnd.choice(docs) if docs else None
            rids = [v["recipient_id"] for v in self.db.query(
                f"SELECT recipient_id FROM {ISSUED} WHERE doc_id=? GROUP BY recipient_id", (d,))] if d else []
            if len(rids) < 2:
                continue
            a, b = rnd.sample(rids, 2)
            ta, tb = self.get_version(d, a), self.get_version(d, b)
            sa, sb = split_sentences(ta), split_sentences(tb)
            if len(sa) != len(sb) or len(sa) < 5:
                continue
            i = rnd.randint(0, len(sa) - 5)
            pa = " ".join(ta[x:y] for x, y in sa[i:i + 5])
            pb = " ".join(tb[x:y] for x, y in sb[i:i + 5])
            if sum(1 for k in range(i, i + 5) if ta[sa[k][0]:sa[k][1]] != tb[sb[k][0]:sb[k][1]]) < 2:
                continue
            first = rnd.choice(["a", "b"])
            one, two = (pa, pb) if first == "a" else (pb, pa)
            return {"doc_id": d, "copy_a": a, "copy_b": b, "first_shown": first, "passage_1": one, "passage_2": two}
        raise ValueError("need a document issued to at least two recipients")

    def study_answer(self, d):
        if d.get("natural") not in ("1", "2", "same"):
            raise ValueError("choose which passage reads more naturally")
        self.db.execute("INSERT INTO study_responses(ts,participant,doc_id,copy_a,copy_b,first_shown,natural,"
                        "meaning_differs,odd_words) VALUES(?,?,?,?,?,?,?,?,?)",
                        (now(), str(d.get("participant", ""))[:60], d["doc_id"], d["copy_a"], d["copy_b"],
                         d["first_shown"], d["natural"], 1 if d.get("meaning_differs") else 0,
                         str(d.get("odd_words", ""))[:300]))
        return {"ok": True}

    def study_results(self):
        from math import comb
        rows = self.db.query("SELECT * FROM study_responses")
        n = len(rows)
        picks_a = picks_b = same = 0
        for r in rows:
            if r["natural"] == "same":
                same += 1
                continue
            chose_first = r["natural"] == "1"
            chose_a = chose_first == (r["first_shown"] == "a")
            picks_a += chose_a
            picks_b += not chose_a
        k, m = picks_a, picks_a + picks_b
        p = None
        if m:
            pr = sum(comb(m, i) for i in range(m + 1) if comb(m, i) <= comb(m, k)) / 2 ** m
            p = round(min(1.0, pr), 4)
        odd = [r["odd_words"] for r in rows if r["odd_words"].strip()]
        return {"responses": n, "participants": len({r["participant"] for r in rows}),
                "no_difference": same, "decisive": m, "chose_copy_a": picks_a, "chose_copy_b": picks_b,
                "binomial_p_two_sided": p, "meaning_differs": sum(r["meaning_differs"] for r in rows),
                "meaning_differs_pct": round(100 * sum(r["meaning_differs"] for r in rows) / n, 1) if n else None,
                "odd_words": odd[-30:]}
