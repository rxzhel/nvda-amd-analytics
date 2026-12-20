"""ตัวชี้วัดทางเทคนิค คำนวณจาก Adjusted Close รายวันเสมอ (หัวข้อ 6.2)
ชนิดตัวชี้วัดกำหนดในตาราง mart.dim_indicator จึงเพิ่มตัวชี้วัด (เช่น SMA_100) ได้โดยไม่แก้โค้ด"""
from __future__ import annotations

import numpy as np
import pandas as pd


def daily_return(price: pd.Series) -> pd.Series:
    """Simple Daily Return = (Pt / Pt-1) - 1"""
    return price / price.shift(1) - 1


def sma(price: pd.Series, window: int) -> pd.Series:
    return price.rolling(window=window, min_periods=window).mean()


def rsi_wilder(price: pd.Series, period: int = 14) -> pd.Series:
    """RSI ตามวิธีของ Wilder (1978): ค่าเฉลี่ยตั้งต้นเป็นค่าเฉลี่ยอย่างง่ายของ period วันแรก
    จากนั้น avg_t = (avg_{t-1} * (period - 1) + value_t) / period"""
    values = price.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    if len(values) <= period:
        return pd.Series(out, index=price.index)
    delta = np.diff(values)
    gain, loss = np.clip(delta, 0, None), np.clip(-delta, 0, None)
    avg_g, avg_l = gain[:period].mean(), loss[:period].mean()

    def _rsi(g: float, l: float) -> float:
        if l == 0:
            return 100.0 if g > 0 else 50.0
        return 100.0 - 100.0 / (1.0 + g / l)

    out[period] = _rsi(avg_g, avg_l)
    for i in range(period + 1, len(values)):
        avg_g = (avg_g * (period - 1) + gain[i - 1]) / period
        avg_l = (avg_l * (period - 1) + loss[i - 1]) / period
        out[i] = _rsi(avg_g, avg_l)
    return pd.Series(out, index=price.index)


def compute_indicator(price: pd.Series, indicator_type: str, window: int) -> pd.Series:
    t = indicator_type.upper()
    if t == "SMA":
        return sma(price, window)
    if t == "RSI":
        return rsi_wilder(price, window)
    if t == "RETURN":
        return price / price.shift(window) - 1
    raise ValueError(f"ไม่รู้จักชนิดตัวชี้วัด {indicator_type}")


def compute_all(prices: pd.DataFrame, indicators: pd.DataFrame) -> pd.DataFrame:
    """prices: trade_date, adj_close (หุ้นเดียว)
    indicators: indicator_id, indicator_code, indicator_type, window_size
    คืนค่า wide DataFrame: index = trade_date, columns = indicator_code"""
    p = prices.sort_values("trade_date").set_index("trade_date")["adj_close"].astype(float)
    wide = pd.DataFrame(index=p.index)
    for row in indicators.itertuples():
        wide[row.indicator_code] = compute_indicator(p, row.indicator_type, int(row.window_size))
    return wide
