"""สร้างไฟล์ Excel สำหรับทดสอบความถูกต้องของสูตร (หัวข้อ 10.2 Accuracy Testing)

ไฟล์ที่ได้มี 3 ส่วน:
  - ชีต NVDA / AMD : ราคา Adjusted Close และคอลัมน์สูตร Excel (Return, Drawdown, RSI แบบ Wilder, SMA)
  - ชีต Results    : ค่าที่ Excel คำนวณ (สูตร) เทียบกับค่าที่ Python คำนวณ พร้อมผลต่างและ PASS/FAIL
เปิดไฟล์ใน Microsoft Excel แล้วดูชีต Results ได้ทันที

    python scripts/build_excel_reference.py                 # ใช้ data/backup/stock_prices.csv ข้อมูล 1 ปีล่าสุด
    python scripts/build_excel_reference.py --days 500 --rf 0.04
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from stockpipe import backup, metrics  # noqa: E402
from stockpipe.indicators import rsi_wilder, sma  # noqa: E402

TOL = 1e-9
HEAD = Font(bold=True, color="FFFFFF")
FILL = PatternFill("solid", fgColor="13233A")


def python_values(p: pd.Series, rf: float) -> dict[str, float]:
    return {
        "Cumulative Return": metrics.cumulative_return(p),
        "Annualized Return": metrics.annualized_return(p),
        "Annualized Volatility": metrics.annualized_volatility(p),
        "Sharpe Ratio": metrics.sharpe_ratio(p, rf),
        "Maximum Drawdown": metrics.max_drawdown(p),
        "SMA 20 (วันล่าสุด)": float(sma(p.reset_index(drop=True), 20).iloc[-1]),
        "SMA 50 (วันล่าสุด)": float(sma(p.reset_index(drop=True), 50).iloc[-1]),
        "RSI 14 (วันล่าสุด)": float(rsi_wilder(p.reset_index(drop=True), 14).iloc[-1]),
    }


def write_sheet(wb: Workbook, ticker: str, p: pd.Series) -> dict[str, str]:
    ws = wb.create_sheet(ticker)
    cols = ["Date", "Adj Close", "Return", "Running Max", "Drawdown", "Gain", "Loss",
            "Avg Gain", "Avg Loss", "RSI 14"]
    for j, h in enumerate(cols, 1):
        c = ws.cell(1, j, h)
        c.font, c.fill = HEAD, FILL
    n = len(p)
    first, last = 2, n + 1
    for i, (d, v) in enumerate(p.items(), start=2):
        ws.cell(i, 1, d.date()).number_format = "yyyy-mm-dd"
        ws.cell(i, 2, float(v))
        ws.cell(i, 4, f"=MAX($B${first}:B{i})")
        ws.cell(i, 5, f"=B{i}/D{i}-1")
        if i > first:
            ws.cell(i, 3, f"=B{i}/B{i-1}-1")
            ws.cell(i, 6, f"=MAX(B{i}-B{i-1},0)")
            ws.cell(i, 7, f"=MAX(B{i-1}-B{i},0)")
        k = first + 14                      # แถวที่มีผลต่างครบ 14 ค่า
        if i == k:
            ws.cell(i, 8, f"=AVERAGE(F{first+1}:F{k})")
            ws.cell(i, 9, f"=AVERAGE(G{first+1}:G{k})")
        elif i > k:
            ws.cell(i, 8, f"=(H{i-1}*13+F{i})/14")
            ws.cell(i, 9, f"=(I{i-1}*13+G{i})/14")
        if i >= k:
            ws.cell(i, 10, f"=IF(I{i}=0,100,100-100/(1+H{i}/I{i}))")
    for j in range(1, 11):
        ws.column_dimensions[get_column_letter(j)].width = 14
    s = f"'{ticker}'!"
    ret = f"{s}C{first+1}:C{last}"
    return {
        "Cumulative Return": f"={s}B{last}/{s}B{first}-1",
        "Annualized Return": f"=({s}B{last}/{s}B{first})^(252/{n-1})-1",
        "Annualized Volatility": f"=STDEV({ret})*SQRT(252)",
        "Sharpe Ratio": f"=(AVERAGE({ret})*252-Parameters!$B$2)/(STDEV({ret})*SQRT(252))",
        "Maximum Drawdown": f"=MIN({s}E{first}:E{last})",
        "SMA 20 (วันล่าสุด)": f"=AVERAGE({s}B{last-19}:B{last})",
        "SMA 50 (วันล่าสุด)": f"=AVERAGE({s}B{last-49}:B{last})",
        "RSI 14 (วันล่าสุด)": f"={s}J{last}",
        "_ret": ret,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", type=Path, default=None)
    ap.add_argument("--days", type=int, default=252, help="จำนวนวันทำการล่าสุดที่ใช้ทดสอบ")
    ap.add_argument("--rf", type=float, default=0.04, help="Risk-free rate ต่อปี")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "excel_reference.xlsx")
    args = ap.parse_args(argv)

    df = backup.read_prices_csv(args.csv)
    wide = df.pivot(index="trade_date", columns="ticker", values="adj_close")[["NVDA", "AMD"]].dropna()
    wide = wide.tail(args.days + 1)

    wb = Workbook()
    par = wb.active
    par.title = "Parameters"
    par["A1"], par["B1"] = "พารามิเตอร์", "ค่า"
    par["A2"], par["B2"] = "Risk-free rate ต่อปี", args.rf
    par["A3"], par["B3"] = "เกณฑ์ผ่าน (ผลต่างสัมบูรณ์)", TOL
    par["A4"], par["B4"] = "ช่วงข้อมูล", f"{wide.index[0].date()} ถึง {wide.index[-1].date()} ({len(wide)} วัน)"
    par.column_dimensions["A"].width, par.column_dimensions["B"].width = 30, 40

    res = wb.create_sheet("Results", 1)
    head = ["หุ้น", "ตัวชี้วัด", "Excel (สูตร)", "Python", "ผลต่างสัมบูรณ์", "ผล"]
    for j, h in enumerate(head, 1):
        c = res.cell(1, j, h)
        c.font, c.fill = HEAD, FILL
    row = 2
    rets = {}
    for t in ["NVDA", "AMD"]:
        p = wide[t]
        xl = write_sheet(wb, t, p)
        rets[t] = xl.pop("_ret")
        for name, py in python_values(p, args.rf).items():
            res.cell(row, 1, t)
            res.cell(row, 2, name)
            res.cell(row, 3, xl[name])
            res.cell(row, 4, py)
            res.cell(row, 5, f"=ABS(C{row}-D{row})")
            res.cell(row, 6, f'=IF(E{row}<=Parameters!$B$3,"PASS","FAIL")')
            row += 1
    res.cell(row, 1, "NVDA vs AMD")
    res.cell(row, 2, "Pearson Correlation")
    res.cell(row, 3, f"=CORREL({rets['NVDA']},{rets['AMD']})")
    res.cell(row, 4, metrics.correlation(wide["NVDA"], wide["AMD"]))
    res.cell(row, 5, f"=ABS(C{row}-D{row})")
    res.cell(row, 6, f'=IF(E{row}<=Parameters!$B$3,"PASS","FAIL")')
    row += 2
    res.cell(row, 2, "สรุป")
    res.cell(row, 6, f'=COUNTIF(F2:F{row-2},"PASS")&"/"&COUNTA(F2:F{row-2})&" PASS"')
    for col, w in zip("ABCDEF", [12, 26, 18, 18, 18, 14]):
        res.column_dimensions[col].width = w
    for r in range(2, row):
        for col in "CD":
            res[f"{col}{r}"].number_format = "0.000000000"
        res[f"E{r}"].number_format = "0.00E+00"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(args.out)
    print(f"บันทึก {args.out} ({row - 3} รายการทดสอบ) เปิดใน Excel แล้วดูชีต Results")
    return 0


if __name__ == "__main__":
    sys.exit(main())
