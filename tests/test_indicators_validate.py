"""ทดสอบตัวชี้วัดทางเทคนิคและการตรวจสอบข้อมูล"""
import numpy as np
import pandas as pd
import pytest

from fakedata import make_prices
from stockpipe import indicators as ind
from stockpipe.validate import history_was_adjusted, validate_prices


def test_daily_return_formula():
    p = pd.Series([100.0, 110.0, 99.0])
    r = ind.daily_return(p)
    assert np.isnan(r.iloc[0])
    assert r.iloc[1] == pytest.approx(0.10)
    assert r.iloc[2] == pytest.approx(99 / 110 - 1)


def test_sma_window_and_value():
    p = pd.Series(np.arange(1, 251, dtype=float))
    s = ind.sma(p, 200)
    assert s.iloc[:199].isna().all()
    assert s.iloc[-1] == pytest.approx(np.arange(51, 251).mean())


def test_rsi_matches_stockcharts_reference():
    # ตัวอย่างอ้างอิง StockCharts: avg gain 0.2386 / avg loss 0.0999 -> RSI 70.46
    # (StockCharts ปัดค่าเฉลี่ยเป็น 0.24/0.10 ก่อนหาร จึงแสดง 70.53)
    p = pd.Series([44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42,
                   45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28])
    r = ind.rsi_wilder(p, 14)
    assert r.iloc[:14].isna().all()
    assert r.iloc[14] == pytest.approx(70.46, abs=0.01)


def test_rsi_extremes():
    assert ind.rsi_wilder(pd.Series(np.arange(1, 40.0))).iloc[-1] == pytest.approx(100)
    assert ind.rsi_wilder(pd.Series(np.arange(40, 1.0, -1))).iloc[-1] == pytest.approx(0)


def test_compute_all_uses_config_table():
    cfg = pd.DataFrame({"indicator_id": [1, 2], "indicator_code": ["SMA_5", "RSI_3"],
                        "indicator_type": ["SMA", "RSI"], "window_size": [5, 3]})
    wide = ind.compute_all(make_prices(30), cfg)
    assert list(wide.columns) == ["SMA_5", "RSI_3"]
    assert wide["SMA_5"].notna().sum() == 26


def test_validation_rejects_bad_rows():
    df = make_prices(10)
    df.loc[1, "close"] = np.nan                                  # ค่าว่าง
    df = pd.concat([df, df.iloc[[2]]])                           # ซ้ำ
    df.iloc[3, df.columns.get_loc("high")] = 1.0                 # High ต่ำกว่า Close
    df.iloc[4, df.columns.get_loc("volume")] = -5                # Volume ติดลบ
    clean, rep = validate_prices(df)
    assert (rep.missing, rep.duplicate, rep.invalid) == (1, 1, 2)
    assert len(clean) == 7 and not clean["trade_date"].duplicated().any()


def test_validation_warns_on_abnormal_move():
    df = make_prices(6)
    df.loc[4, ["open", "high", "low", "close", "adj_close"]] *= 2
    _, rep = validate_prices(df)
    assert rep.warnings


def test_adjusted_history_detection():
    old = make_prices(10)
    assert not history_was_adjusted(old, old.copy(), 1e-4)
    new = old.copy()
    new["adj_close"] *= 0.99                                     # จำลองการจ่ายปันผล
    assert history_was_adjusted(old, new, 1e-4)
