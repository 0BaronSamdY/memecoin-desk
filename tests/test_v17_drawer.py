# Drawer nav guards (offline).
import os, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class TestDrawerNav(unittest.TestCase):
    def test_drawer_present(self):
        h = open(os.path.join(ROOT, "static", "brain_v4.html"), encoding="utf-8").read()
        for frag in ('id="btnMenu"', 'id="sideScrim"', 'id="sideNav"', '.side.open', 'translateX(-105%)', 'openSide'):
            self.assertIn(frag, h)
if __name__ == "__main__":
    unittest.main()
