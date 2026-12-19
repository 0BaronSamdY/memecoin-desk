#!/usr/bin/env python3
# Security sprint 1 — remove weak secret fallback (fail-safe), add v4 CSRF. Additive/safe.
import os, sys, subprocess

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

SEC_TEST = '''# Security sprint 1 guards (source-level, offline).
import os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class TestSecurity1(unittest.TestCase):
    def test_no_weak_secret_fallback(self):
        s = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
        self.assertNotIn("fallback-secret-key-change-me", s)
        self.assertIn("ephemeral key", s)
    def test_v4_csrf_present(self):
        s = open(os.path.join(ROOT, "api_v4.py"), encoding="utf-8").read()
        self.assertIn("/csrf-token", s)
        self.assertIn("X-V4-CSRF", s)
    def test_ui_sends_csrf(self):
        s = open(os.path.join(ROOT, "static", "brain_v4.html"), encoding="utf-8").read()
        self.assertIn("X-V4-CSRF", s)
        self.assertIn("/api/v4/csrf-token", s)
    def test_index_untouched(self):
        out = subprocess.run(["git", "diff", "--name-only", "HEAD", "--", "templates/index.html"],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "")
if __name__ == "__main__":
    unittest.main()
'''

def main():
    if not os.path.isfile("app.py"):
        sys.exit("ERROR: run from repo root")
    # 1) secret key: fail-safe ephemeral instead of weak fixed fallback
    patch("app.py",
          "app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'fallback-secret-key-change-me')",
          "_sk = os.environ.get('FLASK_SECRET_KEY')\n"
          "if _sk:\n"
          "    app.secret_key = _sk\n"
          "else:\n"
          "    import secrets as _secrets\n"
          "    app.secret_key = _secrets.token_hex(32)\n"
          "    app.logger.warning(\"FLASK_SECRET_KEY not set; using ephemeral key. Set it in production.\")\n")
    # 2) csrf token endpoint
    ap = "api_v4.py"
    s = open(ap, encoding="utf-8").read()
    if "/csrf-token" not in s:
        with open(ap, "a", encoding="utf-8") as fh:
            fh.write('\n\n@v4_bp.get("/csrf-token")\n'
                     '@login_required\n'
                     'def csrf_token():\n'
                     '    import secrets as _s\n'
                     '    from flask import session as _sess\n'
                     '    if "v4_csrf" not in _sess:\n'
                     '        _sess["v4_csrf"] = _s.token_hex(16)\n'
                     '    return jsonify({"csrf_token": _sess["v4_csrf"]})\n')
        print("patched:", ap, "(csrf-token endpoint)")
    # 3) enforce csrf on analyze
    patch("api_v4.py",
          '    if not _is_admin():\n        return _err("admin only", 403)\n    if not FF.V4_BRAIN_ENABLED:\n',
          '    if not _is_admin():\n        return _err("admin only", 403)\n'
          '    from flask import session as _sess\n'
          '    _tok = request.headers.get("X-V4-CSRF", "")\n'
          '    if not _tok or _tok != _sess.get("v4_csrf"):\n'
          '        return _err("csrf token missing or invalid", 403)\n'
          '    if not FF.V4_BRAIN_ENABLED:\n')
    # 4) UI sends csrf header
    hp = os.path.join("static", "brain_v4.html")
    if os.path.exists(hp):
        h = open(hp, encoding="utf-8").read()
        helper = 'function csrfAnalyze(m){return api("/api/v4/csrf-token").then(function(t){return api("/api/v4/brain/analyze",{method:"POST",headers:{"Content-Type":"application/json","X-V4-CSRF":t.csrf_token},body:JSON.stringify({token_address:m})});});}\n'
        changed = False
        if "function csrfAnalyze" not in h and "function analyze(){" in h:
            h = h.replace("function analyze(){", helper + "function analyze(){", 1); changed = True
        oldcall = 'api("/api/v4/brain/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({token_address:m})})'
        if oldcall in h:
            h = h.replace(oldcall, "csrfAnalyze(m)", 1); changed = True
        if changed:
            open(hp, "w", encoding="utf-8").write(h)
            print("patched:", hp, "(csrf header)")
    tp = os.path.join("tests", "test_v6_security.py")
    if os.path.exists(tp):
        print("skip existing:", tp)
    else:
        open(tp, "w", encoding="utf-8").write(SEC_TEST)
        print("created:", tp)
    dp = "docs/SPRINT1.md"
    if os.path.exists(dp):
        d = open(dp, encoding="utf-8").read()
        if "# Security 1" not in d:
            with open(dp, "a", encoding="utf-8") as fh:
                fh.write('\n\n# Security 1\n'
                         '- app.py: weak fixed secret fallback removed; ephemeral random key + warning when FLASK_SECRET_KEY unset (fail-safe, no prod outage).\n'
                         '- api_v4: /csrf-token + X-V4-CSRF enforcement on POST /brain/analyze; UI sends header.\n'
                         '- Deferred to Security-2: CSRF on legacy login/register forms (needs template changes), password-hash audit/migration of users.json.\n')
            print("updated:", dp)
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
