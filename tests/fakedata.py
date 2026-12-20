"""ข้อมูลราคาจำลองสำหรับทดสอบ (ไม่ต้องต่อเน็ต)"""
import numpy as np
import pandas as pd


def make_prices(n=1300, end=None, seed=0, s0=100.0, drift=0.0008, vol=0.025):
    end = end or (pd.Timestamp.today().normalize() - pd.offsets.BDay(1))
    dates = pd.bdate_range(end=end, periods=n)
    rng = np.random.default_rng(seed)
    close = s0 * np.cumprod(1 + rng.normal(drift, vol, n))
    return pd.DataFrame({
        "trade_date": dates, "open": close * 0.995, "high": close * 1.012, "low": close * 0.988,
        "close": close, "adj_close": close, "volume": rng.integers(1_000_000, 9_000_000, n),
    })


class FakeYahoo:
    """จำลอง yfinance: เก็บข้อมูลเต็มต่อหุ้น แล้วคืนช่วงตั้งแต่ start"""
    def __init__(self, n=1300):
        self.data = {"NVDA": make_prices(n, seed=1, s0=30), "AMD": make_prices(n, seed=2, s0=140),
                     "^GSPC": make_prices(n, seed=3, s0=4500, vol=0.01)}
        self.calls = []

    def __call__(self, ticker, start):
        self.calls.append((ticker, start))
        df = self.data[ticker]
        return df[df["trade_date"] >= pd.Timestamp(start)].copy()
