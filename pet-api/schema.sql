-- ============================================================
-- 養寵人生闖關：資料庫結構（SQLite）
--   questions：題目（38 題）
--   options  ：每題的選項與分數
--   responses：每一位玩家一列（基本資料＋結果）
--   answers  ：每一位玩家每一題選了什麼（一人 38 列）
-- ============================================================

CREATE TABLE IF NOT EXISTS questions (
    code          TEXT PRIMARY KEY,      -- 題目代碼，例如 M01、H03、YI01
    level         INTEGER NOT NULL,      -- 第幾關（1～8）
    category      TEXT NOT NULL,         -- 關卡分類，例如「主人情況」
    label         TEXT NOT NULL,         -- 題目標籤，例如「生活變動」
    question      TEXT NOT NULL,         -- 題目內容
    option_count  INTEGER NOT NULL,      -- 選項數（3 或 4）
    construct     TEXT                   -- 對應研究問卷的構面，例如「H 生活變動」
);

CREATE TABLE IF NOT EXISTS options (
    code    TEXT NOT NULL REFERENCES questions(code),
    letter  TEXT NOT NULL,               -- A、B、C、D
    text    TEXT NOT NULL,               -- 選項文字
    score   REAL NOT NULL,               -- 0～2 分（風險由低到高）
    PRIMARY KEY (code, letter)
);

CREATE TABLE IF NOT EXISTS responses (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at      TEXT NOT NULL,       -- 送出時間（台灣時間）
    pet             TEXT,                -- 選的寵物
    gender          TEXT,
    age             INTEGER,
    region          TEXT,
    income          TEXT,
    pet_budget      INTEGER,             -- 每月寵物預算
    housing         TEXT,
    experience      TEXT,
    concerns        TEXT,
    risk_percent    REAL,                -- 照顧中斷風險（%）
    mood            INTEGER,             -- 最後的寵物心情
    initial_budget  INTEGER,
    final_budget    INTEGER,
    total_spent     INTEGER,
    kept_for_self   INTEGER,
    total_score     REAL                 -- 38 題總分（滿分 76）
);

CREATE TABLE IF NOT EXISTS answers (
    response_id  INTEGER NOT NULL REFERENCES responses(id) ON DELETE CASCADE,
    code         TEXT NOT NULL REFERENCES questions(code),
    letter       TEXT NOT NULL,
    score        REAL NOT NULL,
    PRIMARY KEY (response_id, code)
);

CREATE INDEX IF NOT EXISTS idx_answers_code ON answers(code);
