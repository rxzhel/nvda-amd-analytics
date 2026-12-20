"""คำนวณไฟล์ Excel ใหม่ด้วย LibreOffice (หรืออ่านค่าที่ Excel บันทึกไว้) แล้วสร้างรายงานผลการทดสอบความถูกต้อง

    python scripts/compare_with_excel.py                      # ใช้ docs/excel_reference.xlsx
    python scripts/compare_with_excel.py --no-recalc          # ใช้ค่าที่บันทึกจาก Microsoft Excel แล้ว
ผลลัพธ์: docs/accuracy_test_report.md และ exit code 0 เมื่อผ่านทุกรายการ
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]


def recalc(path: Path) -> Path:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise SystemExit("ไม่พบ LibreOffice: เปิดไฟล์ใน Excel กด Save แล้วรันใหม่ด้วย --no-recalc")
    out = Path(tempfile.mkdtemp())
    subprocess.run([soffice, "--headless", "--calc", "--convert-to", "xlsx", "--outdir", str(out), str(path)],
                   check=True, capture_output=True, timeout=180)
    return out / path.name


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", type=Path, default=ROOT / "docs" / "excel_reference.xlsx")
    ap.add_argument("--no-recalc", action="store_true")
    ap.add_argument("--report", type=Path, default=ROOT / "docs" / "accuracy_test_report.md")
    args = ap.parse_args(argv)
    src = args.file if args.no_recalc else recalc(args.file)
    wb = load_workbook(src, data_only=True)
    ws, par = wb["Results"], wb["Parameters"]
    tol = float(par["B3"].value)
    rows, n_pass = [], 0
    for r in ws.iter_rows(min_row=2, values_only=True):
        if not r[0] or r[2] is None or not isinstance(r[2], (int, float)):
            continue
        ok = abs(r[2] - r[3]) <= tol
        n_pass += ok
        rows.append(f"| {r[0]} | {r[1]} | {r[2]:.9f} | {r[3]:.9f} | {abs(r[2]-r[3]):.2e} | {'PASS' if ok else 'FAIL'} |")
    if not rows:
        raise SystemExit("ไม่พบค่าที่คำนวณแล้วในไฟล์ (เปิดใน Excel แล้วกด Save ก่อน หรือรันโดยไม่ใส่ --no-recalc)")
    report = [
        "# รายงานผลการทดสอบความถูกต้องของสูตรคำนวณ (Accuracy Testing)", "",
        f"- วันที่ทดสอบ: {datetime.now():%Y-%m-%d %H:%M}",
        f"- ข้อมูล: {par['B4'].value}",
        f"- Risk-free rate: {par['B2'].value}",
        f"- เกณฑ์ผ่าน: ผลต่างสัมบูรณ์ไม่เกิน {tol:g}",
        f"- ผลรวม: **{n_pass}/{len(rows)} PASS ({n_pass / len(rows):.0%})**", "",
        "| หุ้น | ตัวชี้วัด | Excel | Python | ผลต่าง | ผล |", "|---|---|---:|---:|---:|---|", *rows, "",
        "ค่า Excel คำนวณจากสูตร STDEV, AVERAGE, MIN, MAX, CORREL และสูตร RSI แบบ Wilder ในไฟล์ "
        "`docs/excel_reference.xlsx` ซึ่งไม่ใช้โค้ด Python",
    ]
    args.report.write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report[:7]))
    return 0 if n_pass == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
