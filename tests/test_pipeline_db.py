"""ทดสอบไปป์ไลน์กับฐานข้อมูล PostgreSQL จริง (Integration / Functional Testing หัวข้อ 10.2)
ต้องตั้ง TEST_DATABASE_URL ไปยังฐานข้อมูลทดสอบ (จะลบ schema raw/mart/ops แล้วสร้างใหม่)"""
import os
from dataclasses import replace

import pandas as pd
import psycopg2
import pytest

from fakedata import FakeYahoo
from stockpipe import backup, config, db, pipeline
from stockpipe.config import Settings

URL = os.getenv("TEST_DATABASE_URL")
pytestmark = [pytest.mark.db, pytest.mark.skipif(not URL, reason="ไม่ได้ตั้ง TEST_DATABASE_URL")]
SQL = config.ROOT / "sql"


@pytest.fixture()
def cfg(tmp_path, monkeypatch):
    conn = psycopg2.connect(URL)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("DROP SCHEMA IF EXISTS raw, mart, ops CASCADE")
        for f in ["01_schema.sql", "02_seed.sql"]:
            cur.execute((SQL / f).read_text(encoding="utf-8"))
    conn.close()
    monkeypatch.setattr(config, "BACKUP_DIR", tmp_path / "backup")
    monkeypatch.setattr("stockpipe.extract.time.sleep", lambda s: None)
    monkeypatch.setattr("stockpipe.extract.RETRY_BASE_SECONDS", 0)
    return Settings(database_url=URL, telegram_token=None, telegram_chat_id=None, mode="daily",
                    backfill_start=None, simulate_api_failure=False, notify_every_run=True,
                    trigger_type="local", github_run_id=None)


def scalar(sql):
    with db.connect(URL) as conn, conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchone()[0]


def test_initial_load_then_incremental_upsert(cfg):
    fy = FakeYahoo(1260)
    assert pipeline.run(cfg, fetch=fy) == 0
    assert scalar("SELECT count(*) FROM mart.fact_stock_price") == 2 * len(
        fy.data["NVDA"][fy.data["NVDA"]["trade_date"] >= pipeline.history_start()])
    n0 = scalar("SELECT count(*) FROM mart.fact_stock_price")
    # วันถัดไปมีข้อมูลเพิ่ม 1 วัน -> เพิ่มแค่ 1 แถวต่อหุ้น และดึงซ้อนย้อนหลังแค่ ~10 วัน
    for t, d in fy.data.items():
        nxt = d.tail(1).assign(trade_date=d["trade_date"].max() + pd.offsets.BDay(1))
        fy.data[t] = pd.concat([d, nxt], ignore_index=True)
    assert pipeline.run(cfg, fetch=fy) == 0
    assert scalar("SELECT count(*) FROM mart.fact_stock_price") == n0 + 2
    assert scalar("SELECT sum(rows_loaded) FROM ops.pipeline_log l JOIN ops.pipeline_run r USING (run_id) "
                  "WHERE l.step='load' AND r.started_at=(SELECT max(started_at) FROM ops.pipeline_run)") == 2
    assert scalar("SELECT count(DISTINCT indicator_code) FROM mart.v_indicator_long") == 5
    assert (config.BACKUP_DIR / backup.PRICES_CSV).exists()


def test_inactive_stock_is_skipped_and_new_stock_added_without_code(cfg):
    fy = FakeYahoo(400)
    with db.connect(URL) as conn, conn.cursor() as cur:
        cur.execute("UPDATE mart.dim_stock SET is_active = true WHERE ticker = '^GSPC'")
        conn.commit()
    assert pipeline.run(cfg, fetch=fy) == 0
    assert scalar("SELECT count(DISTINCT ticker) FROM mart.v_price_daily") == 3


def test_adjusted_close_change_triggers_full_reload(cfg):
    fy = FakeYahoo(600)
    pipeline.run(cfg, fetch=fy)
    fy.data["NVDA"]["adj_close"] *= 0.98                      # ปันผล: ราคาย้อนหลังถูกปรับทั้งชุด
    fy.data["NVDA"]["low"] = fy.data["NVDA"][["low", "adj_close"]].min(axis=1)
    assert pipeline.run(cfg, fetch=fy) == 0
    db_adj = scalar("SELECT adj_close FROM mart.v_price_daily WHERE ticker='NVDA' ORDER BY trade_date LIMIT 1")
    assert db_adj == pytest.approx(fy.data["NVDA"]["adj_close"].iloc[0])
    assert scalar("SELECT count(*) FROM ops.pipeline_log WHERE message LIKE 'Adjusted Close ถูกปรับ%'") == 1


def test_api_failure_keeps_existing_data_and_marks_failed(cfg):
    fy = FakeYahoo(300)
    pipeline.run(cfg, fetch=fy)
    before = scalar("SELECT count(*) FROM mart.fact_stock_price")
    rc = pipeline.run(replace(cfg, simulate_api_failure=True))
    assert rc == 1
    assert scalar("SELECT status FROM ops.pipeline_run ORDER BY started_at DESC LIMIT 1") == "FAILED"
    assert scalar("SELECT count(*) FROM mart.fact_stock_price") == before
    assert scalar("SELECT latest_data_date FROM ops.v_latest_status") is not None


def test_restore_from_csv(cfg):
    import importlib.util
    fy = FakeYahoo(300)
    pipeline.run(cfg, fetch=fy)
    before = scalar("SELECT count(*) FROM mart.fact_stock_price")
    with db.connect(URL) as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE mart.fact_indicator, mart.fact_signal, mart.fact_stock_price")
        conn.commit()
    spec = importlib.util.spec_from_file_location("restore", config.ROOT / "scripts" / "restore_from_csv.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    os.environ["DATABASE_URL"] = URL
    assert mod.main([]) == 0
    assert scalar("SELECT count(*) FROM mart.fact_stock_price") == before
    assert scalar("SELECT count(*) FROM mart.fact_indicator") > 0
