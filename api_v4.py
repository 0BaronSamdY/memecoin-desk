# Memecoin Desk v4.0 API (Sprint 1 B2). Additive blueprint; auth + rate limit; no execution.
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
