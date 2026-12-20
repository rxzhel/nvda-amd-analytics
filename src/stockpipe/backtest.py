"""โมดูลทดสอบกลยุทธ์ย้อนหลัง (Backtesting) วัตถุประสงค์ข้อ 3

กลยุทธ์: Moving Average Crossover (แนวคิดของ Brock et al., 1992) แบบ Long-only
  - ถือหุ้นในวัน t เมื่อ SMA_fast > SMA_slow ณ ราคาปิดวัน t-1 (ใช้ข้อมูลเมื่อวานตัดสินใจวันนี้
    จึงไม่มี look-ahead bias)
  - ไม่ถือหุ้น (ถือเงินสด ผลตอบแทน 0) เมื่อ SMA_fast <= SMA_slow
  - หักต้นทุนการซื้อขายทุกครั้งที่สถานะเปลี่ยน (cost_bps ต่อการซื้อหรือขาย 1 ครั้ง)
เทียบกับ Buy & Hold ในช่วงเวลาเดียวกัน (เริ่มวันที่ SMA_slow คำนวณได้)
ผลการทดสอบย้อนหลังไม่รับประกันผลตอบแทนในอนาคต
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import metrics
from .indicators import sma


@dataclass
class BacktestResult:
    equity: pd.DataFrame        # index=date: strategy, buy_hold (เริ่ม 1.0), position
    trades: pd.DataFrame        # entry_date, exit_date, entry_price, exit_price, return
    summary: pd.DataFrame       # แถว = Strategy / Buy & Hold


def sma_crossover(price: pd.Series, fast: int = 50, slow: int = 200,
                  cost_bps: float = 0.0, risk_free: float = 0.0) -> BacktestResult:
    if fast >= slow:
        raise ValueError("fast ต้องน้อยกว่า slow")
    p = price.dropna().sort_index().astype(float)
    f, s = sma(p, fast), sma(p, slow)
    valid = s.notna()
    if valid.sum() < 2:
        raise ValueError(f"ข้อมูลไม่พอสำหรับ SMA {slow} วัน")
    p, f, s = p[valid], f[valid], s[valid]

    signal = (f > s).astype(int)                 # สถานะที่ต้องการ ณ ราคาปิดวัน t
    position = signal.shift(1).fillna(0)         # ถือจริงในวัน t+1
    r = p.pct_change().fillna(0)
    turnover = position.diff().abs().fillna(position.iloc[0])
    strat_r = position * r - turnover * cost_bps / 10_000

    equity = pd.DataFrame({
        "strategy": (1 + strat_r).cumprod(),
        "buy_hold": p / p.iloc[0],
        "position": position,
    })

    # รายการซื้อขาย
    trades, entry = [], None
    for d, pos, prev in zip(position.index, position, position.shift(1).fillna(0)):
        if pos == 1 and prev == 0:
            entry = d
        elif pos == 0 and prev == 1 and entry is not None:
            exit_d = d
            trades.append((entry, exit_d))
            entry = None
    if entry is not None:
        trades.append((entry, None))
    rows = []
    for en, ex in trades:
        ep = p.shift(1).loc[en]                  # ซื้อ ณ ราคาปิดวันที่เกิดสัญญาณ
        xp = p.shift(1).loc[ex] if ex is not None else p.iloc[-1]
        rows.append({"entry_date": en, "exit_date": ex, "entry_price": ep, "exit_price": xp,
                     "return": xp / ep - 1, "status": "ปิดแล้ว" if ex is not None else "ยังถืออยู่"})
    trades_df = pd.DataFrame(rows, columns=["entry_date", "exit_date", "entry_price",
                                            "exit_price", "return", "status"])

    def _row(name: str, eq: pd.Series) -> dict:
        m = metrics.summary(eq, risk_free)
        return {"strategy": name, **m}

    summ = pd.DataFrame([
        {**_row(f"SMA {fast}/{slow} Crossover", equity["strategy"]),
         "trades": len(trades_df),
         "win_rate": float((trades_df["return"] > 0).mean()) if len(trades_df) else float("nan"),
         "time_in_market": float(position.mean())},
        {**_row("Buy & Hold", equity["buy_hold"]), "trades": 1, "win_rate": float("nan"),
         "time_in_market": 1.0},
    ]).set_index("strategy")
    return BacktestResult(equity=equity, trades=trades_df, summary=summ)
