"""กู้คืนข้อมูลราคาจากไฟล์สำรอง CSV ใน GitHub Repository กลับเข้าฐานข้อมูล (หัวข้อ 10 ขั้น Testing)
ใช้เมื่อฐานข้อมูลเสียหายหรือสร้างโปรเจกต์ Supabase ใหม่:

    python scripts/restore_from_csv.py                       # ใช้ data/backup/stock_prices.csv
    python scripts/restore_from_csv.py --file path/to.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from stockpipe import backup, db, indicators  # noqa: E402
from stockpipe.config import Settings  # noqa: E402
from stockpipe.validate import validate_prices  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", type=Path, default=None)
    args = ap.parse_args(argv)
    cfg = Settings.from_env()
    df = backup.read_prices_csv(args.file)
    print(f"อ่าน {len(df)} แถวจาก {args.file or 'data/backup/' + backup.PRICES_CSV}")
    with db.connect(cfg.database_url) as conn:
        run_id = db.start_run(conn, "local", "restore", None)
        stocks = db.query_df(conn, "SELECT stock_id, ticker FROM mart.dim_stock")
        ids = dict(zip(stocks["ticker"], stocks["stock_id"]))
        ind_cfg = db.active_indicators(conn)
        for ticker, g in df.groupby("ticker"):
            if ticker not in ids:
                print(f"  ข้าม {ticker}: ไม่มีใน mart.dim_stock")
                continue
            clean, rep = validate_prices(g.drop(columns=["ticker"]))
            added = db.upsert_prices(conn, int(ids[ticker]), clean, run_id)
            wide = indicators.compute_all(db.stock_prices(conn, int(ids[ticker])), ind_cfg)
            db.replace_indicators(conn, int(ids[ticker]), wide, ind_cfg)
            conn.commit()
            db.log(conn, run_id, ticker, "load", "SUCCESS", loaded=added,
                   latest_date=clean["trade_date"].max().date(), message="กู้คืนจาก CSV")
            print(f"  {ticker}: {rep.summary()} | เพิ่มใหม่ {added} แถว")
        db.finish_run(conn, run_id, "SUCCESS", "restore from CSV")
    return 0


if __name__ == "__main__":
    sys.exit(main())
