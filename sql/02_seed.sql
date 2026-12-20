-- =====================================================================
-- 02_seed.sql  ค่าตั้งต้น: หุ้น ตัวชี้วัด และกฎสัญญาณ (รันซ้ำได้)
-- =====================================================================
INSERT INTO mart.dim_stock (ticker, company_name, sector, industry, exchange, is_active, is_benchmark) VALUES
 ('NVDA',  'NVIDIA Corporation',           'Technology', 'Semiconductors', 'NASDAQ', true,  false),
 ('AMD',   'Advanced Micro Devices, Inc.', 'Technology', 'Semiconductors', 'NASDAQ', true,  false),
 -- ดัชนีอ้างอิง S&P 500 (ปิดไว้ก่อน เปิดได้ด้วย UPDATE ... SET is_active = true)
 ('^GSPC', 'S&P 500 Index',                'Index',      'Index',          'SNP',    false, true)
ON CONFLICT (ticker) DO NOTHING;

INSERT INTO mart.dim_indicator (indicator_code, indicator_type, window_size, description) VALUES
 ('DAILY_RETURN', 'RETURN', 1,   'Simple Daily Return = (Pt / Pt-1) - 1 จาก Adjusted Close'),
 ('SMA_20',       'SMA',    20,  'Simple Moving Average 20 วัน'),
 ('SMA_50',       'SMA',    50,  'Simple Moving Average 50 วัน'),
 ('SMA_200',      'SMA',    200, 'Simple Moving Average 200 วัน'),
 ('RSI_14',       'RSI',    14,  'Relative Strength Index 14 วัน (Wilder)')
ON CONFLICT (indicator_code) DO NOTHING;

INSERT INTO mart.dim_signal_rule
 (rule_code, rule_type, indicator_code, operator, threshold, compare_indicator_code, direction, message_th) VALUES
 ('RSI_OVERBOUGHT', 'THRESHOLD', 'RSI_14', '>', 70,  NULL,      NULL,    'RSI(14) สูงกว่า 70 เข้าเขตซื้อมากเกินไป (Overbought)'),
 ('RSI_OVERSOLD',   'THRESHOLD', 'RSI_14', '<', 30,  NULL,      NULL,    'RSI(14) ต่ำกว่า 30 เข้าเขตขายมากเกินไป (Oversold)'),
 ('GOLDEN_CROSS',   'CROSS',     'SMA_50', NULL, NULL, 'SMA_200', 'ABOVE', 'Golden Cross: SMA 50 ตัดขึ้นเหนือ SMA 200'),
 ('DEATH_CROSS',    'CROSS',     'SMA_50', NULL, NULL, 'SMA_200', 'BELOW', 'Death Cross: SMA 50 ตัดลงใต้ SMA 200')
ON CONFLICT (rule_code) DO NOTHING;
