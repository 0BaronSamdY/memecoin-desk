"""Агенты portfolio и strategy читают счёт нового бота (paper2)."""
import json

from agents.portfolio_agent import PortfolioAgent
from agents.strategy_agent import StrategyAgent


def _state(path, n, notional=80.0, cash=1000.0):
    pos = {str(i): {"token": "t%d" % i, "filled_notional": notional} for i in range(n)}
    path.write_text(json.dumps({"cash": cash, "positions": pos}), encoding="utf-8")


def _trades(path, pnls, extra=""):
    lines = [json.dumps({"kind": "OPEN", "symbol": "A"})]
    lines += [json.dumps({"kind": "CLOSE", "realized_pnl": p}) for p in pnls]
    path.write_text("\n".join(lines) + "\n" + extra, encoding="utf-8")


def test_portfolio_reads_new_account_by_default(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _state(tmp_path / "paper2_state.json", 2)
    f = PortfolioAgent().analyze("x", {})
    assert f.status == "OK"
    assert f.scores == {"open_positions": 2, "exposure_usd": 160.0}
    assert f.warnings == []


def test_portfolio_warns_at_bot_limits(tmp_path):
    p = tmp_path / "s.json"
    _state(p, 5, cash=400.0)          # 5 позиций, 400 из 800 = 50%
    f = PortfolioAgent(state_path=str(p)).analyze("x", {})
    assert len(f.warnings) == 2


def test_portfolio_without_file(tmp_path):
    f = PortfolioAgent(state_path=str(tmp_path / "none.json")).analyze("x", {})
    assert f.status == "INSUFFICIENT_DATA"


def test_strategy_counts_closed_trades(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _trades(tmp_path / "paper2_trades.jsonl", [1.0] * 6 + [-1.0] * 4, extra="{broken\n")
    f = StrategyAgent().analyze("x", {})
    assert f.status == "OK"
    assert f.scores["history_sample"] == 10
    assert f.scores["historical_winrate"] == 0.6


def test_strategy_small_sample(tmp_path):
    p = tmp_path / "t.jsonl"
    _trades(p, [6.05, -7.96])
    f = StrategyAgent(trades_path=str(p)).analyze("x", {})
    assert f.status == "INSUFFICIENT_DATA"
    assert f.scores["total"] == 2
