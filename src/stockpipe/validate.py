"""Validate: ตรวจสอบความถูกต้องของข้อมูล (Data Validation) ก่อนบันทึกลงคลังข้อมูล"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .config import ABNORMAL_MOVE
from .extract import PRICE_COLS

NUM_COLS = ["open", "high", "low", "close", "adj_close", "volume"]


@dataclass
class ValidationReport:
    rows_in: int = 0
    missing: int = 0
    duplicate: int = 0
    invalid: int = 0
    warnings: list[str] = field(default_factory=list)

    @property
    def rejected(self) -> int:
        return self.missing + self.duplicate + self.invalid

    @property
    def rows_out(self) -> int:
        return self.rows_in - self.rejected

    def summary(self) -> str:
        s = (f"รับ {self.rows_in} แถว ผ่าน {self.rows_out} แถว "
             f"(ค่าว่าง {self.missing}, ซ้ำ {self.duplicate}, ไม่สมเหตุสมผล {self.invalid})")
        if self.warnings:
            s += " | เตือน: " + "; ".join(self.warnings)
        return s


def validate_prices(df: pd.DataFrame) -> tuple[pd.DataFrame, ValidationReport]:
    rep = ValidationReport(rows_in=len(df))
    df = df.copy()
    df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.normalize()
    for c in NUM_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # 1) ค่าว่าง
    missing = df[PRICE_COLS].isna().any(axis=1)
    rep.missing = int(missing.sum())
    df = df[~missing]

    # 2) ข้อมูลซ้ำ (วันเดียวกัน) เก็บแถวล่าสุด
    dup = df.duplicated(subset=["trade_date"], keep="last")
    rep.duplicate = int(dup.sum())
    df = df[~dup]

    # 3) ความสมเหตุสมผลของราคา
    eps = 1e-9
    invalid = (
        (df[["open", "high", "low", "close", "adj_close"]] <= 0).any(axis=1)
        | (df["volume"] < 0)
        | (df["high"] + eps < df[["open", "close", "low"]].max(axis=1))
        | (df["low"] - eps > df[["open", "close", "high"]].min(axis=1))
        | (df["trade_date"].dt.dayofweek >= 5)
    )
    rep.invalid = int(invalid.sum())
    df = df[~invalid].sort_values("trade_date")

    # 4) ราคาเปลี่ยนผิดปกติ: เตือนเท่านั้น
    move = df["adj_close"].pct_change().abs()
    for d in df.loc[move > ABNORMAL_MOVE, "trade_date"]:
        rep.warnings.append(f"{d.date()} ราคาเปลี่ยนเกิน {ABNORMAL_MOVE:.0%}")

    df["volume"] = df["volume"].round().astype("int64")
    return df.reset_index(drop=True), rep


def history_was_adjusted(existing: pd.DataFrame, fresh: pd.DataFrame, tolerance: float) -> bool:
    """เทียบ Adjusted Close ช่วงที่ซ้อนกัน ถ้าต่างกัน แปลว่าเกิดแตกพาร์/ปันผล ต้องโหลดย้อนหลังใหม่"""
    if existing.empty or fresh.empty:
        return False
    m = existing.merge(fresh, on="trade_date", suffixes=("_old", "_new"))
    if m.empty:
        return False
    rel = (m["adj_close_old"] - m["adj_close_new"]).abs() / m["adj_close_old"].abs()
    return bool((rel > tolerance).any())
