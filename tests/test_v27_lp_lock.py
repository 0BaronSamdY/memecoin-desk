"""Незаблокированная ликвидность: такую монету не покупаем."""
import unittest

from brain4.models import SourceMeta, DataStatus
from brain4.risk_engine import RiskEngine
from brain4.risk_gate import RiskGate
import time


def _run(lp):
    now = time.time()
    sources = [SourceMeta(n, now, DataStatus.LIVE.value, 1.0) for n in ("rugcheck", "dexscreener")]
    scores = {"mint_enabled": False, "freeze_enabled": False, "lp_locked_pct": lp, "top10_pct": 20}
    market = {"liquidity_usd": 50000, "price_impact_pct": 0.5}
    return RiskGate().assess(scores, market, sources).gate, RiskEngine().evaluate(scores, market, sources)["gate"]


class LpLockTest(unittest.TestCase):
    def test_locked_passes(self):
        for lp in (80, 100):
            self.assertEqual(_run(lp), ("PASS", "PASS"))

    def test_unlocked_blocked(self):
        for lp in (0, 79.9):
            self.assertEqual(_run(lp), ("BLOCK", "BLOCK"))

    def test_unknown_blocked(self):
        self.assertEqual(_run(None), ("BLOCK", "BLOCK"))


if __name__ == "__main__":
    unittest.main()
