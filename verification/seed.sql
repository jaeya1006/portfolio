-- Run in a new, isolated MariaDB database after Flyway has created the tables.
-- Synthetic companies, one pair of filings per analysis, 1,435 changes per pair.
INSERT INTO company (corp_code, corp_name, stock_code, created_at, updated_at)
SELECT LPAD(seq,8,'0'), CONCAT('sample-',seq), IF(seq<=2727,LPAD(seq,6,'0'),NULL), NOW(), NOW()
FROM seq_1_to_100000;

INSERT INTO report (rcept_no,corp_code,report_name,report_type,fiscal_year,period_end,rcept_dt,
                    correction,last_seen_at,created_at,updated_at)
SELECT CONCAT('202503',LPAD(seq,8,'0')),LPAD(seq,8,'0'),'Annual','ANNUAL',2024,
       '2024-12-31','2025-03-15','NONE',NOW(),NOW(),NOW() FROM seq_1_to_1000;
INSERT INTO report (rcept_no,corp_code,report_name,report_type,fiscal_year,period_end,rcept_dt,
                    correction,last_seen_at,created_at,updated_at)
SELECT CONCAT('202603',LPAD(seq,8,'0')),LPAD(seq,8,'0'),'Annual','ANNUAL',2025,
       '2025-12-31','2026-03-15','NONE',NOW(),NOW(),NOW() FROM seq_1_to_1000;

-- EXPAND
INSERT INTO analysis (id,corp_code,current_rcept_no,previous_rcept_no,basis,analysis_version,status,
                      step,created_at,updated_at,completed_at)
SELECT seq,LPAD(seq,8,'0'),CONCAT('202603',LPAD(seq,8,'0')),CONCAT('202503',LPAD(seq,8,'0')),
       'YOY','demo','COMPLETED','DONE',NOW(),NOW(),NOW() FROM seq_1_to_1000
WHERE seq BETWEEN @first_row AND @last_row;

INSERT INTO text_change (analysis_id,change_no,change_type,block_type,numbers_only,section_status,
                         section_title,section_path,previous_text,current_text)
SELECT a.id,s.seq,'MODIFIED','PARAGRAPH',0,'MATCHED','sample','sample','prior text','current text'
FROM analysis a CROSS JOIN seq_1_to_1435 s WHERE a.id BETWEEN @first_row AND @last_row;
