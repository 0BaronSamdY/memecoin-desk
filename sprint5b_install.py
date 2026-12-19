#!/usr/bin/env python3
# Sprint 5B — Strategy Lab: versioning + backtest + walk-forward. Approve/rollback manual only.
import os, sys, subprocess

FILES = {}
FILES["learning/strategy_store.py"] = '''# Strategy version store. approve/rollback are explicit human actions only.
import json, os, time
from brain4.scoring_engine import DEFAULT_WEIGHTS, WEIGHTS_VERSION

PATH = os.environ.get("V4_STRATEGY_STORE", "strategy_versions.json")
BASE_THRESH = {"strong": 75, "buy": 60, "watch": 40, "conf_strong": 0.6, "conf_buy": 0.45}

def _load():
    if os.path.exists(PATH):
        try:
            with open(PATH, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            pass
    return {"versions": []}

def _save(d):
    with open(PATH, "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=2)

def ensure_baseline():
    d = _load()
    if not any(v["version"] == WEIGHTS_VERSION for v in d["versions"]):
        d["versions"].append({"version": WEIGHTS_VERSION, "weights": dict(DEFAULT_WEIGHTS),
                              "thresholds": dict(BASE_THRESH), "status": "active",
                              "created_at": time.time(), "note": "baseline", "parent": None})
        _save(d)
    return d

def list_versions():
    return ensure_baseline()["versions"]

def get(version):
    for v in list_versions():
        if v["version"] == version:
            return v
    return None

def get_active():
    for v in list_versions():
        if v["status"] == "active":
            return v
    return get(WEIGHTS_VERSION)

def propose(weights, thresholds=None, note=""):
    if abs(sum(weights.values()) - 100) > 1e-6:
        raise ValueError("weights must sum to 100")
    d = ensure_baseline()
    n = len(d["versions"]) + 1
    ver = "v4.0.%d" % n
    while any(v["version"] == ver for v in d["versions"]):
        n += 1; ver = "v4.0.%d" % n
    d["versions"].append({"version": ver, "weights": dict(weights),
                          "thresholds": dict(thresholds or BASE_THRESH), "status": "candidate",
                          "created_at": time.time(), "note": note, "parent": (get_active() or {}).get("version")})
    _save(d)
    return ver

def approve(version):
    d = ensure_baseline(); cur = get_active(); tgt = get(version)
    if not tgt:
        raise ValueError("unknown version: %s" % version)
    if cur:
        cur["status"] = "superseded"
    tgt["status"] = "active"
    _save(d)
    return {"active": version, "superseded": cur["version"] if cur else None}

def rollback(version):
    return approve(version)
'''
FILES["learning/backtest.py"] = '''# Backtest + walk-forward over evaluated decisions. Read-only; never applies weights.
from brain4.scoring_engine import ScoringEngine, MIN_COVERAGE

def take_trade(metrics, weights, thresholds, gate):
    if gate != "PASS" or not metrics:
        return False
    r = ScoringEngine(weights=weights).score(metrics)
    if r["coverage"] < MIN_COVERAGE:
        return False
    return r["score"] >= thresholds.get("buy", 60)

def stats(evals, decisions_by_id, weights, thresholds):
    taken = []
    for e in evals:
        if e.get("source") == "PAPER":
            continue
        d = decisions_by_id.get(e.get("decision_id"))
        if not d:
            continue
        if not take_trade(d.get("metrics_used"), weights, thresholds, d.get("risk_gate")):
            continue
        taken.append(e)
    wins = [e for e in taken if e["label"] == "WIN"]
    losses = [e for e in taken if e["label"] == "FALSE_POSITIVE"]
    gw = sum(e.get("forward_return_pct") or 0 for e in wins)
    gl = abs(sum(e.get("forward_return_pct") or 0 for e in losses))
    rets = [e.get("forward_return_pct") or 0 for e in taken]
    exp = (sum(rets) / len(rets)) if rets else 0.0
    eq = 100.0; peak = 100.0; mdd = 0.0
    for r in rets:
        eq *= (1 + r / 100.0); peak = max(peak, eq)
        if peak > 0:
            mdd = max(mdd, (peak - eq) / peak * 100.0)
    return {"taken": len(taken), "wins": len(wins), "losses": len(losses),
            "win_rate": round(len(wins) / len(taken), 3) if taken else None,
            "profit_factor": round(gw / gl, 3) if gl > 0 else None,
            "expectancy_pct": round(exp, 3), "max_drawdown_pct": round(mdd, 2)}

def walk_forward(evals, decisions_by_id, cand_w, act_w, cand_th, act_th, split=0.7):
    ev = [e for e in evals if e.get("source") != "PAPER" and decisions_by_id.get(e.get("decision_id"))]
    ev.sort(key=lambda e: decisions_by_id[e["decision_id"]].get("timestamp") or 0)
    if not ev:
        return None
    k = int(len(ev) * split)
    ins, oos = ev[:k], ev[k:]
    return {"in_sample": {"candidate": stats(ins, decisions_by_id, cand_w, cand_th),
                          "active": stats(ins, decisions_by_id, act_w, act_th)},
            "out_of_sample": {"candidate": stats(oos, decisions_by_id, cand_w, cand_th),
                              "active": stats(oos, decisions_by_id, act_w, act_th)}}

def overfit_flag(wf):
    if not wf:
        return False
    ci = wf["in_sample"]["candidate"]["win_rate"]; ai = wf["in_sample"]["active"]["win_rate"]
    co = wf["out_of_sample"]["candidate"]["win_rate"]; ao = wf["out_of_sample"]["active"]["win_rate"]
    if None in (ci, ai, co, ao):
        return False
    return (ci - ai) > 0.05 and (co - ao) < 0.0
'''
FILES["learning/strategylab.py"] = '''# CLI: python -m learning.strategylab [list|propose|backtest|approve|rollback]
import json, sys, os
from learning import backtest, collector, strategy_store as store
from brain4.decision_engine import LOG_PATH

def _report():
    if os.path.exists("learning_report.json"):
        try:
            with open("learning_report.json", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            pass
    return {"evaluations": []}

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv) or ["list"]
    cmd = argv[0]
    if cmd == "list":
        for v in store.list_versions():
            print("%-10s %-11s %s" % (v["version"], v["status"], v.get("note", "")))
        return 0
    if cmd == "propose":
        if "--weights" not in argv:
            print("usage: propose --weights '{...}' [--note ...]"); return 2
        w = json.loads(argv[argv.index("--weights") + 1])
        note = argv[argv.index("--note") + 1] if "--note" in argv else ""
        print("proposed:", store.propose(w, note=note)); return 0
    if cmd == "backtest":
        if "--version" not in argv:
            print("usage: backtest --version vX"); return 2
        cand = store.get(argv[argv.index("--version") + 1])
        if not cand:
            print("unknown version"); return 2
        act = store.get_active()
        evals = _report().get("evaluations", [])
        decs = {d["decision_id"]: d for d in collector.load_jsonl(LOG_PATH)}
        cs = backtest.stats(evals, decs, cand["weights"], cand["thresholds"])
        ac = backtest.stats(evals, decs, act["weights"], act["thresholds"])
        wf = backtest.walk_forward(evals, decs, cand["weights"], act["weights"],
                                   cand["thresholds"], act["thresholds"])
        print("=== Backtest %s vs active %s ===" % (cand["version"], act["version"]))
        print("candidate:", json.dumps(cs))
        print("active   :", json.dumps(ac))
        if wf:
            print("walk-forward in-sample :", json.dumps(wf["in_sample"]))
            print("walk-forward out-sample:", json.dumps(wf["out_of_sample"]))
        print("OVERFIT RISK:", "YES — do NOT approve" if backtest.overfit_flag(wf) else "not detected")
        print("Approve manually only: python -m learning.strategylab approve %s" % cand["version"])
        return 0
    if cmd in ("approve", "rollback"):
        if len(argv) < 2:
            print("usage: %s <version>" % cmd); return 2
        print(store.approve(argv[1]) if cmd == "approve" else store.rollback(argv[1]))
        return 0
    print("usage: list|propose|backtest|approve|rollback"); return 2

if __name__ == "__main__":
    sys.exit(main())
'''
FILES["tests/test_v5_lab.py"] = '''# Sprint 5B — strategy store + backtest + walk-forward tests (offline, temp store).
import os, tempfile, unittest

_TMP = tempfile.TemporaryDirectory()
os.environ["V4_STRATEGY_STORE"] = os.path.join(_TMP.name, "sv.json")
from learning import strategy_store as store, backtest

WIN_MET = {"momentum": 80, "volume": 80, "liquidity": 80, "market_trend": 80,
           "holder_distribution": 80, "token_safety": 80}
LOSS_MET = {"momentum": 10, "volume": 80, "liquidity": 80, "market_trend": 80,
            "holder_distribution": 80, "token_safety": 80}
CAND = {"momentum": 60, "volume": 8, "liquidity": 8, "market_trend": 8,
        "holder_distribution": 8, "token_safety": 8}

def _ev(did, label, fwd):
    return {"decision_id": did, "label": label, "kind": "buy", "source": "SHADOW",
            "forward_return_pct": fwd, "strategy_version": "v4.0.1"}

def _decs():
    return {"d1": {"decision_id": "d1", "risk_gate": "PASS", "metrics_used": WIN_MET, "timestamp": 1},
            "d2": {"decision_id": "d2", "risk_gate": "PASS", "metrics_used": LOSS_MET, "timestamp": 2}}

def _evals():
    return [_ev("d1", "WIN", 10.0), _ev("d2", "FALSE_POSITIVE", -5.0)]

class TestStore(unittest.TestCase):
    def test_baseline_active(self):
        act = store.get_active()
        self.assertEqual(act["version"], "v4.0.1"); self.assertEqual(act["status"], "active")
    def test_propose_validates(self):
        with self.assertRaises(ValueError):
            store.propose({"momentum": 99})
    def test_approve_rollback(self):
        v = store.propose(dict(CAND), note="test")
        self.assertEqual(store.get(v)["status"], "candidate")
        store.approve(v)
        self.assertEqual(store.get_active()["version"], v)
        self.assertEqual(store.get("v4.0.1")["status"], "superseded")
        store.rollback("v4.0.1")
        self.assertEqual(store.get_active()["version"], "v4.0.1")

class TestBacktest(unittest.TestCase):
    def test_candidate_beats_active_here(self):
        act = store.get("v4.0.1")
        sa = backtest.stats(_evals(), _decs(), act["weights"], act["thresholds"])
        sc = backtest.stats(_evals(), _decs(), CAND, act["thresholds"])
        self.assertEqual(sa["taken"], 2); self.assertAlmostEqual(sa["win_rate"], 0.5)
        self.assertEqual(sc["taken"], 1); self.assertAlmostEqual(sc["win_rate"], 1.0)
    def test_gate_blocks_take(self):
        d = _decs(); d["d1"]["risk_gate"] = "BLOCK"
        act = store.get("v4.0.1")
        s = backtest.stats(_evals(), d, act["weights"], act["thresholds"])
        self.assertEqual(s["taken"], 1)
    def test_walkforward_and_overfit(self):
        act = store.get("v4.0.1")
        wf = backtest.walk_forward(_evals(), _decs(), CAND, act["weights"], act["thresholds"], act["thresholds"])
        self.assertIn("in_sample", wf); self.assertIn("out_of_sample", wf)
        self.assertFalse(backtest.overfit_flag(None))
        self.assertFalse(backtest.overfit_flag(wf))

if __name__ == "__main__":
    unittest.main()
'''

def patch(path, old, new):
    if not os.path.exists(path):
        print("WARN missing:", path); return
    s = open(path, encoding="utf-8").read()
    if new in s:
        print("already patched:", path); return
    if old not in s:
        print("WARN target not found:", path); return
    open(path, "w", encoding="utf-8").write(s.replace(old, new, 1))
    print("patched:", path)

def main():
    if not os.path.isfile("app.py"):
        sys.exit("ERROR: run from repo root")
    created = skipped = 0
    for path, content in FILES.items():
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        if os.path.exists(path):
            skipped += 1; print("skip existing:", path); continue
        open(path, "w", encoding="utf-8").write(content)
        created += 1; print("created:", path)
    patch("brain4/models.py", '    trading_mode: str = "SHADOW"\n',
          '    trading_mode: str = "SHADOW"\n    metrics_used: dict = field(default_factory=dict)\n')
    patch("brain4/decision_engine.py",
          'weights_version=opp["weights_version"],trading_mode=FF.TRADING_MODE)',
          'weights_version=opp["weights_version"],trading_mode=FF.TRADING_MODE,metrics_used=metrics)')
    patch("brain4/runtime.py",
          'def build_engine(log_path=None):\n    reg = build_registry()\n    if log_path:\n        return DecisionEngine(reg, log_path=log_path)\n    return DecisionEngine(reg)\n',
          'def build_engine(log_path=None):\n    reg = build_registry()\n    from brain4.scoring_engine import ScoringEngine\n    from learning.strategy_store import get_active\n    act = get_active()\n    sc = ScoringEngine(weights=act["weights"], version=act["version"])\n    if log_path:\n        return DecisionEngine(reg, scoring=sc, log_path=log_path)\n    return DecisionEngine(reg, scoring=sc)\n')
    dp = "docs/SPRINT1.md"
    if os.path.exists(dp):
        d = open(dp, encoding="utf-8").read()
        if "# Sprint 5B" not in d:
            with open(dp, "a", encoding="utf-8") as fh:
                fh.write('\n\n# Sprint 5B — Strategy Lab\n'
                         '- learning/strategy_store.py — versions (baseline v4.0.1 active); propose=candidate; approve/rollback manual only.\n'
                         '- learning/backtest.py — recompute opportunity under candidate weights from stored metrics_used; win_rate/PF/expectancy/maxDD; walk-forward + OVERFIT flag.\n'
                         '- Decision now stores metrics_used for backtest reproducibility.\n'
                         '- runtime uses active strategy weights (baseline = previous behavior).\n')
            print("updated:", dp)
    print("created=%d skipped=%d" % (created, skipped))
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
