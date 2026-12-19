# Memecoin Desk v4.0 API (Sprint 2). Additive blueprint; auth + rate limit; no execution.
import json, os, time
from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from core import feature_flags as FF
from brain4 import runtime
from brain4.decision_engine import LOG_PATH

v4_bp = Blueprint("v4", __name__, url_prefix="/api/v4")
_ADMIN = "BaronSamday"
_rate = {}
_RATE_MAX = 6
_RATE_WINDOW = 60.0
_engine = None

def _get_engine():
    global _engine
    if _engine is None:
        _engine = runtime.build_engine()
    return _engine

def _is_admin():
    return getattr(current_user, "username", None) == _ADMIN

def _err(msg, code):
    return jsonify({"error": msg}), code

@v4_bp.get("/system/status")
@login_required
def system_status():
    return jsonify({
        "version": "v4.0-sprint2",
        "trading_mode": FF.TRADING_MODE,
        "live_enabled": FF.LIVE_TRADING_ENABLED,
        "shadow": FF.V4_SHADOW_MODE,
        "api_enabled": FF.V4_API_ENABLED,
        "agents": runtime.agent_names(),
    })

@v4_bp.get("/brain/agents")
@login_required
def brain_agents():
    return jsonify({"agents": [{"name": n} for n in runtime.agent_names()]})

@v4_bp.post("/brain/analyze")
@login_required
def brain_analyze():
    if not _is_admin():
        return _err("admin only", 403)
    from flask import session as _sess
    _tok = request.headers.get("X-V4-CSRF", "")
    if not _tok or _tok != _sess.get("v4_csrf"):
        return _err("csrf token missing or invalid", 403)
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
        d = _get_engine().analyze(mint)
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


@v4_bp.after_request
def _sec_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


@v4_bp.get("/csrf-token")
@login_required
def csrf_token():
    import secrets as _s
    from flask import session as _sess
    if "v4_csrf" not in _sess:
        _sess["v4_csrf"] = _s.token_hex(16)
    return jsonify({"csrf_token": _sess["v4_csrf"]})
