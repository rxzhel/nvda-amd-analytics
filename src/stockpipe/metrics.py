"""ตัวชี้วัดผลตอบแทนและความเสี่ยง (หัวข้อ 6.2 และ 8.4) ใช้ร่วมกันระหว่างไปป์ไลน์ แดชบอร์ด และการทดสอบ

นิยามที่ใช้ (ทุกตัวคำนวณจาก Adjusted Close):
  Daily Return        r_t = P_t / P_{t-1} - 1
  Cumulative Return   P_last / P_first - 1
  YTD Return          P_last / (ราคาปิดวันทำการสุดท้ายของปีก่อน) - 1
  Annualized Return   (1 + Cumulative)^(252 / จำนวนวันผลตอบแทน) - 1
  Annualized Vol.     SD(r, ตัวอย่าง n-1) x sqrt(252)            = STDEV.S(r)*SQRT(252) ใน Excel
  Sharpe Ratio        (mean(r) x 252 - Rf) / (SD(r) x sqrt(252))  Rf = อัตราผลตอบแทนปราศจากความเสี่ยงต่อปี
  Drawdown_t          P_t / max(P_0..P_t) - 1
  Maximum Drawdown    min(Drawdown_t)
  Correlation         Pearson ของผลตอบแทนรายวันในวันที่ตรงกัน      = CORREL() ใน Excel
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .config import TRADING_DAYS


def returns(price: pd.Series) -> pd.Series:
    return (price / price.shift(1) - 1).dropna()


def cumulative_return(price: pd.Series) -> float:
    p = price.dropna()
    return float(p.iloc[-1] / p.iloc[0] - 1) if len(p) >= 2 else float("nan")


def cumulative_series(price: pd.Series, base: float = 100.0) -> pd.Series:
    """ผลตอบแทนสะสมปรับฐาน (เช่น ฐาน 100 สำหรับแดชบอร์ดหน้า 4)"""
    p = price.dropna()
    return p / p.iloc[0] * base


def ytd_return(price: pd.Series, as_of: pd.Timestamp | None = None) -> float:
    p = price.dropna().sort_index()
    if p.empty:
        return float("nan")
    as_of = pd.Timestamp(as_of or p.index[-1])
    p = p[p.index <= as_of]
    prev_year = p[p.index < pd.Timestamp(year=as_of.year, month=1, day=1)]
    base = prev_year.iloc[-1] if not prev_year.empty else p[p.index.year == as_of.year].iloc[0]
    return float(p.iloc[-1] / base - 1)


def annualized_return(price: pd.Series) -> float:
    p = price.dropna()
    n = len(p) - 1
    if n < 1:
        return float("nan")
    return float((p.iloc[-1] / p.iloc[0]) ** (TRADING_DAYS / n) - 1)


def annualized_volatility(price: pd.Series) -> float:
    r = returns(price)
    return float(r.std(ddof=1) * math.sqrt(TRADING_DAYS)) if len(r) >= 2 else float("nan")


def sharpe_ratio(price: pd.Series, risk_free: float = 0.0) -> float:
    r = returns(price)
    if len(r) < 2:
        return float("nan")
    sd = r.std(ddof=1)
    if sd == 0:
        return float("nan")
    return float((r.mean() * TRADING_DAYS - risk_free) / (sd * math.sqrt(TRADING_DAYS)))


def drawdown_series(price: pd.Series) -> pd.Series:
    p = price.dropna()
    return p / p.cummax() - 1


def max_drawdown(price: pd.Series) -> float:
    dd = drawdown_series(price)
    return float(dd.min()) if not dd.empty else float("nan")


def correlation(price_a: pd.Series, price_b: pd.Series) -> float:
    ra, rb = returns(price_a), returns(price_b)
    j = pd.concat([ra, rb], axis=1, join="inner").dropna()
    return float(j.iloc[:, 0].corr(j.iloc[:, 1])) if len(j) >= 3 else float("nan")


def rolling_correlation(price_a: pd.Series, price_b: pd.Series, window: int = 60) -> pd.Series:
    ra, rb = returns(price_a), returns(price_b)
    j = pd.concat([ra, rb], axis=1, join="inner").dropna()
    return j.iloc[:, 0].rolling(window, min_periods=window).corr(j.iloc[:, 1])


def period_returns(price: pd.Series, freq: str = "M") -> pd.Series:
    """ผลตอบแทนรายเดือน (M) หรือรายปี (Y) จากราคาปิดวันทำการสุดท้ายของแต่ละช่วง"""
    rule = {"M": "ME", "Y": "YE"}[freq]
    p = price.dropna().sort_index()
    ends = p.resample(rule).last().dropna()
    # ช่วงแรก: เทียบกับราคาแรกของข้อมูล
    prev = pd.concat([pd.Series([p.iloc[0]], index=[p.index[0] - pd.Timedelta(days=1)]), ends])
    return (prev / prev.shift(1) - 1).iloc[1:]


def week52_high_low(df: pd.DataFrame, as_of: pd.Timestamp | None = None) -> tuple[float, float]:
    """52-Week High/Low จากราคา High/Low ในช่วง 365 วันล่าสุด; df: index = trade_date"""
    as_of = pd.Timestamp(as_of or df.index.max())
    w = df[(df.index > as_of - pd.Timedelta(days=365)) & (df.index <= as_of)]
    return float(w["high"].max()), float(w["low"].min())


def summary(price: pd.Series, risk_free: float = 0.0) -> dict[str, float]:
    return {
        "cumulative_return": cumulative_return(price),
        "annualized_return": annualized_return(price),
        "annualized_volatility": annualized_volatility(price),
        "sharpe_ratio": sharpe_ratio(price, risk_free),
        "max_drawdown": max_drawdown(price),
    }


def safe_float(x: float) -> float | None:
    return None if x is None or (isinstance(x, float) and (math.isnan(x) or np.isinf(x))) else float(x)
