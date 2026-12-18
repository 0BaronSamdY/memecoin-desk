# Phase B2 — API v4 + guarded app.py patch tests (offline, no app import side effects).
import ast, os, subprocess, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

class TestApiV4(unittest.TestCase):
    def test_blueprint_imports(self):
        import api_v4
        self.assertEqual(api_v4.v4_bp.url_prefix, "/api/v4")
        src = open(os.path.join(ROOT, "api_v4.py"), encoding="utf-8").read()
        self.assertIn("runtime.agent_names()", src)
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
