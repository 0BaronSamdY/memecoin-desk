"""Одна монета — одна открытая позиция."""
from types import SimpleNamespace

from execution.paper_portfolio import PaperPortfolio


def _d(token):
    return SimpleNamespace(risk_gate="PASS", decision="BUY_CANDIDATE", token_address=token, symbol=token)


def _pf(tmp_path):
    return PaperPortfolio(state_path=str(tmp_path / "s.json"), trades_path=str(tmp_path / "t.jsonl"))


def test_same_coin_not_bought_twice(tmp_path):
    pf = _pf(tmp_path)
    assert pf.open_position(_d("AAA"), 1.0, 100000.0)["ok"]
    r = pf.open_position(_d("AAA"), 1.0, 100000.0)
    assert r == {"ok": False, "reason": "already_open"}
    assert len(pf.state["positions"]) == 1
    assert pf.open_position(_d("BBB"), 1.0, 100000.0)["ok"]


def test_can_buy_again_after_close(tmp_path):
    pf = _pf(tmp_path)
    pid = pf.open_position(_d("AAA"), 1.0, 100000.0)["position"]["id"]
    assert pf.close_position(pid, 1.0, "test")["ok"]
    assert pf.open_position(_d("AAA"), 1.0, 100000.0)["ok"]
