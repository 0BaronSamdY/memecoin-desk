# Sprint 4C — Smart Scanner tests (offline, injected network/engine).
import types, unittest
from brain4 import smart_scanner as ss

class FakeResp:
    def __init__(s, status, payload):
        s.status_code = status; s._p = payload
    def json(s):
        return s._p

def _d(sym, opp, gate="PASS"):
    return types.SimpleNamespace(symbol=sym, opportunity_score=opp, risk_score=0.0,
        confidence=0.9, risk_gate=gate, decision="BUY_CANDIDATE", token_address="t" + sym, agent_findings=[])

class TestDiscover(unittest.TestCase):
    def test_fallback_on_error(self):
        old = ss.requests
        def boom(*a, **k):
            raise RuntimeError("net")
        ss.requests = types.SimpleNamespace(get=boom)
        try:
            m = ss.discover(limit=5)
        finally:
            ss.requests = old
        self.assertIn(ss.DEFAULT_WATCH[0], m)
    def test_solana_only_and_limit(self):
        payload = [{"chainId": "solana", "tokenAddress": "A1"}, {"chainId": "eth", "tokenAddress": "E1"},
                   {"chainId": "solana", "tokenAddress": "A2"}, {"chainId": "solana", "tokenAddress": "A3"}]
        old = ss.requests
        ss.requests = types.SimpleNamespace(get=lambda *a, **k: FakeResp(200, payload))
        try:
            m = ss.discover(limit=2, include_watch=False)
        finally:
            ss.requests = old
        self.assertEqual(m, ["A1", "A2"])

class TestRankScan(unittest.TestCase):
    def test_rank_sorts_and_filters(self):
        r = ss.rank([_d("a", 50), _d("b", 80), _d("c", 30)], 40)
        self.assertEqual([x.symbol for x in r], ["b", "a"])
    def test_scan_injected(self):
        eng = types.SimpleNamespace(analyze=lambda m: _d("d" + m, 70))
        out = ss.scan(limit=2, discover_fn=lambda lim: ["m1", "m2"], engine=eng)
        self.assertEqual(len(out), 2)
    def test_scan_skips_errors(self):
        def bad(m):
            if m == "m1":
                raise RuntimeError("x")
            return _d("ok", 60)
        eng = types.SimpleNamespace(analyze=bad)
        out = ss.scan(limit=2, discover_fn=lambda lim: ["m1", "m2"], engine=eng)
        self.assertEqual(len(out), 1)

if __name__ == "__main__":
    unittest.main()
