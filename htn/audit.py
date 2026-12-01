"""Tamper-evident audit log: every row hashes its content + previous hash."""
import hashlib
import json

import threading

from .db import now

_subs = []
_sub_lock = threading.Lock()


def subscribe():
    """Live event feed (used by the dashboard's Server-Sent Events stream)."""
    import queue
    q = queue.Queue(maxsize=500)
    with _sub_lock:
        _subs.append(q)
    return q


def unsubscribe(q):
    with _sub_lock:
        if q in _subs:
            _subs.remove(q)


def _publish(evt):
    with _sub_lock:
        for q in list(_subs):
            try:
                q.put_nowait(evt)
            except Exception:
                pass


def log(db, event, payload):
    last = db.one("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1")
    prev = last["hash"] if last else "0" * 64
    body = json.dumps(payload, sort_keys=True, default=str)
    ts = now()
    h = hashlib.sha256(f"{prev}|{ts}|{event}|{body}".encode()).hexdigest()
    db.execute("INSERT INTO audit_log(ts,event,payload,prev_hash,hash) VALUES(?,?,?,?,?)",
               (ts, event, body, prev, h))
    _publish({"ts": ts, "event": event, "payload": json.loads(body), "hash": h})
    return h


def verify(db):
    prev = "0" * 64
    for row in db.query("SELECT * FROM audit_log ORDER BY id"):
        h = hashlib.sha256(f"{prev}|{row['ts']}|{row['event']}|{row['payload']}".encode()).hexdigest()
        if row["prev_hash"] != prev or row["hash"] != h:
            return {"valid": False, "broken_at": row["id"]}
        prev = h
    return {"valid": True, "head": prev}
