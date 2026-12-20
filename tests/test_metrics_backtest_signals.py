"""ทดสอบสูตรตัวชี้วัดทางการเงิน โมดูล Backtesting และกฎสัญญาณ"""
import math

import numpy as np
import pandas as pd
import pytest

from fakedata import make_prices
from stockpipe import metrics as m
from stockpipe.backtest import sma_crossover
from stockpipe.signals import evaluate


def series(vals, start="2025-01-02"):
    return pd.Series(vals, index=pd.bdate_range(start, periods=len(vals)), dtype=float)


def test_cumulative_and_annualized():
    p = series([100, 110, 121])
    assert m.cumulative_return(p) == pytest.approx(0.21)
    assert m.annualized_return(p) == pytest.approx(1.21 ** (252 / 2) - 1)


def test_volatility_uses_sample_std_like_excel_stdev():
    p = series([100, 102, 99, 101, 105])
    r = p.pct_change().dropna()
    expected = math.sqrt(((r - r.mean()) ** 2).sum() / (len(r) - 1)) * math.sqrt(252)
    assert m.annualized_volatility(p) == pytest.approx(expected)


def test_sharpe_formula():
    p = series([100, 102, 99, 101, 105])
    r = p.pct_change().dropna()
    exp = (r.mean() * 252 - 0.04) / (r.std(ddof=1) * math.sqrt(252))
    assert m.sharpe_ratio(p, 0.04) == pytest.approx(exp)


def test_max_drawdown():
    p = series([100, 120, 90, 130, 65, 140])
    assert m.max_drawdown(p) == pytest.approx(65 / 130 - 1)
    assert m.drawdown_series(p).iloc[0] == 0


def test_ytd_uses_last_close_of_previous_year():
    p = pd.Series([100.0, 80.0, 88.0], index=pd.to_datetime(["2025-12-30", "2025-12-31", "2026-01-02"]))
    assert m.ytd_return(p) == pytest.approx(88 / 80 - 1)


def test_correlation_perfect_and_inverse():
    a = series([100, 101, 99, 103, 102, 104])
    assert m.correlation(a, a * 3) == pytest.approx(1.0)
    inv = series(100 * np.cumprod(np.r_[1, 1 - a.pct_change().dropna().values]))
    assert m.correlation(a, inv) == pytest.approx(-1.0)


def test_rolling_correlation_window():
    p1 = make_prices(100, seed=1).set_index("trade_date")["adj_close"]
    p2 = make_prices(100, seed=2).set_index("trade_date")["adj_close"]
    rc = m.rolling_correlation(p1, p2, 60)
    assert rc.notna().sum() == 99 - 60 + 1


def test_period_returns_chain_to_total():
    p = make_prices(300, seed=4).set_index("trade_date")["adj_close"]
    mr = m.period_returns(p, "M")
    assert (1 + mr).prod() - 1 == pytest.approx(m.cumulative_return(p))


def test_backtest_no_lookahead_and_matches_buy_hold_when_always_in():
    p = series(np.linspace(100, 300, 400))          # ขาขึ้นตลอด: SMA 20 > SMA 50 เสมอ
    res = sma_crossover(p, 20, 50)
    eq = res.equity
    assert eq["position"].iloc[0] == 0               # วันแรกยังไม่ถือ (ใช้สัญญาณของเมื่อวาน)
    assert (eq["position"].iloc[1:] == 1).all()
    first_ret = p.loc[eq.index[0]:].pct_change().iloc[1]
    assert eq["strategy"].iloc[-1] == pytest.approx(eq["buy_hold"].iloc[-1])
    assert res.summary.loc["Buy & Hold", "trades"] == 1 and first_ret > 0


def test_backtest_costs_reduce_return():
    p = make_prices(800, seed=5).set_index("trade_date")["adj_close"]
    free = sma_crossover(p, 20, 50).summary.iloc[0]["cumulative_return"]
    paid = sma_crossover(p, 20, 50, cost_bps=25).summary.iloc[0]["cumulative_return"]
    assert paid < free


def rules():
    return pd.DataFrame([
        dict(rule_id=1, rule_code="RSI_OVERBOUGHT", rule_type="THRESHOLD", indicator_code="RSI_14",
             operator=">", threshold=70.0, compare_indicator_code=None, direction=None, message_th="OB"),
        dict(rule_id=2, rule_code="GOLDEN_CROSS", rule_type="CROSS", indicator_code="SMA_50",
             operator=None, threshold=None, compare_indicator_code="SMA_200", direction="ABOVE", message_th="GC"),
    ])


def test_signal_fires_only_on_transition():
    idx = pd.bdate_range("2026-01-05", periods=3)
    w = pd.DataFrame({"RSI_14": [60, 65, 72], "SMA_50": [9, 9.5, 10.5], "SMA_200": [10, 10, 10]}, index=idx)
    got = {s.rule_code for s in evaluate(w, rules())}
    assert got == {"RSI_OVERBOUGHT", "GOLDEN_CROSS"}
    w2 = pd.DataFrame({"RSI_14": [72, 75], "SMA_50": [10.5, 11], "SMA_200": [10, 10]}, index=idx[:2])
    assert evaluate(w2, rules()) == []               # เป็นจริงต่อเนื่อง ไม่แจ้งซ้ำ
