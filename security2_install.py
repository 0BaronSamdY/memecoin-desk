#!/usr/bin/env python3
# Security 2 — admin fail-closed + CSRF on legacy forms + cookie hardening. Backups made.
import os, sys, shutil, subprocess

def backup(p):
    b = p + ".bak_sec2"
    if os.path.exists(p) and not os.path.exists(b):
        shutil.copyfile(p, b); print("backup:", b)

def patch(path, old, new):
    if not os.path.exists(path):
        print("WARN missing:", path); return False
    s = open(path, encoding="utf-8").read()
    if new in s:
        print("already patched:", path); return True
    if old not in s:
        print("WARN target not found:", path); return False
    backup(path)
    open(path, "w", encoding="utf-8").write(s.replace(old, new, 1))
    print("patched:", path); return True

SEC2_TEST = '''# Security 2 guards (source-level, offline).
import os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def rd(p):
    return open(os.path.join(ROOT, p), encoding="utf-8").read()
class TestSecurity2(unittest.TestCase):
    def test_no_removed_admin_fallback(self):
        s = rd("app.py")
        self.assertNotIn("'REMOVED'", s)
        self.assertIn("fail-closed", s)
    def test_csrf_wired(self):
        s = rd("app.py")
        self.assertIn("_inject_csrf", s)
        self.assertIn("SESSION_COOKIE_SAMESITE", s)
        self.assertIn("csrf_token", s)
    def test_forms_have_token(self):
        for t in ("templates/login.html", "templates/register.html"):
            self.assertIn('name="csrf_token"', rd(t))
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
    # 1) admin fail-closed
    patch("app.py",
          "users = load_users()\nif not users:\n    users['BaronSamday'] = generate_password_hash(os.environ.get('ADMIN_PASSWORD', 'REMOVED'))\n    save_users(users)\n    print(\"✅ Создан админ: BaronSamday\")\n",
          "users = load_users()\nif not users:\n    _ap = os.environ.get('ADMIN_PASSWORD')\n    if _ap:\n        users['BaronSamday'] = generate_password_hash(_ap)\n        save_users(users)\n        print(\"✅ Создан админ: BaronSamday\")\n    else:\n        print(\"WARN ADMIN_PASSWORD not set - admin NOT created (fail-closed). Set ADMIN_PASSWORD, delete users.json, restart.\")\n")
    # 2) cookie hardening + csrf context processor
    patch("app.py",
          "login_manager.login_view = 'login'\n",
          "login_manager.login_view = 'login'\n"
          "app.config['SESSION_COOKIE_HTTPONLY'] = True\n"
          "app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'\n"
          "app.config['SESSION_COOKIE_SECURE'] = os.environ.get('COOKIE_SECURE', '') in ('1', 'true', 'True')\n"
          "\n@app.context_processor\n"
          "def _inject_csrf():\n"
          "    import secrets as _s\n"
          "    from flask import session as _sess\n"
          "    if 'csrf' not in _sess:\n"
          "        _sess['csrf'] = _s.token_hex(16)\n"
          "    return {'csrf_token': lambda: _sess['csrf']}\n")
    # 3) login POST csrf check
    patch("app.py",
          "def login():\n",
          "def login():\n    if request.method == 'POST':\n        from flask import session as _sess\n        if request.form.get('csrf_token') != _sess.get('csrf'):\n            flash(\"CSRF check failed\")\n            return redirect(url_for('login'))\n")
    # 4) register POST csrf check
    patch("app.py",
          "def register():\n",
          "def register():\n    if request.method == 'POST':\n        from flask import session as _sess\n        if request.form.get('csrf_token') != _sess.get('csrf'):\n            flash(\"CSRF check failed\")\n            return redirect(url_for('register'))\n")
    # 5) hidden csrf input in forms (insert before first </form>)
    for t in ("templates/login.html", "templates/register.html"):
        patch(t, "</form>", '<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">\n</form>')
    tp = os.path.join("tests", "test_v7_security2.py")
    if os.path.exists(tp):
        print("skip existing:", tp)
    else:
        open(tp, "w", encoding="utf-8").write(SEC2_TEST); print("created:", tp)
    dp = "docs/SPRINT1.md"
    if os.path.exists(dp):
        d = open(dp, encoding="utf-8").read()
        if "# Security 2" not in d:
            with open(dp, "a", encoding="utf-8") as fh:
                fh.write('\n\n# Security 2\n'
                         '- app.py: admin NOT created when ADMIN_PASSWORD missing (fail-closed, removes weak REMOVED fallback).\n'
                         '- CSRF on legacy login/register forms via session token + context_processor + hidden input; POST validated.\n'
                         '- Session cookies: HttpOnly, SameSite=Lax, Secure only when COOKIE_SECURE=true.\n'
                         '- Backups: *.bak_sec2. Deferred Security-3: login rate-limit, users.json hash-algorithm audit.\n')
            print("updated:", dp)
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
