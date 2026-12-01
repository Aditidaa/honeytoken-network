"""Flask web app + REST API + live Server-Sent-Events feed.

    python run.py            ->  http://localhost:8000
"""
import json
import os
import secrets
import time
import re
from functools import wraps
from pathlib import Path

from flask import (Flask, Response, abort, jsonify, redirect, request, send_from_directory,
                   session, stream_with_context)
from werkzeug.security import check_password_hash, generate_password_hash

from . import audit, config, ingest, ocr
from .db import now
from .service import Service

STATIC = Path(__file__).parent / "static"
_GIF = bytes.fromhex("47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002024401003b")


def _admin_credentials():
    user = os.environ.get("HTN_ADMIN_USER", "admin")
    pw = os.environ.get("HTN_ADMIN_PASSWORD")
    if not pw:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        f = config.DATA_DIR / "admin_password.txt"
        if not f.exists():
            f.write_text(secrets.token_urlsafe(9))
            try:
                f.chmod(0o600)
            except OSError:
                pass
        pw = f.read_text().strip()
    return user, generate_password_hash(pw)


def create_app(service=None):
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
    svc = service or Service()
    app.svc = svc
    kf = config.DATA_DIR / "flask.key"
    if not kf.exists() and str(svc.db.path) != ":memory:":
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        kf.write_text(secrets.token_hex(32))
    app.secret_key = kf.read_text().strip() if kf.exists() else secrets.token_hex(32)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
    admin_user, admin_hash = _admin_credentials()

    def api(fn):
        @wraps(fn)
        def inner(*a, **k):
            if not session.get("user"):
                return jsonify(error="login required"), 401
            try:
                return fn(*a, **k)
            except KeyError as e:
                return jsonify(error=str(e).strip("'\"")), 404
            except ValueError as e:
                return jsonify(error=str(e)), 400
        return inner

    # ------------------------------------------------------------ pages / auth
    @app.get("/")
    def index():
        if not session.get("user"):
            return redirect("/login")
        return send_from_directory(STATIC, "index.html")

    @app.get("/login")
    def login_page():
        return send_from_directory(STATIC, "login.html")

    def _start_session(name):
        session.clear()
        session["user"] = name

    @app.post("/login")
    def login():
        d = request.get_json(silent=True) or request.form
        who, pw = str(d.get("username", "")).strip(), d.get("password", "")
        row = svc.db.one("SELECT * FROM users WHERE username=? OR email=?", (who, who))
        ok = (row and check_password_hash(row["pw_hash"], pw)) or \
             (who == admin_user and check_password_hash(admin_hash, pw))
        if ok:
            _start_session(row["username"] if row else admin_user)
            audit.log(svc.db, "login", {"user": session["user"], "ip": request.remote_addr})
            return jsonify(ok=True, user=session["user"])
        time.sleep(0.4)
        audit.log(svc.db, "login_failed", {"user": who[:40], "ip": request.remote_addr})
        return jsonify(error="Wrong username or password. Check both and try again."), 401

    @app.post("/signup")
    def signup():
        d = request.get_json(silent=True) or request.form
        name, email, pw = str(d.get("username", "")).strip(), str(d.get("email", "")).strip(), d.get("password", "")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", name):
            return jsonify(error="Username needs 3 to 30 letters, numbers, dots, dashes or underscores.", field="username"), 400
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", email):
            return jsonify(error="Enter a valid email address.", field="email"), 400
        if len(pw) < 8 or pw.lower() in ("password", "12345678", "password1"):
            return jsonify(error="Password needs at least 8 characters and can't be a common one.", field="password"), 400
        if name.lower() == admin_user.lower() or svc.db.one("SELECT 1 x FROM users WHERE username=?", (name,)):
            return jsonify(error="That username is taken. Try another.", field="username"), 409
        if svc.db.one("SELECT 1 x FROM users WHERE email=?", (email,)):
            return jsonify(error="An account with that email already exists. Sign in instead.", field="email"), 409
        svc.db.execute("INSERT INTO users(username,email,pw_hash,created) VALUES(?,?,?,?)",
                       (name, email, generate_password_hash(pw), now()))
        _start_session(name)
        audit.log(svc.db, "account_created", {"user": name, "ip": request.remote_addr})
        return jsonify(ok=True, user=name)

    @app.get("/api/me")
    def me():
        return jsonify(user=session.get("user")) if session.get("user") else (jsonify(error="login required"), 401)

    @app.post("/logout")
    def logout():
        session.clear()
        return jsonify(ok=True)

    @app.get("/static/<path:name>")
    def static_files(name):
        return send_from_directory(STATIC, name)

    # ------------------------------------------------------------ documents / recipients
    @app.post("/api/documents")
    @api
    def add_document():
        if request.files.get("file"):
            f = request.files["file"]
            text = ingest.extract_text(f.filename, f.read())
            name = request.form.get("name") or f.filename
        else:
            d = request.get_json(force=True)
            text, name = d.get("text", ""), d.get("name", "Untitled")
        if not text.strip():
            raise ValueError("empty document")
        return jsonify(svc.add_document(name, text))

    @app.get("/api/documents")
    @api
    def documents():
        return jsonify(svc.list_documents())

    @app.get("/api/documents/<int:doc_id>/preview")
    @api
    def doc_preview(doc_id):
        rev_no, rev = svc.get_rev(doc_id)
        return jsonify(rev=rev_no, base_text=rev["base_text"], stats=rev["stats"],
                       slots=[{"id": s["id"], "start": s["start"], "end": s["end"],
                               "pool": s["pool"], "epoch": s["epoch"], "active": s.get("active", True)}
                              for s in rev["slots"]])

    @app.post("/api/recipients")
    @api
    def add_recipient():
        d = request.get_json(force=True)
        if not str(d.get("name", "")).strip():
            raise ValueError("name required")
        return jsonify(svc.add_recipient(d["name"].strip(), d.get("email", "")))

    @app.get("/api/recipients")
    @api
    def recipients():
        return jsonify(svc.list_recipients())

    @app.post("/api/documents/<int:doc_id>/distribute")
    @api
    def distribute(doc_id):
        d = request.get_json(silent=True) or {}
        out = svc.distribute(doc_id, d.get("recipient_ids"), d.get("rev"))
        return jsonify(doc_id=doc_id, rev=out["rev"], recipients=sorted(out["versions"]))

    @app.get("/api/documents/<int:doc_id>/versions/<int:rid>")
    @api
    def version(doc_id, rid):
        t = svc.get_version(doc_id, rid, request.args.get("rev", type=int))
        if t is None:
            raise KeyError("version not issued")
        return jsonify(doc_id=doc_id, recipient_id=rid, text=t)

    @app.get("/api/documents/<int:doc_id>/download/<int:rid>")
    @api
    def download(doc_id, rid):
        t = svc.get_version(doc_id, rid)
        if t is None:
            raise KeyError("version not issued")
        return Response(t, mimetype="text/plain",
                        headers={"Content-Disposition": f"attachment; filename=doc{doc_id}_recipient{rid}.txt"})

    @app.get("/api/documents/<int:doc_id>/compare")
    @api
    def compare(doc_id):
        return jsonify(svc.compare(doc_id, request.args.get("a", type=int), request.args.get("b", type=int)))

    # ------------------------------------------------------------ tracing
    @app.post("/api/trace")
    @api
    def trace():
        d = request.get_json(force=True)
        return jsonify(svc.trace(d.get("text", ""), d.get("doc_id"), persist=bool(d.get("persist", True))))

    @app.post("/api/trace/image")
    @api
    def trace_image():
        f = request.files.get("file")
        if not f:
            raise ValueError("image required")
        try:
            text = ocr.image_to_text(f.read())
        except RuntimeError as e:
            return jsonify(error=str(e)), 501
        res = svc.trace(text, request.form.get("doc_id", type=int))
        res["ocr_text"] = text
        return jsonify(res)

    @app.post("/api/simulate/leak")
    @api
    def simulate_leak():
        d = request.get_json(force=True)
        return jsonify(svc.simulate_leak(d["doc_id"], d["recipient_id"], int(d.get("sentences", 12)),
                                         d.get("mode", "retype")))

    @app.post("/api/documents/<int:doc_id>/mutate")
    @api
    def mutate(doc_id):
        d = request.get_json(force=True)
        return jsonify(svc.mutate(doc_id, d["leak_id"], d.get("suspect_ids")))

    @app.get("/api/leaks")
    @api
    def leaks():
        rows = svc.db.query("SELECT id,ts,doc_id,rev FROM leaks ORDER BY id DESC LIMIT 50")
        for r in rows:
            res = json.loads(svc.db.one("SELECT result FROM leaks WHERE id=?", (r["id"],))["result"])
            r["verdict"] = res.get("verdict")
            r["accused"] = [a["name"] for a in res.get("accused", [])]
        return jsonify(rows)

    @app.get("/api/leaks/<int:leak_id>/report")
    @api
    def report(leak_id):
        return Response(svc.evidence_report(leak_id), mimetype="text/html")

    # ------------------------------------------------------------ honeytokens / canary
    @app.get("/c/<tag>")
    def canary(tag):                       # public on purpose: this is the trap
        svc.record_canary_hit(tag, request.remote_addr or "", request.headers.get("User-Agent", ""))
        return Response(_GIF, mimetype="image/gif", headers={"Cache-Control": "no-store"})

    @app.get("/api/canary-hits")
    @api
    def canary_hits():
        return jsonify(svc.canary_hits())

    @app.get("/api/honeytokens")
    @api
    def honeytokens():
        rows = svc.db.query("SELECT h.doc_id,h.rev,h.kind,h.value,h.tag,r.name FROM honeytokens h "
                            "JOIN recipients r ON r.id=h.recipient_id ORDER BY h.id DESC LIMIT 200")
        for r in rows:
            r["canary_link"] = f"{config.CANARY_BASE_URL}/c/{r['tag']}"
        return jsonify(rows)

    # ------------------------------------------------------------ human study (participant pages are public)
    @app.get("/study")
    def study_page():
        return send_from_directory(STATIC, "study.html")

    @app.get("/api/study/item")
    def study_item():
        try:
            return jsonify(svc.study_item(request.args.get("doc_id", type=int)))
        except ValueError as e:
            return jsonify(error=str(e)), 400

    @app.post("/api/study/answer")
    def study_answer():
        try:
            return jsonify(svc.study_answer(request.get_json(force=True)))
        except (ValueError, KeyError) as e:
            return jsonify(error=str(e)), 400

    @app.get("/api/study/results")
    @api
    def study_results():
        return jsonify(svc.study_results())

    @app.post("/api/demo/seed")
    @api
    def demo_seed():
        """One click: sample business plan + 6 recipients + unique copies issued."""
        d = request.get_json(silent=True) or {}
        sample = Path(__file__).resolve().parent.parent / "data" / "sample_business_plan.txt"
        doc = svc.add_document("Sample business plan", sample.read_text())
        existing = {r["name"] for r in svc.list_recipients()}
        for n in d.get("names") or ["Asha Rao", "Bilal Khan", "Chen Wei", "Dev Patel", "Esha Nair", "Farid Ali"]:
            if n not in existing:
                svc.add_recipient(n, n.split()[0].lower() + "@corp.test")
        out = svc.distribute(doc["doc_id"])
        return jsonify(doc_id=doc["doc_id"], slots=doc["slots"], recipients=sorted(out["versions"]))

    # ------------------------------------------------------------ dashboard / live
    @app.get("/api/stats")
    @api
    def stats():
        return jsonify(svc.stats())

    @app.get("/api/events")
    @api
    def events():
        return jsonify(svc.recent_events(int(request.args.get("limit", 40))))

    @app.get("/api/results")
    @api
    def results():
        """Measured experiment results (docs/results.csv) for the Technology page."""
        import csv
        f = Path(__file__).resolve().parent.parent / "docs" / "results.csv"
        if not f.exists():
            return jsonify([])
        with f.open(newline="") as fh:
            return jsonify(list(csv.DictReader(fh)))

    @app.get("/api/audit/verify")
    @api
    def audit_verify():
        return jsonify(audit.verify(svc.db))

    @app.get("/api/stream")
    def stream():
        if not session.get("user"):
            abort(401)
        q = audit.subscribe()

        @stream_with_context
        def gen():
            try:
                yield "retry: 2000\n\n"
                while True:
                    try:
                        evt = q.get(timeout=15)
                        yield f"data: {json.dumps(evt, default=str)}\n\n"
                    except Exception:
                        yield ": keep-alive\n\n"
            finally:
                audit.unsubscribe(q)
        return Response(gen(), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return app
