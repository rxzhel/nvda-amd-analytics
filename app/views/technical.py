"""หน้า 2 Technical Analysis (ราคาและเทคนิค) + โมดูลทดสอบกลยุทธ์ย้อนหลัง"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import common as c
from stockpipe.backtest import sma_crossover

st.title("ราคาและเทคนิค")
prices = c.load_prices()
if prices.empty:
    st.info("ยังไม่มีข้อมูลในฐานข้อมูล")
    st.stop()
ticker, start, end = c.sidebar(prices)

ind = c.load_indicators()
p = c.slice_period(prices[prices["ticker"] == ticker], start, end).set_index("trade_date")
i = c.slice_period(ind[ind["ticker"] == ticker], start, end).set_index("trade_date").reindex(p.index)

fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=[0.6, 0.18, 0.22],
                    subplot_titles=("ราคา OHLC และเส้นค่าเฉลี่ยเคลื่อนที่", "ปริมาณการซื้อขาย", "RSI 14 วัน"))
fig.add_trace(go.Candlestick(x=p.index, open=p["open"], high=p["high"], low=p["low"], close=p["close"],
                             name="OHLC", increasing_line_color="#2E8540", decreasing_line_color="#C8102E"),
              row=1, col=1)
for code, col in [("SMA_20", "#E07A1F"), ("SMA_50", "#1D6FA3"), ("SMA_200", "#6B4C9A")]:
    if code in i:
        fig.add_trace(go.Scatter(x=i.index, y=i[code], name=code.replace("_", " "),
                                 line=dict(color=col, width=1.6)), row=1, col=1)
vol_col = ["#2E8540" if cl >= op else "#C8102E" for op, cl in zip(p["open"], p["close"])]
fig.add_trace(go.Bar(x=p.index, y=p["volume"], marker_color=vol_col, name="Volume", showlegend=False),
              row=2, col=1)
if "RSI_14" in i:
    fig.add_trace(go.Scatter(x=i.index, y=i["RSI_14"], name="RSI 14", line=dict(color="#13233A", width=1.5)),
                  row=3, col=1)
    for lvl, txt in [(70, "70 Overbought"), (30, "30 Oversold")]:
        fig.add_hline(y=lvl, line_dash="dash", line_color="#888", row=3, col=1,
                      annotation_text=txt, annotation_position="top left")
    fig.update_yaxes(range=[0, 100], row=3, col=1)
fig.update_layout(xaxis_rangeslider_visible=False)
fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
st.plotly_chart(c.style_fig(fig, 760), width="stretch")
st.caption("แท่งเทียนใช้ราคาจริง (Open/High/Low/Close) ส่วน SMA และ RSI คำนวณจาก Adjusted Close รายวัน")

last = i.dropna(how="all").iloc[-1] if not i.dropna(how="all").empty else None
if last is not None:
    k = st.columns(4)
    for col, code in zip(k, ["SMA_20", "SMA_50", "SMA_200", "RSI_14"]):
        col.metric(code.replace("_", " ") + " ล่าสุด", c.num(last.get(code)))

st.subheader("สัญญาณทางเทคนิคย้อนหลัง")
sig = c.load_signals()
sig = c.slice_period(sig[sig["ticker"] == ticker], start, end)
if sig.empty:
    st.caption("ไม่มีสัญญาณในช่วงเวลาที่เลือก")
else:
    st.dataframe(sig.rename(columns={"trade_date": "วันที่", "rule_code": "กฎ", "value": "ค่า",
                                     "message": "รายละเอียด"}).drop(columns="ticker"),
                 hide_index=True, width="stretch")

# ------------------------------------------------------------------ Backtesting
st.divider()
st.subheader("ทดสอบกลยุทธ์ย้อนหลัง (Backtesting): Moving Average Crossover")
st.caption("ถือหุ้นเมื่อ SMA เร็วอยู่เหนือ SMA ช้า ณ ราคาปิดวันก่อนหน้า มิฉะนั้นถือเงินสด เทียบกับ Buy & Hold "
           "ใช้ข้อมูลทั้งหมดในระบบ ผลการทดสอบย้อนหลังไม่รับประกันผลตอบแทนในอนาคต")
b1, b2, b3 = st.columns(3)
pair = b1.selectbox("คู่เส้นค่าเฉลี่ย", ["50 / 200", "20 / 50", "20 / 200"], key="bt_pair")
cost = b2.slider("ต้นทุนการซื้อขาย (bps ต่อครั้ง)", 0, 50, 10, key="bt_cost")
rf = b3.slider("Risk-free Rate ต่อปี (%)", 0.0, 10.0, 4.0, 0.25, key="bt_rf") / 100
fast, slow = (int(x) for x in pair.split(" / "))
series = c.price_series(prices, ticker)
try:
    res = sma_crossover(series, fast, slow, cost_bps=cost, risk_free=rf)
except ValueError as e:
    st.warning(str(e))
    st.stop()
eq = res.equity
f2 = go.Figure()
f2.add_trace(go.Scatter(x=eq.index, y=eq["strategy"] * 100, name=f"SMA {fast}/{slow}",
                        line=dict(color="#1D6FA3", width=2)))
f2.add_trace(go.Scatter(x=eq.index, y=eq["buy_hold"] * 100, name="Buy & Hold",
                        line=dict(color="#888", width=2, dash="dot")))
f2.update_yaxes(title="มูลค่าพอร์ต (เริ่มต้น 100)")
st.plotly_chart(c.style_fig(f2, 380), width="stretch")
s = res.summary.copy()
show = pd.DataFrame({
    "ผลตอบแทนสะสม": s["cumulative_return"].map(c.pct), "ผลตอบแทนต่อปี": s["annualized_return"].map(c.pct),
    "ความผันผวนต่อปี": s["annualized_volatility"].map(c.pct_plain), "Sharpe": s["sharpe_ratio"].map(c.num),
    "Max Drawdown": s["max_drawdown"].map(c.pct), "จำนวนรอบซื้อขาย": s["trades"].astype(int),
    "อัตราชนะ": s["win_rate"].map(c.pct_plain), "เวลาที่ถือหุ้น": s["time_in_market"].map(c.pct_plain)})
st.dataframe(show, width="stretch")
with st.expander(f"รายการซื้อขาย ({len(res.trades)} รอบ)"):
    t = res.trades.copy()
    st.dataframe(t, hide_index=True, width="stretch",
                 column_config={"return": st.column_config.NumberColumn("ผลตอบแทน", format="percent")})
    c.download_csv(t, f"{ticker}_backtest_sma{fast}_{slow}.csv")
