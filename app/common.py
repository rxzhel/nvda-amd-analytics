"""ส่วนกลางของแดชบอร์ด: เชื่อมฐานข้อมูล (บัญชีอ่านอย่างเดียว) ตัวกรอง และรูปแบบกราฟ"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from stockpipe import metrics  # noqa: E402

TTL = 600  # แคชข้อมูล 10 นาที (st.cache_data ผ่าน conn.query)
COLORS = {"NVDA": "#4C8C1A", "AMD": "#C8102E", "^GSPC": "#1D6FA3"}
PALETTE = ["#1D6FA3", "#E07A1F", "#6B4C9A", "#2A9D8F"]
PERIODS = ["1 เดือน", "3 เดือน", "6 เดือน", "ตั้งแต่ต้นปี (YTD)", "1 ปี", "3 ปี", "5 ปี", "กำหนดเอง"]
DISCLAIMER = "จัดทำเพื่อการศึกษา ไม่ใช่คำแนะนำการลงทุน · ข้อมูลราคาสิ้นวันจาก Yahoo Finance"


def color(ticker: str, i: int = 0) -> str:
    return COLORS.get(ticker, PALETTE[i % len(PALETTE)])


def _conn():
    return st.connection("supabase", type="sql")


@st.cache_data(ttl=TTL, show_spinner="กำลังโหลดข้อมูลราคา...")
def load_prices() -> pd.DataFrame:
    df = _conn().query("SELECT ticker, company_name, is_benchmark, trade_date, open, high, low, close, "
                       "adj_close, volume FROM mart.v_price_daily ORDER BY ticker, trade_date", ttl=0)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    return df


@st.cache_data(ttl=TTL, show_spinner=False)
def load_indicators() -> pd.DataFrame:
    df = _conn().query("SELECT ticker, trade_date, indicator_code, value FROM mart.v_indicator_long",
                       ttl=0)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    return df.pivot_table(index=["ticker", "trade_date"], columns="indicator_code",
                          values="value").reset_index()


@st.cache_data(ttl=TTL, show_spinner=False)
def load_signals() -> pd.DataFrame:
    df = _conn().query("SELECT trade_date, ticker, rule_code, value, message FROM mart.v_signal "
                       "ORDER BY trade_date DESC", ttl=0)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    return df


@st.cache_data(ttl=TTL, show_spinner=False)
def load_status() -> pd.DataFrame:
    return _conn().query("SELECT * FROM ops.v_latest_status", ttl=0)


@st.cache_data(ttl=TTL, show_spinner=False)
def load_stocks() -> pd.DataFrame:
    return _conn().query("SELECT ticker, company_name, sector, is_benchmark FROM mart.dim_stock "
                         "WHERE is_active ORDER BY is_benchmark, stock_id", ttl=0)


# ------------------------------------------------------------------ ตัวกรองใน Sidebar
def period_range(choice: str, last: pd.Timestamp, first: pd.Timestamp,
                 custom: tuple[date, date] | None = None) -> tuple[pd.Timestamp, pd.Timestamp]:
    last = pd.Timestamp(last)
    offsets = {"1 เดือน": pd.DateOffset(months=1), "3 เดือน": pd.DateOffset(months=3),
               "6 เดือน": pd.DateOffset(months=6), "1 ปี": pd.DateOffset(years=1),
               "3 ปี": pd.DateOffset(years=3), "5 ปี": pd.DateOffset(years=5)}
    if choice in offsets:
        start = last - offsets[choice]
    elif choice.startswith("ตั้งแต่ต้นปี"):
        start = pd.Timestamp(year=last.year, month=1, day=1) - timedelta(days=1)
    else:
        a, b = custom or (first.date(), last.date())
        return pd.Timestamp(a), pd.Timestamp(b)
    return max(pd.Timestamp(start), pd.Timestamp(first)), last


def sidebar(prices: pd.DataFrame, show_ticker: bool = True):
    """คืน (ticker, start, end) ตามที่ผู้ใช้เลือก ค่าเก็บใน session_state ใช้ร่วมกันทุกหน้า"""
    stocks = load_stocks()
    tickers = [t for t in stocks["ticker"] if t in set(prices["ticker"])]
    first, last = prices["trade_date"].min(), prices["trade_date"].max()
    with st.sidebar:
        st.markdown("### ตัวกรอง")
        ticker = None
        if show_ticker:
            ticker = st.selectbox("หุ้น", tickers, key="ticker",
                                  format_func=lambda t: f"{t} · {stocks.set_index('ticker').loc[t, 'company_name']}")
        choice = st.selectbox("ช่วงเวลา", PERIODS, index=4, key="period")
        custom = None
        if choice == "กำหนดเอง":
            custom = st.date_input("เลือกช่วงวันที่", value=(last.date() - timedelta(days=365), last.date()),
                                   min_value=first.date(), max_value=last.date(), key="custom_range")
            if not isinstance(custom, (tuple, list)) or len(custom) != 2:
                custom = None
        start, end = period_range(choice, last, first, custom)
        st.caption(f"ข้อมูล {start:%d/%m/%Y} – {end:%d/%m/%Y}")
        st.divider()
        st.caption(DISCLAIMER)
    return ticker, start, end


def slice_period(df: pd.DataFrame, start, end) -> pd.DataFrame:
    return df[(df["trade_date"] >= start) & (df["trade_date"] <= end)]


def price_series(prices: pd.DataFrame, ticker: str, start=None, end=None, col: str = "adj_close") -> pd.Series:
    d = prices[prices["ticker"] == ticker]
    if start is not None:
        d = slice_period(d, start, end)
    return d.set_index("trade_date")[col].astype(float).sort_index()


# ------------------------------------------------------------------ รูปแบบ
def pct(x, digits: int = 2) -> str:
    return "–" if x is None or pd.isna(x) else f"{x * 100:+.{digits}f}%"


def pct_plain(x, digits: int = 2) -> str:
    return "–" if x is None or pd.isna(x) else f"{x * 100:.{digits}f}%"


def num(x, digits: int = 2) -> str:
    return "–" if x is None or pd.isna(x) else f"{x:,.{digits}f}"


def style_fig(fig: go.Figure, height: int = 420, legend: bool = True) -> go.Figure:
    fig.update_layout(template="plotly_white", height=height, margin=dict(l=10, r=10, t=50, b=10),
                      hovermode=fig.layout.hovermode or "x unified", showlegend=legend,
                      legend=dict(orientation="h", yanchor="top", y=-0.08, xanchor="left", x=0),
                      font=dict(family="Sarabun, Tahoma, sans-serif", size=13))
    if legend:
        fig.update_layout(margin=dict(b=60))
    return fig


def download_csv(df: pd.DataFrame, filename: str, label: str = "ดาวน์โหลด CSV") -> None:
    st.download_button(label, df.to_csv(index=False).encode("utf-8-sig"), file_name=filename,
                       mime="text/csv", key=f"dl_{filename}")


def data_status_banner() -> None:
    s = load_status()
    if s.empty:
        st.warning("ยังไม่มีประวัติการทำงานของไปป์ไลน์")
        return
    r = s.iloc[0]
    fin = pd.Timestamp(r["finished_at"])
    fin = fin.tz_convert("Asia/Bangkok") if fin.tzinfo else fin
    st.caption(f"🗓️ ข้อมูลล่าสุดวันที่ **{pd.Timestamp(r['latest_data_date']):%d/%m/%Y}** "
               f"· อัปเดตโดยไปป์ไลน์เมื่อ {fin:%d/%m/%Y %H:%M} น. ({r['trigger_type']}, {r['status']})")


__all__ = ["metrics"]
