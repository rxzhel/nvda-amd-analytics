"""หน้า 3 Return & Risk Profile (ผลตอบแทนและความเสี่ยง)"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import common as c
from common import metrics

st.title("ผลตอบแทนและความเสี่ยง")
prices = c.load_prices()
if prices.empty:
    st.info("ยังไม่มีข้อมูลในฐานข้อมูล")
    st.stop()
ticker, start, end = c.sidebar(prices)
rf = st.slider("Risk-free Rate ต่อปี (%) สำหรับ Sharpe Ratio", 0.0, 10.0, 4.0, 0.25, key="rf") / 100

p = c.price_series(prices, ticker, start, end)
if len(p) < 3:
    st.warning("ข้อมูลในช่วงที่เลือกน้อยเกินไป")
    st.stop()
m = metrics.summary(p, rf)
k = st.columns(5)
k[0].metric("ผลตอบแทนสะสม", c.pct(m["cumulative_return"]))
k[1].metric("Annualized Return", c.pct(m["annualized_return"]))
k[2].metric("Annualized Volatility", c.pct_plain(m["annualized_volatility"]))
k[3].metric("Sharpe Ratio", c.num(m["sharpe_ratio"]), help=f"(ผลตอบแทนเฉลี่ยรายวัน × 252 − {rf:.2%}) ÷ ความผันผวนต่อปี")
k[4].metric("Maximum Drawdown", c.pct(m["max_drawdown"]))

dd = metrics.drawdown_series(p)
fig = go.Figure(go.Scatter(x=dd.index, y=dd * 100, fill="tozeroy", mode="lines",
                           line=dict(color="#C8102E", width=1.5), name="Drawdown",
                           hovertemplate="%{x|%d/%m/%Y}<br>%{y:.2f}%<extra></extra>"))
trough = dd.idxmin()
fig.add_annotation(x=trough, y=dd.min() * 100, text=f"Max Drawdown {dd.min():.1%}", showarrow=True,
                   arrowhead=2, ay=30)
fig.update_yaxes(title="% ต่ำกว่าจุดสูงสุดเดิม")
fig.update_layout(title="Underwater Chart (Drawdown)")
st.plotly_chart(c.style_fig(fig, 340, legend=False), width="stretch")

left, right = st.columns([3, 2])
with left:
    mr = metrics.period_returns(p, "M")
    tbl = pd.DataFrame({"year": mr.index.year, "month": mr.index.month, "ret": mr.values})
    hm = tbl.pivot(index="year", columns="month", values="ret").reindex(columns=range(1, 13))
    months = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]
    z = hm.values * 100
    text = np.where(np.isnan(z), "", np.vectorize(lambda v: f"{v:+.1f}%")(np.nan_to_num(z)))
    lim = np.nanmax(np.abs(z)) if np.isfinite(z).any() else 1
    h = go.Figure(go.Heatmap(z=z, x=months, y=[str(y) for y in hm.index], text=text, texttemplate="%{text}",
                             colorscale=[[0, "#C8102E"], [0.5, "#F7F7F7"], [1, "#2E8540"]], zmin=-lim, zmax=lim,
                             colorbar=dict(title="%"), xgap=2, ygap=2, hovertemplate="%{y} %{x}: %{text}<extra></extra>"))
    h.update_layout(title="ผลตอบแทนรายเดือน (Heatmap)")
    h.update_yaxes(autorange="reversed", type="category")
    st.plotly_chart(c.style_fig(h, 360, legend=False), width="stretch")
with right:
    yr = metrics.period_returns(p, "Y")
    b = go.Figure(go.Bar(x=[str(d.year) for d in yr.index], y=yr.values * 100,
                         marker_color=["#2E8540" if v >= 0 else "#C8102E" for v in yr.values],
                         text=[f"{v:+.1%}" for v in yr.values], textposition="outside"))
    b.update_layout(title="ผลตอบแทนรายปี")
    b.update_yaxes(title="%")
    st.plotly_chart(c.style_fig(b, 360, legend=False), width="stretch")

st.caption("ปีแรกและปีล่าสุดอาจไม่ครบปี (คำนวณตามช่วงเวลาที่เลือก) · ทุกตัวชี้วัดคำนวณจาก Adjusted Close")
c.download_csv(pd.DataFrame({"trade_date": p.index, "adj_close": p.values, "drawdown": dd.values}),
               f"{ticker}_risk_{start:%Y%m%d}_{end:%Y%m%d}.csv")
