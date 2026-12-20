#!/usr/bin/env python3
# One-command readiness verification (offline).
import os, subprocess, sys
def run(c):
    return subprocess.run(c, capture_output=True, text=True)
def main():
    fails = []
    r = run([sys.executable, "-m", "unittest", "discover", "-s", "tests"])
    ok = r.returncode == 0
    print("TESTS:", "OK" if ok else "FAIL")
    print("\n".join((r.stderr or r.stdout).strip().splitlines()[-3:]))
    if not ok: fails.append("tests")
    sys.path.insert(0, os.getcwd())
    from core import feature_flags as FF
    for k, val, exp in [("LIVE_TRADING_ENABLED", FF.LIVE_TRADING_ENABLED, False),
                        ("V4_SHADOW_MODE", FF.V4_SHADOW_MODE, True)]:
        good = val == exp
        print("FLAG", k, "=", val, "expected", exp, "->", "OK" if good else "FAIL")
        if not good: fails.append(k)
    for k in ("V4_PAPER_EXEC", "V4_DB_PERSIST", "V4_RISK_ENGINE"):
        print("INFO", k, "=", getattr(FF, k, None))
    app = open("app.py", encoding="utf-8").read()
    for frag, should in [("fallback-secret-key-change-me", False), ("'REMOVED'", False),
                         ("_auth_rate_ok", True), ("_inject_csrf", True)]:
        good = (frag in app) == should
        print("APP", frag, "->", "OK" if good else "FAIL")
        if not good: fails.append("app:" + frag)
    gi = open(".gitignore", encoding="utf-8").read() if os.path.exists(".gitignore") else ""
    for s in (".secret_key", "users.json"):
        good = s in gi
        print("GITIGNORE", s, "->", "OK" if good else "FAIL")
        if not good: fails.append("gitignore:" + s)
    bad = [f for f in run(["git", "ls-files"]).stdout.split() if f in (".secret_key", "users.json")]
    print("TRACKED SECRETS:", bad if bad else "none")
    if bad: fails.append("tracked-secrets")
    br = run(["git", "branch", "--show-current"]).stdout.strip()
    print("BRANCH:", br)
    if br == "main": fails.append("on-main")
    print("\nREADINESS:", "READY" if not fails else "BLOCKED: " + ", ".join(fails))
    return 0 if not fails else 1
if __name__ == "__main__":
    sys.exit(main())
