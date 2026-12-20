"""Extract: ดึงข้อมูลราคาหุ้นรายวันจาก Yahoo Finance ผ่าน yfinance พร้อมการลองใหม่ (Retry)"""
from __future__ import annotations

import time
from typing import Callable

import pandas as pd

from .config import MAX_RETRIES, RETRY_BASE_SECONDS

PRICE_COLS = ["trade_date", "open", "high", "low", "close", "adj_close", "volume"]
Fetcher = Callable[[str, str], pd.DataFrame]


def fetch_yahoo(ticker: str, start: str) -> pd.DataFrame:
    """ดึงข้อมูลรายวันตั้งแต่ start (YYYY-MM-DD) ถึงล่าสุด
    auto_adjust=False เพื่อได้ทั้ง Close และ Adjusted Close"""
    import yfinance as yf

    raw = yf.Ticker(ticker).history(start=start, interval="1d", auto_adjust=False, actions=False)
    if raw is None or raw.empty:
        return pd.DataFrame(columns=PRICE_COLS)
    raw = raw.reset_index()
    out = pd.DataFrame({
        "trade_date": pd.to_datetime(raw["Date"]).dt.tz_localize(None).dt.normalize(),
        "open": raw["Open"], "high": raw["High"], "low": raw["Low"],
        "close": raw["Close"], "adj_close": raw["Adj Close"], "volume": raw["Volume"],
    })
    return out[PRICE_COLS]


def simulated_failure(ticker: str, start: str) -> pd.DataFrame:
    """ใช้ทดสอบกรณี API ขัดข้อง (หัวข้อ 10.2 Functional Testing)"""
    raise ConnectionError(f"[จำลอง] Yahoo Finance ไม่ตอบสนองสำหรับ {ticker}")


def fetch_with_retry(fetch: Fetcher, ticker: str, start: str,
                     retries: int = MAX_RETRIES, sleep: Callable[[float], None] = time.sleep) -> pd.DataFrame:
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            df = fetch(ticker, start)
            if df is None or df.empty:
                raise ValueError("แหล่งข้อมูลส่งข้อมูลว่างกลับมา")
            return df
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            print(f"  [{ticker}] ดึงข้อมูลครั้งที่ {attempt}/{retries} ไม่สำเร็จ: {exc}")
            if attempt < retries:
                sleep(RETRY_BASE_SECONDS * attempt)
    raise RuntimeError(f"ดึงข้อมูล {ticker} ไม่สำเร็จหลังลอง {retries} ครั้ง: {last_err}")
