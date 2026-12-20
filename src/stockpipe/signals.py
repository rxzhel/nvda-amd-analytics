"""ตรวจสัญญาณทางเทคนิคตามกฎในตาราง mart.dim_signal_rule
แจ้งเมื่อเงื่อนไข "เริ่ม" เป็นจริงในวันล่าสุด (เมื่อวานยังไม่เป็นจริง) เพื่อไม่ให้แจ้งซ้ำทุกวัน"""
from __future__ import annotations

import operator as op
from dataclasses import dataclass

import pandas as pd

OPS = {">": op.gt, "<": op.lt, ">=": op.ge, "<=": op.le}


@dataclass
class Signal:
    trade_date: pd.Timestamp
    rule_id: int
    rule_code: str
    value: float | None
    message: str


def _cond(row: pd.Series, rule) -> bool | None:
    a = row.get(rule.indicator_code)
    if a is None or pd.isna(a):
        return None
    if rule.rule_type == "THRESHOLD":
        return bool(OPS[rule.operator](a, rule.threshold))
    b = row.get(rule.compare_indicator_code)
    if b is None or pd.isna(b):
        return None
    return bool(a > b) if rule.direction == "ABOVE" else bool(a < b)


def evaluate(wide: pd.DataFrame, rules: pd.DataFrame) -> list[Signal]:
    """wide: index=trade_date, columns=indicator_code (หุ้นเดียว)"""
    w = wide.sort_index()
    if len(w) < 2:
        return []
    today, prev = w.iloc[-1], w.iloc[-2]
    out: list[Signal] = []
    for rule in rules.itertuples():
        now_c, prev_c = _cond(today, rule), _cond(prev, rule)
        if now_c and prev_c is False:
            v = today.get(rule.indicator_code)
            out.append(Signal(w.index[-1], int(rule.rule_id), rule.rule_code,
                              None if pd.isna(v) else float(v), rule.message_th))
    return out
