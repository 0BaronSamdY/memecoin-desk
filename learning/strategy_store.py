# Strategy version store. approve/rollback are explicit human actions only.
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
    d = ensure_baseline()
    cur = None; tgt = None
    for v in d["versions"]:
        if v["status"] == "active":
            cur = v
        if v["version"] == version:
            tgt = v
    if not tgt:
        raise ValueError("unknown version: %s" % version)
    if cur is not None:
        cur["status"] = "superseded"
    tgt["status"] = "active"
    _save(d)
    return {"active": version, "superseded": cur["version"] if cur else None}

def rollback(version):
    return approve(version)
