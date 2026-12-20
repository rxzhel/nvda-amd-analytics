"""การเชื่อมต่อและคำสั่ง SQL กับ PostgreSQL (Supabase)"""
from __future__ import annotations

import uuid
from contextlib import contextmanager

import pandas as pd
import psycopg2
import psycopg2.extras

psycopg2.extras.register_uuid()


@contextmanager
def connect(url: str):
    conn = psycopg2.connect(url, connect_timeout=30, application_name="stockpipe")
    try:
        yield conn
    finally:
        conn.close()


def query_df(conn, sql: str, params=None) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


# ------------------------------------------------------------------ ops (Audit Log)
def start_run(conn, trigger_type: str, mode: str, github_run_id: str | None) -> uuid.UUID:
    run_id = uuid.uuid4()
    with conn.cursor() as cur:
        cur.execute("INSERT INTO ops.pipeline_run (run_id, trigger_type, mode, github_run_id) "
                    "VALUES (%s, %s, %s, %s)", (run_id, trigger_type, mode, github_run_id))
    conn.commit()
    return run_id


def finish_run(conn, run_id, status: str, message: str) -> None:
    with conn.cursor() as cur:
        cur.execute("UPDATE ops.pipeline_run SET status=%s, message=%s, finished_at=now() "
                    "WHERE run_id=%s", (status, message[:2000], run_id))
    conn.commit()


def log(conn, run_id, ticker, step, status, *, fetched=None, loaded=None, rejected=None,
        latest_date=None, message=None) -> None:
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO ops.pipeline_log
            (run_id, ticker, step, status, rows_fetched, rows_loaded, rows_rejected, latest_date, message)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (run_id, ticker, step, status, fetched, loaded, rejected, latest_date,
                     (message or "")[:2000] or None))
    conn.commit()


# ------------------------------------------------------------------ config tables
def active_stocks(conn) -> pd.DataFrame:
    return query_df(conn, "SELECT stock_id, ticker, company_name, is_benchmark FROM mart.dim_stock "
                          "WHERE is_active ORDER BY stock_id")


def active_indicators(conn) -> pd.DataFrame:
    return query_df(conn, "SELECT indicator_id, indicator_code, indicator_type, window_size "
                          "FROM mart.dim_indicator WHERE is_active ORDER BY indicator_id")


def active_rules(conn) -> pd.DataFrame:
    return query_df(conn, "SELECT rule_id, rule_code, rule_type, indicator_code, operator, threshold, "
                          "compare_indicator_code, direction, message_th "
                          "FROM mart.dim_signal_rule WHERE is_active ORDER BY rule_id")


# ------------------------------------------------------------------ prices
def stock_prices(conn, stock_id: int, since=None) -> pd.DataFrame:
    sql = ("SELECT d.full_date AS trade_date, f.open, f.high, f.low, f.close, f.adj_close, f.volume "
           "FROM mart.fact_stock_price f JOIN mart.dim_date d USING (date_id) WHERE f.stock_id=%s")
    params: list = [stock_id]
    if since is not None:
        sql += " AND d.full_date >= %s"
        params.append(since)
    df = query_df(conn, sql + " ORDER BY d.full_date", params)
    if not df.empty:
        df["trade_date"] = pd.to_datetime(df["trade_date"])
    return df


def last_trade_date(conn, stock_id: int):
    with conn.cursor() as cur:
        cur.execute("SELECT max(d.full_date) FROM mart.fact_stock_price f JOIN mart.dim_date d "
                    "USING (date_id) WHERE f.stock_id=%s", (stock_id,))
        return cur.fetchone()[0]


def insert_raw(conn, run_id, ticker: str, df: pd.DataFrame) -> None:
    rows = [(run_id, ticker, r.trade_date.date(), _f(r.open), _f(r.high), _f(r.low), _f(r.close),
             _f(r.adj_close), None if pd.isna(r.volume) else int(r.volume)) for r in df.itertuples()]
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, """INSERT INTO raw.stock_price
            (run_id, ticker, trade_date, open, high, low, close, adj_close, volume) VALUES %s""", rows)


def upsert_dates(conn, dates) -> None:
    rows = []
    for d in sorted({pd.Timestamp(x).normalize() for x in dates}):
        rows.append((int(d.strftime("%Y%m%d")), d.date(), d.day, d.isoweekday(), d.month,
                     d.strftime("%B"), (d.month - 1) // 3 + 1, d.year))
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, """INSERT INTO mart.dim_date
            (date_id, full_date, day, day_of_week, month, month_name, quarter, year) VALUES %s
            ON CONFLICT (date_id) DO NOTHING""", rows)


def upsert_prices(conn, stock_id: int, df: pd.DataFrame, run_id) -> int:
    """เพิ่มแถวใหม่ และอัปเดตแถวเดิมที่เปลี่ยน (Upsert) คืนจำนวนแถวที่เพิ่มใหม่"""
    if df.empty:
        return 0
    upsert_dates(conn, df["trade_date"])
    rows = [(int(r.trade_date.strftime("%Y%m%d")), stock_id, float(r.open), float(r.high), float(r.low),
             float(r.close), float(r.adj_close), int(r.volume), run_id) for r in df.itertuples()]
    with conn.cursor() as cur:
        result = psycopg2.extras.execute_values(cur, """INSERT INTO mart.fact_stock_price
            (date_id, stock_id, open, high, low, close, adj_close, volume, run_id) VALUES %s
            ON CONFLICT (stock_id, date_id) DO UPDATE SET
              open=EXCLUDED.open, high=EXCLUDED.high, low=EXCLUDED.low, close=EXCLUDED.close,
              adj_close=EXCLUDED.adj_close, volume=EXCLUDED.volume, run_id=EXCLUDED.run_id,
              loaded_at=now()
            RETURNING (xmax = 0)""", rows, page_size=1000, fetch=True)
    return sum(1 for (inserted,) in result if inserted)


def delete_stock_history(conn, stock_id: int) -> None:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM mart.fact_indicator WHERE stock_id=%s", (stock_id,))
        cur.execute("DELETE FROM mart.fact_stock_price WHERE stock_id=%s", (stock_id,))


def replace_indicators(conn, stock_id: int, wide: pd.DataFrame, indicators: pd.DataFrame) -> int:
    ids = dict(zip(indicators["indicator_code"], indicators["indicator_id"]))
    rows = []
    for d, rec in wide.iterrows():
        did = int(pd.Timestamp(d).strftime("%Y%m%d"))
        for code, v in rec.items():
            if pd.notna(v):
                rows.append((did, stock_id, int(ids[code]), float(v)))
    with conn.cursor() as cur:
        cur.execute("DELETE FROM mart.fact_indicator WHERE stock_id=%s", (stock_id,))
        psycopg2.extras.execute_values(cur, "INSERT INTO mart.fact_indicator "
                                            "(date_id, stock_id, indicator_id, value) VALUES %s",
                                       rows, page_size=5000)
    return len(rows)


def insert_signal(conn, stock_id: int, sig, run_id) -> bool:
    """คืน True ถ้าเป็นสัญญาณใหม่ (ยังไม่เคยบันทึก)"""
    with conn.cursor() as cur:
        cur.execute("""INSERT INTO mart.fact_signal (date_id, stock_id, rule_id, value, message, run_id)
                       VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (date_id, stock_id, rule_id) DO NOTHING
                       RETURNING signal_id""",
                    (int(sig.trade_date.strftime("%Y%m%d")), stock_id, sig.rule_id, sig.value,
                     sig.message, run_id))
        return cur.fetchone() is not None


def mark_notified(conn, run_id) -> None:
    with conn.cursor() as cur:
        cur.execute("UPDATE mart.fact_signal SET notified_at=now() WHERE run_id=%s AND notified_at IS NULL",
                    (run_id,))
    conn.commit()


def _f(x):
    return None if pd.isna(x) else float(x)
