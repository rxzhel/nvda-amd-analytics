"""ไปป์ไลน์หลัก: Extract -> Validate -> Load (raw + Star Schema) -> Indicators -> Signals -> Notify -> Backup

รันด้วย:
    python -m stockpipe.pipeline                       # อัปเดตรายวัน (upsert)
    python -m stockpipe.pipeline --mode backfill       # เติมข้อมูลย้อนหลัง 5 ปีใหม่ทั้งหมด
    python -m stockpipe.pipeline --mode backfill --start 2022-01-01
"""
from __future__ import annotations

import argparse
import os
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pandas as pd

from . import backup, db, indicators, signals
from .config import ADJ_TOLERANCE, HISTORY_YEARS, OVERLAP_DAYS, Settings
from .extract import Fetcher, fetch_with_retry, fetch_yahoo, simulated_failure
from .notify import send_telegram
from .validate import history_was_adjusted, validate_prices

TH = timezone(timedelta(hours=7))


def history_start(today: datetime | None = None) -> str:
    today = today or datetime.now(timezone.utc)
    return (today - timedelta(days=365 * HISTORY_YEARS + 2)).strftime("%Y-%m-%d")


def process_stock(conn, cfg: Settings, run_id, stock, ind_cfg, rules, fetch: Fetcher) -> dict:
    """ประมวลผลหุ้น 1 ตัว คืนผลสรุปสำหรับข้อความแจ้งเตือน"""
    sid, ticker = int(stock.stock_id), stock.ticker
    last = db.last_trade_date(conn, sid)
    full = cfg.mode == "backfill" or last is None
    start = (cfg.backfill_start or history_start()) if full else \
        (pd.Timestamp(last) - pd.Timedelta(days=OVERLAP_DAYS)).strftime("%Y-%m-%d")

    # 1) Extract
    try:
        raw = fetch_with_retry(fetch, ticker, start)
    except Exception as exc:  # noqa: BLE001
        db.log(conn, run_id, ticker, "extract", "FAILED", message=str(exc))
        return {"ticker": ticker, "ok": False, "error": str(exc)}
    db.insert_raw(conn, run_id, ticker, raw)
    db.log(conn, run_id, ticker, "extract", "SUCCESS", fetched=len(raw), message=f"start={start}")

    # 2) Validate
    clean, rep = validate_prices(raw)
    db.log(conn, run_id, ticker, "validate", "WARNING" if rep.warnings or rep.rejected else "SUCCESS",
           fetched=rep.rows_in, rejected=rep.rejected, message=rep.summary())
    print(f"  validate: {rep.summary()}")

    # 3) ตรวจการปรับราคาย้อนหลัง (แตกพาร์/ปันผล)
    if not full:
        existing = db.stock_prices(conn, sid, since=start)
        if history_was_adjusted(existing, clean, ADJ_TOLERANCE):
            print("  ตรวจพบการปรับราคาย้อนหลัง -> โหลดข้อมูลย้อนหลัง 5 ปีใหม่")
            db.log(conn, run_id, ticker, "load", "WARNING",
                   message="Adjusted Close ถูกปรับย้อนหลัง (แตกพาร์/ปันผล) โหลดย้อนหลังใหม่ทั้งหมด")
            full = True
            raw = fetch_with_retry(fetch, ticker, cfg.backfill_start or history_start())
            db.insert_raw(conn, run_id, ticker, raw)
            clean, rep = validate_prices(raw)

    # 4) Load (Star Schema)
    if full:
        db.delete_stock_history(conn, sid)
    added = db.upsert_prices(conn, sid, clean, run_id)
    latest = clean["trade_date"].max().date() if not clean.empty else None
    conn.commit()
    db.log(conn, run_id, ticker, "load", "SUCCESS", loaded=added, latest_date=latest,
           message=f"เพิ่มใหม่ {added} แถว" + (" (โหลดย้อนหลังทั้งหมด)" if full else ""))

    # 5) Indicators (คำนวณใหม่ทั้งประวัติของหุ้นนี้ ใช้เวลาไม่ถึงวินาที)
    hist = db.stock_prices(conn, sid)
    wide = indicators.compute_all(hist, ind_cfg)
    n_ind = db.replace_indicators(conn, sid, wide, ind_cfg)
    conn.commit()
    db.log(conn, run_id, ticker, "indicators", "SUCCESS", loaded=n_ind)

    # 6) Signals
    new_sigs = []
    for sig in signals.evaluate(wide, rules):
        if db.insert_signal(conn, sid, sig, run_id):
            new_sigs.append(sig)
    conn.commit()
    db.log(conn, run_id, ticker, "signals", "SUCCESS", loaded=len(new_sigs),
           message=", ".join(s.rule_code for s in new_sigs) or "ไม่มีสัญญาณใหม่")

    h = hist.set_index("trade_date")["adj_close"]
    chg = float(h.iloc[-1] / h.iloc[-2] - 1) if len(h) >= 2 else float("nan")
    return {"ticker": ticker, "ok": True, "added": added, "latest": latest,
            "close": float(hist["close"].iloc[-1]), "change": chg,
            "rsi": float(wide["RSI_14"].iloc[-1]) if "RSI_14" in wide and pd.notna(wide["RSI_14"].iloc[-1]) else None,
            "signals": new_sigs, "warnings": rep.warnings}


def build_message(cfg: Settings, results: list[dict], status: str) -> str:
    now = datetime.now(TH)
    icon = {"SUCCESS": "✅", "PARTIAL": "⚠️", "FAILED": "❌"}[status]
    lines = [f"📊 NVDA/AMD Pipeline {icon} {status}",
             f"{now:%Y-%m-%d %H:%M} น. (เวลาไทย) · โหมด {cfg.mode}", ""]
    for r in results:
        if not r["ok"]:
            lines.append(f"❌ {r['ticker']}: ดึงข้อมูลไม่สำเร็จ ({r['error'][:150]})")
            continue
        rsi = f" · RSI {r['rsi']:.1f}" if r.get("rsi") is not None else ""
        lines.append(f"• {r['ticker']} ปิด {r['close']:,.2f} USD ({r['change']:+.2%}){rsi} "
                     f"· ข้อมูลวันที่ {r['latest']} · ใหม่ {r['added']} แถว")
    sigs = [(r["ticker"], s) for r in results if r["ok"] for s in r["signals"]]
    lines.append("")
    if sigs:
        lines.append("สัญญาณทางเทคนิค:")
        lines += [f"🔔 {t}: {s.message}" + (f" (ค่า {s.value:.2f})" if s.value is not None else "")
                  for t, s in sigs]
    else:
        lines.append("ไม่มีสัญญาณทางเทคนิคใหม่")
    if status != "SUCCESS":
        lines.append("แดชบอร์ดยังแสดงข้อมูลล่าสุดที่บันทึกไว้ในฐานข้อมูลได้ตามปกติ")
    lines.append("(เพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน)")
    return "\n".join(lines)


def run(cfg: Settings, fetch: Fetcher | None = None, do_backup: bool = True) -> int:
    fetch = fetch or (simulated_failure if cfg.simulate_api_failure else fetch_yahoo)
    with db.connect(cfg.database_url) as conn:
        run_id = db.start_run(conn, cfg.trigger_type, cfg.mode, cfg.github_run_id)
        print(f"run_id={run_id} mode={cfg.mode} trigger={cfg.trigger_type}")
        results: list[dict] = []
        try:
            stocks = db.active_stocks(conn)
            ind_cfg = db.active_indicators(conn)
            rules = db.active_rules(conn)
            for stock in stocks.itertuples():
                print(f"▶ {stock.ticker}")
                try:
                    results.append(process_stock(conn, cfg, run_id, stock, ind_cfg, rules, fetch))
                except Exception as exc:  # noqa: BLE001
                    conn.rollback()
                    db.log(conn, run_id, stock.ticker, "load", "FAILED", message=repr(exc))
                    results.append({"ticker": stock.ticker, "ok": False, "error": repr(exc)})
            n_fail = sum(not r["ok"] for r in results)
            status = "SUCCESS" if n_fail == 0 else ("FAILED" if n_fail == len(results) else "PARTIAL")
        except Exception as exc:  # noqa: BLE001
            conn.rollback()
            status = "FAILED"
            results.append({"ticker": "-", "ok": False, "error": repr(exc)})

        if do_backup:
            try:
                counts = backup.export_csv(conn)
                db.log(conn, run_id, None, "backup", "SUCCESS", message=str(counts))
            except Exception as exc:  # noqa: BLE001
                conn.rollback()
                db.log(conn, run_id, None, "backup", "FAILED", message=repr(exc))

        msg = build_message(cfg, results, status)
        print(msg)
        if status != "SUCCESS" or cfg.notify_every_run or any(r.get("signals") for r in results):
            sent = send_telegram(cfg.telegram_token, cfg.telegram_chat_id, msg)
            db.log(conn, run_id, None, "notify", "SUCCESS" if sent else "SKIPPED")
            if sent:
                db.mark_notified(conn, run_id)
        db.finish_run(conn, run_id, status, "; ".join(r.get("error", "") for r in results if not r["ok"])
                      or "ok")
    return 0 if status == "SUCCESS" else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="NVDA/AMD data pipeline")
    ap.add_argument("--mode", choices=["daily", "backfill"])
    ap.add_argument("--start", help="วันที่เริ่ม (YYYY-MM-DD) สำหรับ backfill")
    ap.add_argument("--no-backup", action="store_true")
    args = ap.parse_args(argv)
    cfg = Settings.from_env()
    if args.mode:
        cfg = replace(cfg, mode=args.mode)
    if args.start:
        cfg = replace(cfg, backfill_start=args.start)
    return run(cfg, do_backup=not args.no_backup)


if __name__ == "__main__":
    sys.exit(main())
