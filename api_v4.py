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
        "version": "v4.0-sprint5",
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


_SCAN_COOLDOWN = 20.0
_scan_last = 0.0

def _require_csrf():
    from flask import session as _sess
    tok = request.headers.get("X-V4-CSRF", "")
    if not tok or tok != _sess.get("v4_csrf"):
        return _err("csrf token missing or invalid", 403)
    return None

@v4_bp.get("/scanner/tokens")
@login_required
def scanner_tokens():
    if os.path.exists("scanner_last.json"):
        try:
            with open("scanner_last.json", encoding="utf-8") as fh:
                return jsonify(json.load(fh))
        except Exception:
            pass
    return jsonify({"generated_at": None, "results": []})

@v4_bp.post("/scanner/run")
@login_required
def scanner_run():
    if not _is_admin():
        return _err("admin only", 403)
    e = _require_csrf()
    if e:
        return e
    global _scan_last
    now = time.time()
    if now - _scan_last < _SCAN_COOLDOWN:
        return _err("scanner cooldown", 429)
    _scan_last = now
    data = request.get_json(silent=True) or {}
    limit = max(1, min(10, int(data.get("limit", 5))))
    minopp = float(data.get("min", 0))
    from brain4 import smart_scanner
    results = smart_scanner.scan(limit=limit, min_opportunity=minopp, pause=smart_scanner.SCAN_PAUSE)
    ranked = smart_scanner.rank(results, minopp)
    payload = {"generated_at": now, "results": [d.to_dict() for d in ranked]}
    with open("scanner_last.json", "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, default=str)
    return jsonify(payload)

@v4_bp.get("/learning/report")
@login_required
def learning_report():
    if os.path.exists("learning_report.json"):
        try:
            with open("learning_report.json", encoding="utf-8") as fh:
                return jsonify(json.load(fh))
        except Exception:
            pass
    return jsonify({"summary": None, "evaluations": [], "agent_reliability": {}})

@v4_bp.post("/learning/evaluate")
@login_required
def learning_evaluate():
    if not _is_admin():
        return _err("admin only", 403)
    e = _require_csrf()
    if e:
        return e
    from learning import evaluate as ev
    ev.main(["--horizon", "1", "--limit", "10"])
    with open("learning_report.json", encoding="utf-8") as fh:
        return jsonify(json.load(fh))

@v4_bp.get("/strategies")
@login_required
def strategies_list():
    from learning import strategy_store as store
    return jsonify({"versions": store.list_versions(), "active": (store.get_active() or {}).get("version")})

@v4_bp.post("/strategies/backtest")
@login_required
def strategies_backtest():
    if not _is_admin():
        return _err("admin only", 403)
    e = _require_csrf()
    if e:
        return e
    data = request.get_json(silent=True) or {}
    ver = data.get("version")
    from learning import strategy_store as store, backtest, collector
    from brain4.decision_engine import LOG_PATH
    cand = store.get(ver) if ver else None
    if not cand:
        return _err("unknown version", 404)
    act = store.get_active()
    evals = []
    if os.path.exists("learning_report.json"):
        try:
            with open("learning_report.json", encoding="utf-8") as fh:
                evals = json.load(fh).get("evaluations", [])
        except Exception:
            evals = []
    decs = {d["decision_id"]: d for d in collector.load_jsonl(LOG_PATH)}
    cs = backtest.stats(evals, decs, cand["weights"], cand["thresholds"])
    ac = backtest.stats(evals, decs, act["weights"], act["thresholds"])
    wf = backtest.walk_forward(evals, decs, cand["weights"], act["weights"], cand["thresholds"], act["thresholds"])
    return jsonify({"candidate": cs, "active": ac, "walk_forward": wf,
                    "overfit": backtest.overfit_flag(wf), "version": ver, "active_version": act["version"]})

@v4_bp.post("/strategies/approve")
@login_required
def strategies_approve():
    if not _is_admin():
        return _err("admin only", 403)
    e = _require_csrf()
    if e:
        return e
    data = request.get_json(silent=True) or {}
    from learning import strategy_store as store
    try:
        return jsonify(store.approve(data.get("version")))
    except Exception as ex:
        return _err(str(ex), 400)

@v4_bp.post("/strategies/rollback")
@login_required
def strategies_rollback():
    if not _is_admin():
        return _err("admin only", 403)
    e = _require_csrf()
    if e:
        return e
    data = request.get_json(silent=True) or {}
    from learning import strategy_store as store
    try:
        return jsonify(store.rollback(data.get("version")))
    except Exception as ex:
        return _err(str(ex), 400)


from werkzeug.exceptions import HTTPException as _HTTPException
@v4_bp.errorhandler(Exception)
def _v4_unhandled(e):
    if isinstance(e, _HTTPException):
        return e
    return jsonify({"error": "internal error", "type": type(e).__name__}), 500


_live = None
def _get_live():
    global _live
    if _live is None:
        from execution.live_gateway import LiveGateway
        _live = LiveGateway()
    return _live

@v4_bp.get("/live/status")
@login_required
def live_status():
    return jsonify(_get_live().status())

@v4_bp.post("/live/preview")
@login_required
def live_preview():
    if not _is_admin():
        return _err("admin only", 403)
    e = _require_csrf()
    if e:
        return e
    return jsonify(_get_live().preview(request.get_json(silent=True) or {}))

@v4_bp.post("/live/execute")
@login_required
def live_execute():
    if not _is_admin():
        return _err("admin only", 403)
    e = _require_csrf()
    if e:
        return e
    data = request.get_json(silent=True) or {}
    return jsonify(_get_live().execute(data, data.get("confirmation_token")))


@v4_bp.post("/live/stop")
@login_required
def live_stop():
    if not _is_admin():
        return _err("admin only", 403)
    e = _require_csrf()
    if e:
        return e
    return jsonify(_get_live().emergency_stop())

@v4_bp.post("/live/reset_stop")
@login_required
def live_reset_stop():
    if not _is_admin():
        return _err("admin only", 403)
    e = _require_csrf()
    if e:
        return e
    return jsonify(_get_live().reset_stop())


@v4_bp.get("/monitoring/daily")
@login_required
def monitoring_daily():
    from learning import collector
    rows = collector.load_jsonl(os.path.join("monitoring", "daily_log.jsonl"))
    return jsonify({"count": len(rows), "rows": rows[-60:]})


@v4_bp.get("/paper/summary")
@login_required
def paper_summary():
    from execution.paper_portfolio import PaperPortfolio
    return jsonify(PaperPortfolio().summary())
