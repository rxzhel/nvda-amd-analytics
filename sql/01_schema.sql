-- =====================================================================
-- 01_schema.sql  คลังข้อมูลหลักทรัพย์ NVDA / AMD บน PostgreSQL (Supabase)
-- แบ่ง 3 ส่วนตามโครงร่างหัวข้อ 6.3:
--   raw  = ข้อมูลดิบจาก Yahoo Finance (เก็บทุกครั้งที่ดึง ไม่แก้ไข)
--   mart = Star Schema สำหรับการวิเคราะห์ + ตารางตั้งค่า (หุ้น ตัวชี้วัด กฎสัญญาณ)
--   ops  = บันทึกการทำงานของไปป์ไลน์ (Audit Log)
-- รันซ้ำได้ (idempotent)
-- =====================================================================
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS mart;
CREATE SCHEMA IF NOT EXISTS ops;

-- ---------------------------------------------------------------- ops
CREATE TABLE IF NOT EXISTS ops.pipeline_run (
    run_id         uuid PRIMARY KEY,
    trigger_type   text        NOT NULL DEFAULT 'local',   -- schedule | workflow_dispatch | local
    mode           text        NOT NULL DEFAULT 'daily',   -- daily | backfill
    github_run_id  text,
    started_at     timestamptz NOT NULL DEFAULT now(),
    finished_at    timestamptz,
    status         text        NOT NULL DEFAULT 'RUNNING'
                   CHECK (status IN ('RUNNING','SUCCESS','PARTIAL','FAILED')),
    message        text
);

CREATE TABLE IF NOT EXISTS ops.pipeline_log (
    log_id         bigserial PRIMARY KEY,
    run_id         uuid NOT NULL REFERENCES ops.pipeline_run(run_id) ON DELETE CASCADE,
    ticker         text,
    step           text NOT NULL,      -- extract | validate | load | indicators | signals | notify | backup
    status         text NOT NULL CHECK (status IN ('SUCCESS','WARNING','FAILED','SKIPPED')),
    rows_fetched   integer,
    rows_loaded    integer,
    rows_rejected  integer,
    latest_date    date,
    message        text,
    logged_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_pipeline_log_run ON ops.pipeline_log(run_id);

-- ---------------------------------------------------------------- raw
CREATE TABLE IF NOT EXISTS raw.stock_price (
    raw_id      bigserial PRIMARY KEY,
    run_id      uuid REFERENCES ops.pipeline_run(run_id) ON DELETE SET NULL,
    ticker      text   NOT NULL,
    trade_date  date   NOT NULL,
    open        double precision,
    high        double precision,
    low         double precision,
    close       double precision,
    adj_close   double precision,
    volume      bigint,
    fetched_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_raw_price_ticker_date ON raw.stock_price(ticker, trade_date);

-- ---------------------------------------------------------------- mart: dimensions
-- Dim_Stock: เพิ่มหุ้นใหม่ได้ด้วย INSERT แถวใหม่ โดยไม่ต้องแก้โค้ด
CREATE TABLE IF NOT EXISTS mart.dim_stock (
    stock_id      serial PRIMARY KEY,
    ticker        text NOT NULL UNIQUE,
    company_name  text NOT NULL,
    sector        text,
    industry      text,
    exchange      text,
    currency      text NOT NULL DEFAULT 'USD',
    is_active     boolean NOT NULL DEFAULT true,     -- false = หยุดดึงข้อมูล
    is_benchmark  boolean NOT NULL DEFAULT false,    -- ดัชนีอ้างอิง เช่น ^GSPC
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- Dim_Date: Date_ID รูปแบบ YYYYMMDD
CREATE TABLE IF NOT EXISTS mart.dim_date (
    date_id      integer PRIMARY KEY,
    full_date    date    NOT NULL UNIQUE,
    day          smallint NOT NULL,
    day_of_week  smallint NOT NULL,      -- 1=จันทร์ ... 7=อาทิตย์ (ISO)
    month        smallint NOT NULL,
    month_name   text     NOT NULL,
    quarter      smallint NOT NULL,
    year         smallint NOT NULL
);

-- ตัวชี้วัดที่ระบบคำนวณ: เพิ่มตัวชี้วัดใหม่ได้ด้วย INSERT (เช่น SMA_100)
CREATE TABLE IF NOT EXISTS mart.dim_indicator (
    indicator_id    serial PRIMARY KEY,
    indicator_code  text NOT NULL UNIQUE,                       -- SMA_20, RSI_14, ...
    indicator_type  text NOT NULL CHECK (indicator_type IN ('SMA','RSI','RETURN')),
    window_size     integer NOT NULL CHECK (window_size >= 1),
    description     text,
    is_active       boolean NOT NULL DEFAULT true
);

-- กฎสัญญาณ: เพิ่ม/แก้เงื่อนไขได้ด้วย SQL โดยไม่ต้องแก้โค้ด
--   THRESHOLD : indicator_code <operator> threshold        เช่น RSI_14 > 70
--   CROSS     : indicator_code ตัด compare_indicator_code   เช่น SMA_50 ตัดขึ้น SMA_200
CREATE TABLE IF NOT EXISTS mart.dim_signal_rule (
    rule_id                 serial PRIMARY KEY,
    rule_code               text NOT NULL UNIQUE,
    rule_type               text NOT NULL CHECK (rule_type IN ('THRESHOLD','CROSS')),
    indicator_code          text NOT NULL REFERENCES mart.dim_indicator(indicator_code),
    operator                text CHECK (operator IN ('>','<','>=','<=')),
    threshold               double precision,
    compare_indicator_code  text REFERENCES mart.dim_indicator(indicator_code),
    direction               text CHECK (direction IN ('ABOVE','BELOW')),
    message_th              text NOT NULL,
    is_active               boolean NOT NULL DEFAULT true,
    CONSTRAINT ck_rule_shape CHECK (
        (rule_type = 'THRESHOLD' AND operator IS NOT NULL AND threshold IS NOT NULL)
     OR (rule_type = 'CROSS' AND compare_indicator_code IS NOT NULL AND direction IS NOT NULL))
);

-- ---------------------------------------------------------------- mart: facts
-- Fact_StockPrice (ตามภาพที่ 3 ในโครงร่าง)
CREATE TABLE IF NOT EXISTS mart.fact_stock_price (
    date_id    integer NOT NULL REFERENCES mart.dim_date(date_id),
    stock_id   integer NOT NULL REFERENCES mart.dim_stock(stock_id),
    open       double precision NOT NULL,
    high       double precision NOT NULL,
    low        double precision NOT NULL,
    close      double precision NOT NULL,
    adj_close  double precision NOT NULL,
    volume     bigint NOT NULL,
    run_id     uuid,
    loaded_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (stock_id, date_id)
);

CREATE TABLE IF NOT EXISTS mart.fact_indicator (
    date_id       integer NOT NULL REFERENCES mart.dim_date(date_id),
    stock_id      integer NOT NULL REFERENCES mart.dim_stock(stock_id),
    indicator_id  integer NOT NULL REFERENCES mart.dim_indicator(indicator_id),
    value         double precision,
    PRIMARY KEY (stock_id, indicator_id, date_id)
);

CREATE TABLE IF NOT EXISTS mart.fact_signal (
    signal_id    bigserial PRIMARY KEY,
    date_id      integer NOT NULL REFERENCES mart.dim_date(date_id),
    stock_id     integer NOT NULL REFERENCES mart.dim_stock(stock_id),
    rule_id      integer NOT NULL REFERENCES mart.dim_signal_rule(rule_id),
    value        double precision,
    message      text NOT NULL,
    run_id       uuid,
    notified_at  timestamptz,
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (date_id, stock_id, rule_id)
);

-- ---------------------------------------------------------------- views สำหรับแดชบอร์ด
CREATE OR REPLACE VIEW mart.v_price_daily
WITH (security_invoker = true) AS
SELECT s.ticker, s.company_name, s.is_benchmark, d.full_date AS trade_date,
       f.open, f.high, f.low, f.close, f.adj_close, f.volume
FROM mart.fact_stock_price f
JOIN mart.dim_stock s ON s.stock_id = f.stock_id
JOIN mart.dim_date  d ON d.date_id  = f.date_id;

CREATE OR REPLACE VIEW mart.v_indicator_long
WITH (security_invoker = true) AS
SELECT s.ticker, d.full_date AS trade_date, i.indicator_code, f.value
FROM mart.fact_indicator f
JOIN mart.dim_stock     s ON s.stock_id = f.stock_id
JOIN mart.dim_date      d ON d.date_id  = f.date_id
JOIN mart.dim_indicator i ON i.indicator_id = f.indicator_id;

CREATE OR REPLACE VIEW mart.v_signal
WITH (security_invoker = true) AS
SELECT d.full_date AS trade_date, s.ticker, r.rule_code, r.rule_type, f.value, f.message, f.notified_at
FROM mart.fact_signal f
JOIN mart.dim_stock       s ON s.stock_id = f.stock_id
JOIN mart.dim_date        d ON d.date_id  = f.date_id
JOIN mart.dim_signal_rule r ON r.rule_id  = f.rule_id;

-- วันที่ข้อมูลล่าสุดจาก Audit Log (แดชบอร์ดหน้า 1)
CREATE OR REPLACE VIEW ops.v_latest_status
WITH (security_invoker = true) AS
SELECT r.run_id, r.trigger_type, r.mode, r.status, r.started_at, r.finished_at,
       (SELECT max(l.latest_date) FROM ops.pipeline_log l
         WHERE l.run_id = r.run_id AND l.step = 'load' AND l.status = 'SUCCESS') AS latest_data_date
FROM ops.pipeline_run r
WHERE r.status IN ('SUCCESS','PARTIAL')
ORDER BY r.started_at DESC
LIMIT 1;
