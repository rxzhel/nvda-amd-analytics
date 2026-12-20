# ระบบไปป์ไลน์ข้อมูลอัตโนมัติและเว็บแดชบอร์ดวิเคราะห์หลักทรัพย์ กรณีศึกษา NVIDIA และ AMD

**Automated Data Pipeline and Web-based Stock Analysis Dashboard: A Case Study of NVIDIA and AMD**
โครงงานวิทยาการคอมพิวเตอร์ 2/2569 · นายรัชชานนท์ เที่ยงแท้ (6610210339) · อาจารย์ที่ปรึกษา รศ.ดร.ศิริรัตน์ วณิชโยบล

> จัดทำเพื่อการศึกษา ไม่ใช่ระบบซื้อขายอัตโนมัติและไม่ใช่คำแนะนำการลงทุน

```mermaid
flowchart LR
    A[GitHub Actions<br/>Cron 05:30 น. / สั่งรันเอง] --> B[Python<br/>ดึง · ตรวจสอบ · Upsert]
    B --> C[(Supabase PostgreSQL<br/>raw · mart · ops)]
    C --> D[Streamlit + Plotly<br/>แดชบอร์ด 4 หน้า]
    B --> E[Telegram Bot<br/>สัญญาณ + สถานะ]
    B --> F[CSV สำรองใน GitHub]
```

## โครงสร้างไฟล์ และหัวข้อในโครงร่างที่ตรงกัน

| ไฟล์ / โฟลเดอร์ | หน้าที่ | หัวข้อในโครงร่าง |
|---|---|---|
| `sql/01_schema.sql` | สร้าง schema `raw` `mart` `ops`, Star Schema (`fact_stock_price`, `dim_stock`, `dim_date`), ตารางตัวชี้วัดและกฎสัญญาณ, views | 6.3, 8.7, วัตถุประสงค์ 2 |
| `sql/02_seed.sql` | ค่าตั้งต้น: NVDA, AMD, ^GSPC (ปิดไว้), SMA 20/50/200, RSI 14, กฎสัญญาณ 4 ข้อ | 6.1, 6.2 |
| `sql/03_reader_role.sql` | บัญชี `dashboard_reader` อ่านอย่างเดียว + Row Level Security | 6.3 |
| `src/stockpipe/extract.py` | ดึงข้อมูลจาก yfinance + ลองใหม่ 3 ครั้ง | 6.1, 6.4 |
| `src/stockpipe/validate.py` | ตรวจค่าว่าง ข้อมูลซ้ำ ราคาไม่สมเหตุสมผล และตรวจการปรับราคาย้อนหลัง | 8.3 |
| `src/stockpipe/indicators.py` | Daily Return, SMA, RSI (Wilder) ตามตาราง `dim_indicator` | 6.2, 8.4 |
| `src/stockpipe/metrics.py` | Cumulative/YTD/Annualized Return, Volatility, Sharpe, Drawdown, Correlation | 6.2, 8.4 |
| `src/stockpipe/signals.py` | ตรวจสัญญาณตามตาราง `dim_signal_rule` | วัตถุประสงค์ 3 |
| `src/stockpipe/backtest.py` | ทดสอบกลยุทธ์ย้อนหลัง SMA Crossover เทียบ Buy & Hold | วัตถุประสงค์ 3 |
| `src/stockpipe/notify.py` | ส่งข้อความผ่าน Telegram Bot API | วัตถุประสงค์ 5, 8.12 |
| `src/stockpipe/pipeline.py` | ไปป์ไลน์หลัก + Audit Log (`ops`) + สำรอง CSV | วัตถุประสงค์ 1, 8.6 |
| `app/` | เว็บแดชบอร์ด Streamlit 4 หน้า | 10.1, วัตถุประสงค์ 4 |
| `.github/workflows/pipeline.yml` | รันไปป์ไลน์ตามเวลา / สั่งรันเอง / เติมข้อมูลย้อนหลัง | 6.3, 8.10 |
| `.github/workflows/ci.yml` | รันชุดทดสอบทุกครั้งที่ push (มี PostgreSQL จริง) | 10.2 |
| `tests/` | Unit + Integration Tests 24 กรณี | 10.2 |
| `scripts/build_excel_reference.py`, `scripts/compare_with_excel.py` | เทียบสูตร Python กับ Excel | 10.2 ข้อ 1 |
| `scripts/restore_from_csv.py` | กู้คืนฐานข้อมูลจากไฟล์สำรอง CSV | 10 ขั้น Testing |
| `data/backup/` | ไฟล์สำรอง `stock_prices.csv`, `audit_log.csv`, `signals.csv` (บอท commit ทุกวัน) | 8.8, 8.9 |

---

## ขั้นตอนติดตั้ง (ทำครั้งเดียว ประมาณ 30 นาที)

### 1. Supabase (ฐานข้อมูล)
1. สมัคร [supabase.com](https://supabase.com) (login ด้วย GitHub ได้) → **New project** → ตั้งชื่อ `nvda-amd` → Region **Southeast Asia (Singapore)** → ตั้ง Database Password แล้วจดไว้
2. เมนู **SQL Editor** → New query → วางเนื้อหา `sql/01_schema.sql` → **Run**
3. ทำซ้ำกับ `sql/02_seed.sql`
4. เปิด `sql/03_reader_role.sql` เปลี่ยน `CHANGE_ME_STRONG_PASSWORD` เป็นรหัสผ่านใหม่ (คนละตัวกับข้อ 1) วางใน SQL Editor แล้ว Run **ห้ามบันทึกรหัสผ่านจริงลงไฟล์ใน GitHub**
5. กดปุ่ม **Connect** ด้านบน → แท็บ **Session pooler** → คัดลอก URI จะได้รูปแบบ
   `postgresql://postgres.<project-ref>:[YOUR-PASSWORD]@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres`
   แทน `[YOUR-PASSWORD]` ด้วยรหัสผ่านจากข้อ 1 แล้วต่อท้ายด้วย `?sslmode=require`

> ต้องใช้ **Session pooler** เพราะ GitHub Actions และ Streamlit Cloud เชื่อมต่อผ่าน IPv4 ส่วน Direct connection ของ Supabase เป็น IPv6

### 2. Telegram Bot (แจ้งเตือน)
1. ใน Telegram คุยกับ `@BotFather` → `/newbot` → ได้ **Bot Token**
2. ส่งข้อความอะไรก็ได้ถึงบอทของตัวเอง 1 ครั้ง แล้วเปิด `https://api.telegram.org/bot<TOKEN>/getUpdates` หาเลข `"chat":{"id": ...}` คือ **Chat ID**

### 3. GitHub (ไปป์ไลน์)
1. สร้าง repository แบบ **Public** แล้วอัปโหลดไฟล์ทั้งหมดในโฟลเดอร์นี้
2. **Settings → Actions → General → Workflow permissions → Read and write permissions → Save**
3. **Settings → Secrets and variables → Actions → New repository secret** เพิ่ม 3 ตัว

   | ชื่อ | ค่า |
   |---|---|
   | `DATABASE_URL` | URI จาก Supabase ข้อ 1.5 (บัญชี `postgres`) |
   | `TELEGRAM_BOT_TOKEN` | Token จาก BotFather |
   | `TELEGRAM_CHAT_ID` | Chat ID |

4. แท็บ **Actions → Stock Data Pipeline → Run workflow** เลือก `mode = backfill` → Run
   ครั้งแรกจะดึงข้อมูลย้อนหลัง 5 ปี (ประมาณ 1 นาที) ได้ ✅ และข้อความใน Telegram
5. หลังจากนี้ระบบรันเองทุกวันทำการ 05:30 น. (เวลาไทย)

### 4. Streamlit Community Cloud (แดชบอร์ด)
1. [share.streamlit.io](https://share.streamlit.io) → login ด้วย GitHub → **Create app → Deploy a public app from GitHub**
2. Repository = repo ของคุณ, Branch = `main`, Main file path = **`app/streamlit_app.py`**
3. **Advanced settings → Secrets** วาง (ใช้บัญชีอ่านอย่างเดียว ชื่อผู้ใช้ต้องมี `.<project-ref>` ต่อท้าย)
   ```toml
   [connections.supabase]
   url = "postgresql+psycopg2://dashboard_reader.<project-ref>:<READER_PASSWORD>@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require"
   ```
4. Deploy ได้ลิงก์เว็บแดชบอร์ด

---

## แดชบอร์ด 4 หน้า (หัวข้อ 10.1)

| หน้า | เนื้อหา |
|---|---|
| 🏠 ภาพรวมตลาด | ราคาปิดล่าสุด, % เปลี่ยนแปลงรายวัน, 52W High/Low, YTD, ปริมาณซื้อขายเฉลี่ย, วันที่ข้อมูลล่าสุดจาก Audit Log, กราฟพื้นที่ราคาปิด, ตารางทุกหุ้น |
| 🕯️ ราคาและเทคนิค | กราฟแท่งเทียน + SMA 20/50/200, Volume, RSI 14 (เส้น 30/70), ประวัติสัญญาณ และ **Backtesting** SMA Crossover เทียบ Buy & Hold |
| ⚖️ ผลตอบแทนและความเสี่ยง | Slider ปรับ Risk-free Rate, Annualized Return/Volatility, Sharpe, Max Drawdown, Underwater Chart, Heatmap รายเดือน, ผลตอบแทนรายปี |
| 🆚 NVDA vs AMD | ผลตอบแทนสะสมฐาน 100, Correlation ตลอดช่วงและ Rolling 60 วัน, Scatter Plot, ตารางสรุปเคียงข้างกัน |

ทุกหน้ามีตัวกรองช่วงเวลาที่ Sidebar และปุ่มดาวน์โหลด CSV

## เพิ่มหุ้น ตัวชี้วัด หรือกฎสัญญาณโดยไม่แก้โค้ด (วัตถุประสงค์ 2)

รันใน Supabase SQL Editor แล้วรัน workflow ครั้งถัดไป

```sql
-- เพิ่มหุ้น (เช่น Intel)
INSERT INTO mart.dim_stock (ticker, company_name, sector, industry, exchange)
VALUES ('INTC', 'Intel Corporation', 'Technology', 'Semiconductors', 'NASDAQ');

-- เปิดใช้ดัชนี S&P 500 เป็นตัวเปรียบเทียบ
UPDATE mart.dim_stock SET is_active = true WHERE ticker = '^GSPC';

-- เพิ่มตัวชี้วัด SMA 100 วัน
INSERT INTO mart.dim_indicator (indicator_code, indicator_type, window_size, description)
VALUES ('SMA_100', 'SMA', 100, 'Simple Moving Average 100 วัน');

-- เพิ่มกฎ: RSI ต่ำกว่า 25
INSERT INTO mart.dim_signal_rule (rule_code, rule_type, indicator_code, operator, threshold, message_th)
VALUES ('RSI_DEEP_OVERSOLD', 'THRESHOLD', 'RSI_14', '<', 25, 'RSI(14) ต่ำกว่า 25');
```

## การทดสอบ (หัวข้อ 10.2)

| การทดสอบ | วิธี |
|---|---|
| ความถูกต้องของสูตร (Unit) | `pytest -m "not db"` รันอัตโนมัติก่อนไปป์ไลน์ทุกครั้ง |
| ไปป์ไลน์กับฐานข้อมูลจริง (Integration) | `.github/workflows/ci.yml` รันทุกครั้งที่ push: โหลดครั้งแรก, Upsert, ปรับราคาย้อนหลัง, เพิ่มหุ้นผ่าน SQL, API ล่ม, กู้คืนจาก CSV |
| เทียบกับ Excel | `python scripts/build_excel_reference.py` สร้าง `docs/excel_reference.xlsx` เปิดใน Excel ดูชีต **Results** (มี PASS/FAIL) แล้ว `python scripts/compare_with_excel.py` สร้าง `docs/accuracy_test_report.md` |
| API ขัดข้อง | Actions → Run workflow → ติ๊ก `simulate_api_failure` จะได้สถานะ ❌ ข้อความแจ้งเตือน Telegram และข้อมูลเดิมในแดชบอร์ดยังอยู่ครบ |
| กู้คืนจาก CSV | `python scripts/restore_from_csv.py` |

### รันในเครื่อง
```bash
pip install -r requirements-pipeline.txt -r requirements.txt
cp .env.example .env            # แล้วกรอกค่า
set -a; source .env; set +a     # Windows PowerShell: ตั้งค่า $env:DATABASE_URL="..."
PYTHONPATH=src python -m stockpipe.pipeline --mode backfill
PYTHONPATH=src pytest -q -m "not db"
streamlit run app/streamlit_app.py   # ต้องมี .streamlit/secrets.toml (ดู secrets.toml.example)
```

## นิยามสูตร (ทุกตัวคำนวณจาก Adjusted Close)

| ตัวชี้วัด | สูตร |
|---|---|
| Daily Return | P<sub>t</sub> / P<sub>t−1</sub> − 1 |
| Cumulative Return | P<sub>สุดท้าย</sub> / P<sub>แรก</sub> − 1 |
| YTD | P<sub>ล่าสุด</sub> / ราคาปิดวันทำการสุดท้ายของปีก่อน − 1 |
| Annualized Return | (1 + Cumulative)<sup>252 / จำนวนวันผลตอบแทน</sup> − 1 |
| Annualized Volatility | SD ตัวอย่างของผลตอบแทนรายวัน × √252 |
| Sharpe Ratio | (ค่าเฉลี่ยผลตอบแทนรายวัน × 252 − Rf) ÷ Annualized Volatility |
| Maximum Drawdown | ค่าต่ำสุดของ P<sub>t</sub> / max(P<sub>0..t</sub>) − 1 |
| RSI 14 | วิธีของ Wilder: ค่าเฉลี่ยตั้งต้นแบบอย่างง่าย 14 วัน แล้วเฉลี่ยแบบ (เดิม × 13 + ใหม่) / 14 |
| Correlation | Pearson ของผลตอบแทนรายวันในวันที่ตรงกัน, Rolling 60 วันทำการ |
| Backtesting | ถือหุ้นวัน t เมื่อ SMA เร็ว > SMA ช้า ณ ราคาปิดวัน t−1 (ไม่มี look-ahead bias) หักต้นทุนทุกครั้งที่สถานะเปลี่ยน |

## ข้อจำกัด (หัวข้อ 6.4)
- ข้อมูลราคาสิ้นวัน ไม่ใช่เรียลไทม์ · yfinance ไม่ใช่ API ทางการ (ระบบลองใหม่และแจ้งเตือน)
- เวลาเริ่มรันของ GitHub Actions อาจช้ากว่าที่ตั้งไว้ · GitHub ปิด scheduled workflow อัตโนมัติถ้า repo ไม่มีความเคลื่อนไหว 60 วัน (บอท commit ทุกวันจึงไม่เกิด)
- Streamlit Community Cloud พักแอปเมื่อไม่มีผู้ใช้งาน การเปิดครั้งแรกจะช้ากว่าปกติ · Supabase แบบฟรีพักโปรเจกต์ที่ไม่มีการใช้งาน 7 วัน (ไปป์ไลน์รายวันช่วยป้องกัน)
- ^GSPC เป็นดัชนีราคาไม่รวมเงินปันผล · ผลการทดสอบกลยุทธ์ย้อนหลังไม่รับประกันผลตอบแทนในอนาคต
