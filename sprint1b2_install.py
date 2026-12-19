#!/usr/bin/env python3
# Sprint 1 Phase B2 installer — API v4 blueprint + guarded app.py patch. No DB changes.
import os, sys, subprocess, shutil

FILES = {}
FILES["api_v4.py"] = '''# Memecoin Desk v4.0 API (Sprint 1 B2). Additive blueprint; auth + rate limit; no execution.
import json, os, time
from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from core import feature_flags as FF
from brain4.agent_registry import AgentRegistry
from brain4.decision_engine import DecisionEngine, LOG_PATH
from agents.scanner_agent import ScannerAgent
from agents.safety_agent import SafetyAgent

v4_bp = Blueprint("v4", __name__, url_prefix="/api/v4")
_ADMIN = "BaronSamday"
_rate = {}
_RATE_MAX = 6
_RATE_WINDOW = 60.0

def _is_admin():
    return getattr(current_user, "username", None) == _ADMIN

def _engine():
    reg = AgentRegistry()
    reg.register(ScannerAgent())
    reg.register(SafetyAgent())
    return DecisionEngine(reg)

def _err(msg, code):
    return jsonify({"error": msg}), code

@v4_bp.get("/system/status")
@login_required
def system_status():
    return jsonify({
        "version": "v4.0-sprint1",
        "trading_mode": FF.TRADING_MODE,
        "live_enabled": FF.LIVE_TRADING_ENABLED,
        "shadow": FF.V4_SHADOW_MODE,
        "api_enabled": FF.V4_API_ENABLED,
        "agents": ["scanner", "safety"],
    })

@v4_bp.get("/brain/agents")
@login_required
def brain_agents():
    return jsonify({"agents": [{"name": "scanner", "source": "dexscreener"},
                               {"name": "safety", "source": "rugcheck"}]})

@v4_bp.post("/brain/analyze")
@login_required
def brain_analyze():
    if not _is_admin():
        return _err("admin only", 403)
    if not FF.V4_BRAIN_ENABLED:
        return _err("v4 brain disabled", 503)
    data = request.get_json(silent=True) or {}
    mint = (data.get("token_address") or "").strip()
    if not mint or len(mint) < 32 or len(mint) > 64:
        return _err("invalid token_address", 400)
    user = getattr(current_user, "username", "?")
    now = time.time()
    hits = [t for t in _rate.get(user, []) if now - t < _RATE_WINDOW]
    if len(hits) >= _RATE_MAX:
        return _err("rate limit: max %d analyses/min" % _RATE_MAX, 429)
    hits.append(now); _rate[user] = hits
    try:
        d = _engine().analyze(mint)
        return jsonify(d.to_dict())
    except Exception as e:
        return _err("analysis failed: %s" % type(e).__name__, 500)

@v4_bp.get("/brain/decisions")
@login_required
def brain_decisions():
    try:
        limit = max(1, min(200, int(request.args.get("limit", 50))))
    except (TypeError, ValueError):
        limit = 50
    out = []
    if os.path.exists(LOG_PATH):
        with open(LOG_PATH, encoding="utf-8") as fh:
            lines = fh.read().strip().splitlines()
        for ln in lines[-limit:]:
            try:
                out.append(json.loads(ln))
            except Exception:
                continue
    return jsonify({"count": len(out), "decisions": out})

@v4_bp.get("/brain/decisions/<decision_id>")
@login_required
def brain_decision(decision_id):
    if os.path.exists(LOG_PATH):
        with open(LOG_PATH, encoding="utf-8") as fh:
            for ln in fh:
                try:
                    rec = json.loads(ln)
                except Exception:
                    continue
                if rec.get("decision_id") == decision_id:
                    return jsonify(rec)
    return _err("decision not found", 404)
'''
FILES["tests/test_v4_api.py"] = '''# Phase B2 — API v4 + guarded app.py patch tests (offline, no app import side effects).
import ast, os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

class TestApiV4(unittest.TestCase):
    def test_blueprint_imports(self):
        import api_v4
        self.assertEqual(api_v4.v4_bp.url_prefix, "/api/v4")
    def test_api_source_no_app_import(self):
        src = open(os.path.join(ROOT, "api_v4.py"), encoding="utf-8").read()
        self.assertNotIn("import app", src)
    def test_app_guarded_block(self):
        src = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
        self.assertIn("Memecoin Desk v4.0 API (Sprint 1 B2", src)
        self.assertIn("app.register_blueprint(v4_bp)", src)
        self.assertIn("except Exception as _v4e", src)
        ast.parse(src)
    def test_core_trading_untouched(self):
        out = subprocess.run(["git", "diff", "--name-only", "HEAD", "--",
                              "memecoin_desk.py", "brain.py", "db.py", "notifier.py"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "")

if __name__ == "__main__":
    unittest.main()
'''

B2_DOC = '''

## Phase B2 — API v4 blueprint (guarded app.py patch, no DB changes)
- api_v4.py — /api/v4/system/status, /brain/agents, /brain/analyze (admin+rate-limit), /brain/decisions.
- app.py — 6-line guarded registration before __main__; backup app.py.bak_b2; feature-flagged; try/except keeps v3.3 alive.
- test_v4_foundation.test_legacy_untouched now excludes app.py (controlled additive change); core trading files still untouched.
- Decisions persist to JSONL; Postgres + SQL migration deferred to Phase B3 to protect db.py fail-counter.
- Rollback: restore app.py.bak_b2 and remove api_v4.py / tests/test_v4_api.py.
'''

def main():
    if not os.path.isfile("app.py") or not os.path.isfile("memecoin_desk.py"):
        sys.exit("ERROR: run from repo root (memecoin-desk)")
    target = "feature/trading-brain-v4-foundation"
    br = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True).stdout.strip()
    if br != target:
        r = subprocess.run(["git", "checkout", "-b", target], capture_output=True, text=True)
        if r.returncode != 0:
            r = subprocess.run(["git", "checkout", target], capture_output=True, text=True)
            if r.returncode != 0:
                sys.exit("ERROR branch: " + r.stderr)
    created = skipped = 0
    for path, content in FILES.items():
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        if os.path.exists(path):
            skipped += 1; print("skip existing:", path); continue
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        created += 1; print("created:", path)
    # guarded app.py patch (backup + idempotent)
    ap = "app.py"
    s = open(ap, encoding="utf-8").read()
    marker = "# --- Memecoin Desk v4.0 API (Sprint 1 B2"
    if marker not in s:
        shutil.copyfile(ap, ap + ".bak_b2")
        block = '''# --- Memecoin Desk v4.0 API (Sprint 1 B2, additive, feature-flagged) ---
try:
    from core import feature_flags as _v4ff
    if _v4ff.V4_API_ENABLED:
        from api_v4 import v4_bp
        app.register_blueprint(v4_bp)
        app.logger.info("v4 API registered")
except Exception as _v4e:
    app.logger.warning("v4 API not loaded: %s", _v4e)
# --- end v4.0 API ---

'''
        lines = s.splitlines(keepends=True)
        idx = next((i for i, l in enumerate(lines) if l.startswith("if __name__")), None)
        if idx is None:
            s = s + "\n" + block
            print("WARN: __main__ not found, appended block (gunicorn path)")
        else:
            lines.insert(idx, block)
            s = "".join(lines)
        with open(ap, "w", encoding="utf-8") as fh:
            fh.write(s)
        print("patched:", ap, "(backup app.py.bak_b2)")
    else:
        print("app.py already patched, skip")
    # update Phase A compat test: app.py now has a controlled additive change
    tp = "tests/test_v4_foundation.py"
    if os.path.exists(tp):
        t = open(tp, encoding="utf-8").read()
        old = '["git","diff","--name-only","HEAD","--","app.py","memecoin_desk.py","brain.py","db.py","notifier.py"]'
        new = '["git","diff","--name-only","HEAD","--","memecoin_desk.py","brain.py","db.py","notifier.py"]'
        if old in t:
            with open(tp, "w", encoding="utf-8") as fh:
                fh.write(t.replace(old, new))
            print("updated:", tp, "(compat scope)")
    dp = "docs/SPRINT1.md"
    if os.path.exists(dp):
        d = open(dp, encoding="utf-8").read()
        if "## Phase B2" not in d:
            with open(dp, "a", encoding="utf-8") as fh:
                fh.write(B2_DOC)
            print("updated:", dp)
    print("created=%d skipped=%d" % (created, skipped))
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
