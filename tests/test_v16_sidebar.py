# Sidebar nav guards (offline).
import os, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class TestSidebarNav(unittest.TestCase):
    def test_no_bottom_tabbar_and_side_rail(self):
        h = open(os.path.join(ROOT, "static", "brain_v4.html"), encoding="utf-8").read()
        self.assertNotIn('class="tabbar"', h)
        self.assertIn(".tabbtn .lbl", h)
        self.assertIn('data-tab="monitor"', h)
        self.assertNotIn("@media(max-width:860px){.shell{grid-template-columns:1fr", h)
if __name__ == "__main__":
    unittest.main()
