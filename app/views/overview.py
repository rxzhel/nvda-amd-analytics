"""หน้า 1 Executive Overview (ภาพรวมตลาด)"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import common as c
from common import metrics

st.title("ภาพรวมตลาด")
c.data_status_banner()

prices = c.load_prices()
if prices.empty:
    st.info("ยังไม่มีข้อมูลในฐานข้อมูล ให้รันไปป์ไลน์ใน GitHub Actions ก่อน")
    st.stop()
ticker, start, end = c.sidebar(prices)

full = prices[prices["ticker"] == ticker].set_index("trade_date").sort_index()
per = c.slice_period(prices[prices["ticker"] == ticker], start, end).set_index("trade_date")
last, prev = full.iloc[-1], full.iloc[-2]
hi52, lo52 = metrics.week52_high_low(full)

st.subheader(f"{ticker} · {last['company_name']}")
k = st.columns(3)
k[0].metric("ราคาปิดล่าสุด (USD)", c.num(last["close"]), c.pct(last["adj_close"] / prev["adj_close"] - 1),
            help="% เปลี่ยนแปลงรายวันคำนวณจาก Adjusted Close")
k[1].metric("52W High (USD)", c.num(hi52))
k[2].metric("52W Low (USD)", c.num(lo52))
k = st.columns(3)
k[0].metric("ผลตอบแทน YTD", c.pct(metrics.ytd_return(full["adj_close"])))
k[1].metric("ผลตอบแทนช่วงที่เลือก", c.pct(metrics.cumulative_return(per["adj_close"])))
k[2].metric("ปริมาณซื้อขายเฉลี่ย (ล้านหุ้น)", f"{per['volume'].mean() / 1e6:,.1f}" if len(per) else "–")

fig = go.Figure(go.Scatter(x=per.index, y=per["close"], mode="lines", fill="tozeroy",
                           line=dict(color=c.color(ticker), width=2), name=f"{ticker} ราคาปิด",
                           hovertemplate="%{x|%d/%m/%Y}<br>ราคาปิด %{y:,.2f} USD<extra></extra>"))
lo = per["close"].min()
fig.update_yaxes(title="USD", range=[lo * 0.9, per["close"].max() * 1.03])
st.plotly_chart(c.style_fig(fig, 430, legend=False), width="stretch")

st.subheader("ทุกหลักทรัพย์ในระบบ")
rows = []
for t, g in prices.groupby("ticker"):
    g = g.set_index("trade_date").sort_index()
    gp = c.slice_period(g.reset_index(), start, end).set_index("trade_date")
    h, l = metrics.week52_high_low(g)
    rows.append({"หุ้น": t, "บริษัท": g["company_name"].iloc[-1], "วันที่ข้อมูล": g.index[-1].date(),
                 "ราคาปิด (USD)": round(g["close"].iloc[-1], 2),
                 "เปลี่ยนแปลงวันล่าสุด": c.pct(g["adj_close"].iloc[-1] / g["adj_close"].iloc[-2] - 1),
                 "YTD": c.pct(metrics.ytd_return(g["adj_close"])),
                 "ช่วงที่เลือก": c.pct(metrics.cumulative_return(gp["adj_close"])),
                 "52W High": round(h, 2), "52W Low": round(l, 2)})
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

out = per.reset_index()[["trade_date", "open", "high", "low", "close", "adj_close", "volume"]]
c.download_csv(out.assign(ticker=ticker), f"{ticker}_prices_{start:%Y%m%d}_{end:%Y%m%d}.csv")
