"""สำรองข้อมูลเป็นไฟล์ CSV ใน GitHub Repository (ควบคุมเวอร์ชันด้วย Git) และกู้คืนกลับเข้าฐานข้อมูล"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import db
from . import config

PRICES_CSV = "stock_prices.csv"
AUDIT_CSV = "audit_log.csv"
SIGNALS_CSV = "signals.csv"


def export_csv(conn, out_dir: Path | None = None) -> dict[str, int]:
    out_dir = out_dir or config.BACKUP_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    prices = db.query_df(conn, """SELECT ticker, trade_date, open, high, low, close, adj_close, volume
                                  FROM mart.v_price_daily ORDER BY ticker, trade_date""")
    audit = db.query_df(conn, """SELECT r.run_id, r.trigger_type, r.mode, r.status AS run_status,
                                        r.started_at, r.finished_at, l.ticker, l.step, l.status,
                                        l.rows_fetched, l.rows_loaded, l.rows_rejected, l.latest_date,
                                        l.message
                                 FROM ops.pipeline_run r LEFT JOIN ops.pipeline_log l USING (run_id)
                                 ORDER BY r.started_at, l.log_id""")
    signals = db.query_df(conn, "SELECT * FROM mart.v_signal ORDER BY trade_date, ticker")
    prices.to_csv(out_dir / PRICES_CSV, index=False, float_format="%.6f")
    audit.to_csv(out_dir / AUDIT_CSV, index=False)
    signals.to_csv(out_dir / SIGNALS_CSV, index=False)
    return {PRICES_CSV: len(prices), AUDIT_CSV: len(audit), SIGNALS_CSV: len(signals)}


def read_prices_csv(path: Path | None = None) -> pd.DataFrame:
    df = pd.read_csv(path or config.BACKUP_DIR / PRICES_CSV, parse_dates=["trade_date"])
    return df
