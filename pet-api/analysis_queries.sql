-- ============================================================
-- 做報告用的 SQL 範例（在 PythonAnywhere 的 Bash 主控台輸入 sqlite3 pet_game.db 後貼上執行）
-- 小技巧：先輸入 .headers on 和 .mode column，結果會排成表格
-- ============================================================

-- 1. 總共幾個人玩、平均照顧中斷風險
SELECT COUNT(*) AS 人數, ROUND(AVG(risk_percent), 1) AS 平均風險, MIN(risk_percent) AS 最低, MAX(risk_percent) AS 最高
FROM responses;

-- 2. 風險分組：低（0～33%）、中（34～66%）、高（67～100%）
SELECT CASE WHEN risk_percent <= 33 THEN '1 低' WHEN risk_percent <= 66 THEN '2 中' ELSE '3 高' END AS 風險等級,
       COUNT(*) AS 人數
FROM responses GROUP BY 風險等級 ORDER BY 風險等級;

-- 3. 各關平均分數（JOIN：答案表 + 題目表）
SELECT q.level AS 關卡, q.category AS 分類, ROUND(AVG(a.score), 2) AS 平均分數
FROM answers a JOIN questions q ON q.code = a.code
GROUP BY q.level, q.category ORDER BY q.level;

-- 4. 某一題大家選什麼（例如 S06 養不下去時），含百分比
SELECT o.letter AS 選項, o.text AS 內容, COUNT(a.code) AS 人數,
       ROUND(100.0 * COUNT(a.code) / (SELECT COUNT(*) FROM answers WHERE code = 'S06'), 1) AS 百分比
FROM options o LEFT JOIN answers a ON a.code = o.code AND a.letter = o.letter
WHERE o.code = 'S06'
GROUP BY o.letter ORDER BY o.letter;

-- 5. 分組比較：不同居住環境的平均風險
SELECT housing AS 居住環境, COUNT(*) AS 人數, ROUND(AVG(risk_percent), 1) AS 平均風險
FROM responses GROUP BY housing ORDER BY 平均風險 DESC;

-- 6. 交叉表：有沒有靠山（S05）× 有沒有想過轉養（YI01）
SELECT s.letter AS 靠山_S05, y.letter AS 轉養念頭_YI01, COUNT(*) AS 人數
FROM answers s JOIN answers y ON y.response_id = s.response_id AND y.code = 'YI01'
WHERE s.code = 'S05'
GROUP BY s.letter, y.letter ORDER BY s.letter, y.letter;

-- 7. 研究假設 H4：壓力高（S04 選 C）的人，轉養念頭平均分數是不是比較高
SELECT CASE p.letter WHEN 'A' THEN '壓力低' WHEN 'B' THEN '壓力中' ELSE '壓力高' END AS 壓力組別,
       COUNT(*) AS 人數, ROUND(AVG(y.score), 2) AS 轉養念頭平均分數
FROM answers p JOIN answers y ON y.response_id = p.response_id AND y.code = 'YI01'
WHERE p.code = 'S04'
GROUP BY p.letter ORDER BY p.letter;

-- 8. 風險最高的 5 題（大家平均分數最高的題目）
SELECT q.code, q.label, q.category, ROUND(AVG(a.score), 2) AS 平均分數
FROM answers a JOIN questions q ON q.code = a.code
GROUP BY q.code ORDER BY 平均分數 DESC LIMIT 5;

-- 9. 每天有幾個人玩
SELECT substr(created_at, 1, 10) AS 日期, COUNT(*) AS 人數
FROM responses GROUP BY 日期 ORDER BY 日期;
