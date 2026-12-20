-- =====================================================================
-- 03_reader_role.sql  บัญชีอ่านอย่างเดียวสำหรับ Streamlit (Read-only Role)
-- ก่อนรัน: เปลี่ยน CHANGE_ME_STRONG_PASSWORD เป็นรหัสผ่านของคุณเอง
-- (ห้าม commit รหัสผ่านจริงลง GitHub)
-- =====================================================================
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dashboard_reader') THEN
    CREATE ROLE dashboard_reader LOGIN PASSWORD 'CHANGE_ME_STRONG_PASSWORD';
  END IF;
END $$;

GRANT USAGE ON SCHEMA mart, ops TO dashboard_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA mart, ops TO dashboard_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA mart GRANT SELECT ON TABLES TO dashboard_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA ops  GRANT SELECT ON TABLES TO dashboard_reader;
-- ไม่ให้สิทธิ์ schema raw และไม่ให้สิทธิ์เขียนใด ๆ
REVOKE ALL ON SCHEMA raw FROM dashboard_reader;

-- เปิด Row Level Security และอนุญาตให้ dashboard_reader อ่านได้อย่างเดียว
DO $$
DECLARE t record;
BEGIN
  FOR t IN SELECT schemaname, tablename FROM pg_tables WHERE schemaname IN ('mart','ops','raw') LOOP
    EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY', t.schemaname, t.tablename);
    IF t.schemaname <> 'raw' THEN
      EXECUTE format('DROP POLICY IF EXISTS reader_select ON %I.%I', t.schemaname, t.tablename);
      EXECUTE format('CREATE POLICY reader_select ON %I.%I FOR SELECT TO dashboard_reader USING (true)',
                     t.schemaname, t.tablename);
    END IF;
  END LOOP;
END $$;
