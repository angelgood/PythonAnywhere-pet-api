"""
養寵人生闖關 API（Python Flask + SQLite）

遊戲玩完會把結果 POST 到 /api/results，這支程式用 SQL 存進資料庫。
其他人（例如做報告的組員）可以用下面的網址即時查資料：

    GET  /                     API 說明
    POST /api/results          遊戲送出一局結果（公開，遊戲用）
    GET  /api/stats            統計結果（公開，只有平均、人數，看不到個人資料）
    GET  /api/results          每個人的作答明細（要管理密碼）
    GET  /api/export.csv       匯出 CSV，可用 Excel 開（要管理密碼）
    DELETE /api/results/<id>   刪掉一筆（例如測試資料，要管理密碼）
    GET  /dashboard            即時統計頁（要管理密碼）

管理密碼：網址加上 ?key=密碼，或在 HTTP 標頭加 X-API-Key: 密碼
"""

import csv
import io
import json
import math
import os
import sqlite3
from datetime import datetime, timedelta, timezone

from flask import Flask, Response, g, jsonify, render_template, request

from questions_data import QUESTIONS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("PET_DB_PATH", os.path.join(BASE_DIR, "pet_game.db"))
ADMIN_KEY = os.environ.get("ADMIN_KEY", "change-me")   # 部署時一定要改成你們自己的密碼
TAIPEI = timezone(timedelta(hours=8))

QUESTION_BY_CODE = {q["code"]: q for q in QUESTIONS}
CODES = [q["code"] for q in QUESTIONS]

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024   # 一局結果很小，太大的請求直接拒絕
app.json.ensure_ascii = False                   # 回傳的 JSON 直接顯示中文


# ============================================================
# 資料庫連線
# ============================================================
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def score_of(option_count, index):
    """第一個選項 0 分、最後一個 2 分，中間平均分配"""
    return round(index / (option_count - 1) * 2, 2)


def init_db():
    """建立資料表，並把 38 題和選項寫進 questions、options 表（重跑也不會重複）"""
    db = sqlite3.connect(DB_PATH)
    with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as f:
        db.executescript(f.read())
    for q in QUESTIONS:
        n = len(q["options"])
        db.execute(
            """INSERT INTO questions (code, level, category, label, question, option_count, construct)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(code) DO UPDATE SET
                   level = excluded.level, category = excluded.category, label = excluded.label,
                   question = excluded.question, option_count = excluded.option_count,
                   construct = excluded.construct""",
            (q["code"], q["level"], q["category"], q["label"], q["question"], n, q["construct"]),
        )
        for i, text in enumerate(q["options"]):
            db.execute(
                """INSERT INTO options (code, letter, text, score) VALUES (?, ?, ?, ?)
                   ON CONFLICT(code, letter) DO UPDATE SET text = excluded.text, score = excluded.score""",
                (q["code"], "ABCD"[i], text, score_of(n, i)),
            )
    db.commit()
    db.close()


init_db()


# ============================================================
# 跨網域（CORS）：讓 GitHub Pages 上的遊戲可以把資料送過來
# ============================================================
@app.after_request
def add_cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-API-Key"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
    return resp


def is_admin():
    key = request.headers.get("X-API-Key") or request.args.get("key", "")
    return ADMIN_KEY != "change-me" and key == ADMIN_KEY


def need_admin():
    return jsonify(error="需要管理密碼：網址加上 ?key=密碼"), 401


def to_int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def to_float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ============================================================
# API
# ============================================================
@app.get("/")
def index():
    return jsonify(
        name="養寵人生闖關 API",
        endpoints={
            "POST /api/results": "遊戲送出一局結果",
            "GET /api/stats": "統計結果（公開）",
            "GET /api/results?key=密碼": "每個人的作答明細",
            "GET /api/export.csv?key=密碼": "匯出 CSV",
            "GET /dashboard?key=密碼": "即時統計頁",
        },
    )


@app.route("/api/results", methods=["POST", "OPTIONS"])
def create_result():
    if request.method == "OPTIONS":
        return "", 204
    # 遊戲用 text/plain 送 JSON（避免瀏覽器多送一次預檢請求），這裡自己解析
    try:
        d = json.loads(request.get_data(as_text=True) or "{}")
    except json.JSONDecodeError:
        return jsonify(error="資料格式不對"), 400
    if not isinstance(d, dict):
        return jsonify(error="資料格式不對"), 400

    p = d.get("profile") or {}
    choices = {}
    choices.update(d.get("answers") or {})
    choices.update(d.get("opinionChoice") or {})

    # 檢查每一題的答案：只收題庫裡有的題目、合法的選項
    rows = []
    for code, letter in choices.items():
        q = QUESTION_BY_CODE.get(code)
        if not q or not isinstance(letter, str) or len(letter) != 1:
            continue
        idx = "ABCD".find(letter)
        if idx < 0 or idx >= len(q["options"]):
            continue
        rows.append((code, letter, score_of(len(q["options"]), idx)))
    if not rows:
        return jsonify(error="沒有任何作答"), 400

    concerns = p.get("concerns")
    if isinstance(concerns, list):
        concerns = "、".join(str(c) for c in concerns)

    db = get_db()
    with db:   # 交易：基本資料和 38 題答案一起寫入，失敗就全部不寫
        cur = db.execute(
            """INSERT INTO responses (created_at, pet, gender, age, region, income, pet_budget, housing,
                                      experience, concerns, risk_percent, mood, initial_budget,
                                      final_budget, total_spent, kept_for_self, total_score)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                datetime.now(TAIPEI).strftime("%Y-%m-%d %H:%M:%S"),
                str(d.get("pet") or "")[:20], str(p.get("gender") or "")[:20], to_int(p.get("ageNum")),
                str(p.get("region") or "")[:40], str(p.get("income") or "")[:40], to_int(p.get("petBudget")),
                str(p.get("housing") or "")[:60], str(p.get("exp") or "")[:60], str(concerns or "")[:200],
                to_float(d.get("riskPercent")), to_int(d.get("mood")), to_int(d.get("initialBudget")),
                to_int(d.get("finalBudget")), to_int(d.get("totalSpent")), to_int(d.get("keptForSelf")),
                round(sum(r[2] for r in rows), 2),
            ),
        )
        rid = cur.lastrowid
        db.executemany(
            "INSERT INTO answers (response_id, code, letter, score) VALUES (?, ?, ?, ?)",
            [(rid, code, letter, score) for code, letter, score in rows],
        )
    return jsonify(ok=True, id=rid, answered=len(rows)), 201


def pearson(pairs):
    """皮爾森相關係數（-1～1），資料太少或沒有變化就回傳 None"""
    n = len(pairs)
    if n < 3:
        return None
    xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]
    mx, my = sum(xs) / n, sum(ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in pairs)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return None
    return round(sxy / math.sqrt(sxx * syy), 3)


def paired_scores(db, code_x, code_y, where="", params=()):
    """同一個人兩題的分數，例如 H03 和 S04"""
    sql = f"""SELECT a.score AS x, b.score AS y
              FROM answers a
              JOIN answers b ON b.response_id = a.response_id AND b.code = ?
              {where}
              WHERE a.code = ?"""
    return [(r["x"], r["y"]) for r in db.execute(sql, (code_y, *params, code_x))]


@app.get("/api/stats")
def stats():
    db = get_db()
    summary = db.execute(
        """SELECT COUNT(*) AS n,
                  ROUND(AVG(risk_percent), 1) AS avg_risk,
                  MIN(risk_percent) AS min_risk,
                  MAX(risk_percent) AS max_risk,
                  ROUND(AVG(mood), 1) AS avg_mood,
                  SUM(CASE WHEN risk_percent <= 33 THEN 1 ELSE 0 END) AS low,
                  SUM(CASE WHEN risk_percent > 33 AND risk_percent <= 66 THEN 1 ELSE 0 END) AS mid,
                  SUM(CASE WHEN risk_percent > 66 THEN 1 ELSE 0 END) AS high,
                  MAX(created_at) AS last_at
           FROM responses"""
    ).fetchone()

    by_level = db.execute(
        """SELECT q.level, q.category, ROUND(AVG(a.score), 2) AS avg_score, COUNT(*) AS answers
           FROM answers a JOIN questions q ON q.code = a.code
           GROUP BY q.level, q.category
           ORDER BY q.level"""
    ).fetchall()

    per_q = db.execute(
        """SELECT q.code, q.level, q.label, q.question, q.construct,
                  ROUND(AVG(a.score), 2) AS avg_score, COUNT(a.code) AS n
           FROM questions q LEFT JOIN answers a ON a.code = q.code
           GROUP BY q.code
           ORDER BY q.level, q.rowid"""
    ).fetchall()
    counts = db.execute(
        """SELECT o.code, o.letter, o.text, o.score, COUNT(a.code) AS n
           FROM options o LEFT JOIN answers a ON a.code = o.code AND a.letter = o.letter
           GROUP BY o.code, o.letter
           ORDER BY o.code, o.letter"""
    ).fetchall()
    opts = {}
    for r in counts:
        opts.setdefault(r["code"], []).append(
            {"letter": r["letter"], "text": r["text"], "score": r["score"], "count": r["n"]})

    by_housing = db.execute(
        """SELECT COALESCE(NULLIF(housing, ''), '未填') AS housing, COUNT(*) AS n,
                  ROUND(AVG(risk_percent), 1) AS avg_risk
           FROM responses GROUP BY 1 ORDER BY avg_risk DESC"""
    ).fetchall()
    by_pet = db.execute(
        """SELECT COALESCE(NULLIF(pet, ''), '未填') AS pet, COUNT(*) AS n,
                  ROUND(AVG(risk_percent), 1) AS avg_risk
           FROM responses GROUP BY 1 ORDER BY n DESC"""
    ).fetchall()

    # 對應研究問卷第七部分的假設（遊戲每個構面只有 1 題，屬探索性分析）
    with_support = "JOIN answers s ON s.response_id = a.response_id AND s.code = 'S05' AND s.score = 0"
    no_support = "JOIN answers s ON s.response_id = a.response_id AND s.code = 'S05' AND s.score > 0"
    hypotheses = [
        {"id": "H1", "desc": "生活變動（H03）↔ 飼養壓力（S04）", "r": pearson(paired_scores(db, "H03", "S04")),
         "n": len(paired_scores(db, "H03", "S04"))},
        {"id": "H2", "desc": "期待落差（J01）↔ 飼養壓力（S04）", "r": pearson(paired_scores(db, "J01", "S04")),
         "n": len(paired_scores(db, "J01", "S04"))},
        {"id": "H3a", "desc": "有靠山的人（S05 選 A）：生活變動 ↔ 飼養壓力",
         "r": pearson(paired_scores(db, "H03", "S04", with_support)),
         "n": len(paired_scores(db, "H03", "S04", with_support))},
        {"id": "H3b", "desc": "靠山不足的人（S05 選 B、C）：生活變動 ↔ 飼養壓力",
         "r": pearson(paired_scores(db, "H03", "S04", no_support)),
         "n": len(paired_scores(db, "H03", "S04", no_support))},
        {"id": "H4", "desc": "飼養壓力（S04）↔ 轉養念頭（YI01）", "r": pearson(paired_scores(db, "S04", "YI01")),
         "n": len(paired_scores(db, "S04", "YI01"))},
    ]

    return jsonify(
        summary=dict(summary),
        by_level=[dict(r) for r in by_level],
        questions=[dict(r, options=opts.get(r["code"], [])) for r in per_q],
        by_housing=[dict(r) for r in by_housing],
        by_pet=[dict(r) for r in by_pet],
        hypotheses=hypotheses,
        note="分數 0～2：越高代表照顧中斷風險越高。相關係數 r 介於 -1～1，正值代表兩題一起變高；樣本少於 3 人時不計算。",
    )


@app.get("/api/results")
def list_results():
    if not is_admin():
        return need_admin()
    db = get_db()
    limit = min(to_int(request.args.get("limit")) or 100, 1000)
    rows = db.execute("SELECT * FROM responses ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    ids = [r["id"] for r in rows]
    answers = {}
    if ids:
        marks = ",".join("?" * len(ids))
        for a in db.execute(f"SELECT response_id, code, letter, score FROM answers WHERE response_id IN ({marks})", ids):
            answers.setdefault(a["response_id"], {})[a["code"]] = {"letter": a["letter"], "score": a["score"]}
    return jsonify(count=len(rows), results=[dict(r, answers=answers.get(r["id"], {})) for r in rows])


@app.delete("/api/results/<int:rid>")
def delete_result(rid):
    if not is_admin():
        return need_admin()
    db = get_db()
    with db:
        db.execute("DELETE FROM answers WHERE response_id = ?", (rid,))
        n = db.execute("DELETE FROM responses WHERE id = ?", (rid,)).rowcount
    return jsonify(ok=n > 0, deleted=rid)


@app.get("/api/export.csv")
def export_csv():
    """一個人一列：基本資料＋每題選項（A/B/C/D）＋每題分數，Excel、SPSS、Python 都能直接讀"""
    if not is_admin():
        return need_admin()
    db = get_db()
    base_cols = ["id", "created_at", "pet", "gender", "age", "region", "income", "pet_budget", "housing",
                 "experience", "concerns", "risk_percent", "mood", "initial_budget", "final_budget",
                 "total_spent", "kept_for_self", "total_score"]
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(base_cols + CODES + [c + "_分數" for c in CODES])
    ans = {}
    for a in db.execute("SELECT response_id, code, letter, score FROM answers"):
        ans.setdefault(a["response_id"], {})[a["code"]] = (a["letter"], a["score"])
    for r in db.execute(f"SELECT {', '.join(base_cols)} FROM responses ORDER BY id"):
        mine = ans.get(r["id"], {})
        w.writerow([r[c] for c in base_cols]
                   + [mine.get(c, ("", ""))[0] for c in CODES]
                   + [mine.get(c, ("", ""))[1] for c in CODES])
    # 開頭加 BOM，Excel 打開中文才不會亂碼
    return Response("﻿" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=pet_game_results.csv"})


@app.get("/dashboard")
def dashboard():
    if not is_admin():
        return need_admin()
    return render_template("dashboard.html", key=request.args.get("key", ""))


if __name__ == "__main__":
    # 在自己電腦測試：python app.py，然後打開 http://127.0.0.1:5000
    app.run(debug=True)
