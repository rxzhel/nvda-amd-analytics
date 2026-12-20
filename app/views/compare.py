"""หน้า 4 NVDA vs AMD (เปรียบเทียบหลักทรัพย์)"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import common as c
from common import metrics

st.title("เปรียบเทียบหลักทรัพย์")
prices = c.load_prices()
if prices.empty:
    st.info("ยังไม่มีข้อมูลในฐานข้อมูล")
    st.stop()
_, start, end = c.sidebar(prices, show_ticker=False)
tickers = list(c.load_stocks()["ticker"])
tickers = [t for t in tickers if t in set(prices["ticker"])]
a1, a2, a3 = st.columns([1, 1, 2])
ta = a1.selectbox("หุ้นตัวที่ 1", tickers, index=tickers.index("NVDA") if "NVDA" in tickers else 0, key="cmp_a")
tb = a2.selectbox("หุ้นตัวที่ 2", tickers, index=tickers.index("AMD") if "AMD" in tickers else 1, key="cmp_b")
rf = a3.slider("Risk-free Rate ต่อปี (%)", 0.0, 10.0, 4.0, 0.25, key="cmp_rf") / 100
if ta == tb:
    st.warning("เลือกหุ้นสองตัวที่ต่างกัน")
    st.stop()

pa, pb = c.price_series(prices, ta, start, end), c.price_series(prices, tb, start, end)
common_idx = pa.index.intersection(pb.index)
pa, pb = pa.loc[common_idx], pb.loc[common_idx]

corr = metrics.correlation(pa, pb)
k = st.columns(3)
k[0].metric(f"ผลตอบแทนสะสม {ta}", c.pct(metrics.cumulative_return(pa)))
k[1].metric(f"ผลตอบแทนสะสม {tb}", c.pct(metrics.cumulative_return(pb)))
k[2].metric("Correlation ตลอดช่วง (Pearson)", c.num(corr, 3), help="สหสัมพันธ์ของผลตอบแทนรายวัน")

f = go.Figure()
for i, (t, s) in enumerate([(ta, pa), (tb, pb)]):
    f.add_trace(go.Scatter(x=s.index, y=metrics.cumulative_series(s), name=t, line=dict(color=c.color(t, i), width=2)))
f.add_hline(y=100, line_dash="dot", line_color="#888")
f.update_layout(title="ผลตอบแทนสะสมปรับฐาน 100 (Normalized)")
st.plotly_chart(c.style_fig(f, 400), width="stretch")

left, right = st.columns(2)
with left:
    rc = metrics.rolling_correlation(pa, pb, 60)
    r = go.Figure(go.Scatter(x=rc.index, y=rc, line=dict(color="#6B4C9A", width=2), name="Rolling 60 วัน"))
    r.add_hline(y=corr, line_dash="dash", line_color="#888", annotation_text=f"ตลอดช่วง {corr:.2f}")
    r.update_layout(title="Correlation แบบเคลื่อนที่ 60 วันทำการ")
    r.update_yaxes(range=[-1, 1])
    st.plotly_chart(c.style_fig(r, 380, legend=False), width="stretch")
with right:
    ra, rb = metrics.returns(pa) * 100, metrics.returns(pb) * 100
    j = pd.concat([ra, rb], axis=1, join="inner").dropna()
    j.columns = [ta, tb]
    sc = go.Figure(go.Scatter(x=j[ta], y=j[tb], mode="markers", marker=dict(size=5, opacity=0.5, color="#1D6FA3"),
                              name="วันทำการ", hovertemplate=f"{ta} %{{x:.2f}}%<br>{tb} %{{y:.2f}}%<extra></extra>"))
    if len(j) >= 3:
        slope, icpt = np.polyfit(j[ta], j[tb], 1)
        xs = np.linspace(j[ta].min(), j[ta].max(), 50)
        sc.add_trace(go.Scatter(x=xs, y=slope * xs + icpt, mode="lines", line=dict(color="#E07A1F"),
                                name=f"เส้นแนวโน้ม (slope {slope:.2f})"))
    sc.update_layout(title="ผลตอบแทนรายวัน (Scatter Plot)", hovermode="closest")
    sc.update_xaxes(title=f"{ta} (%)")
    sc.update_yaxes(title=f"{tb} (%)")
    st.plotly_chart(c.style_fig(sc, 400).update_layout(legend=dict(y=-0.22), margin=dict(b=80)), width="stretch")

st.subheader("ตารางสรุปตัวชี้วัดเคียงข้างกัน")
rows = {}
for t, s in [(ta, pa), (tb, pb)]:
    full = c.price_series(prices, t)
    m = metrics.summary(s, rf)
    rows[t] = {"ราคาปิดล่าสุด (USD)": c.num(c.price_series(prices, t, col='close').iloc[-1]),
               "ผลตอบแทน YTD": c.pct(metrics.ytd_return(full)),
               "ผลตอบแทนสะสม": c.pct(m["cumulative_return"]),
               "Annualized Return": c.pct(m["annualized_return"]),
               "Annualized Volatility": c.pct_plain(m["annualized_volatility"]),
               "Sharpe Ratio": c.num(m["sharpe_ratio"]),
               "Maximum Drawdown": c.pct(m["max_drawdown"])}
summary = pd.DataFrame(rows)
summary.loc["Correlation ระหว่างกัน"] = [c.num(corr, 3)] * 2
st.dataframe(summary, width="stretch")
c.download_csv(summary.reset_index(names="ตัวชี้วัด"), f"compare_{ta}_{tb}_{start:%Y%m%d}_{end:%Y%m%d}.csv")
