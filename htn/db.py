import json
import sqlite3
import threading
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS revisions(doc_id INT, rev INT, data TEXT, created TEXT, PRIMARY KEY(doc_id, rev));
CREATE TABLE IF NOT EXISTS recipients(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, email TEXT,
    status TEXT DEFAULT 'active', created TEXT);
CREATE TABLE IF NOT EXISTS versions(doc_id INT, rev INT, recipient_id INT, text TEXT, created TEXT,
    PRIMARY KEY(doc_id, rev, recipient_id));
CREATE TABLE IF NOT EXISTS issued(doc_id INT, rev INT, recipient_id INT, created TEXT,
    PRIMARY KEY(doc_id, rev, recipient_id));
CREATE TABLE IF NOT EXISTS honeytokens(id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id INT, rev INT,
    recipient_id INT, kind TEXT, value TEXT, tag TEXT);
CREATE TABLE IF NOT EXISTS canary_hits(id INTEGER PRIMARY KEY AUTOINCREMENT, tag TEXT, ts TEXT,
    ip TEXT, user_agent TEXT);
CREATE TABLE IF NOT EXISTS leaks(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, doc_id INT, rev INT,
    text_sha256 TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS slot_stats(doc_id INT, slot_id INT, tamper_count INT DEFAULT 0,
    PRIMARY KEY(doc_id, slot_id));
CREATE TABLE IF NOT EXISTS study_responses(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, participant TEXT,
    doc_id INT, copy_a INT, copy_b INT, first_shown TEXT, natural TEXT, meaning_differs INT, odd_words TEXT);
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE COLLATE NOCASE,
    email TEXT UNIQUE COLLATE NOCASE, pw_hash TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, event TEXT,
    payload TEXT, prev_hash TEXT, hash TEXT);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path):
        self.path = str(path)
        self.lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            self.conn.executescript(SCHEMA)
            self.conn.commit()

    def execute(self, sql, args=()):
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur

    def query(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        rows = self.query(sql, args)
        return rows[0] if rows else None

    @staticmethod
    def dumps(o):
        return json.dumps(o, separators=(",", ":"))
