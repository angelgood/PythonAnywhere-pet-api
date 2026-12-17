"""自動測試：python -m pytest test_app.py  或  python test_app.py"""
import json
import os
import tempfile

os.environ["PET_DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["ADMIN_KEY"] = "test-key"

import app as api  # noqa: E402


def make_payload(letter="A"):
    answers = {q["code"]: letter for q in api.QUESTIONS if not q["code"].startswith("X")}
    opinions = {q["code"]: letter for q in api.QUESTIONS if q["code"].startswith("X")}
    return {"pet": "狗狗", "profile": {"gender": "女", "ageNum": 23, "region": "台北", "housing": "租屋"},
            "riskPercent": 0 if letter == "A" else 100, "mood": 80,
            "answers": answers, "opinionChoice": opinions}


def run():
    c = api.app.test_client()
    # 1. 送出兩筆
    r = c.post("/api/results", data=json.dumps(make_payload("A")), content_type="text/plain")
    assert r.status_code == 201 and r.json["answered"] == 38, r.json
    r = c.post("/api/results", data=json.dumps(make_payload("C")), content_type="text/plain")
    assert r.status_code == 201
    assert r.headers["Access-Control-Allow-Origin"] == "*"
    # 2. 亂送的資料要擋掉
    assert c.post("/api/results", data="not json").status_code == 400
    assert c.post("/api/results", data=json.dumps({"answers": {"ZZZ": "A"}})).status_code == 400
    # 3. 統計
    s = c.get("/api/stats").json
    assert s["summary"]["n"] == 2 and s["summary"]["avg_risk"] == 50.0, s["summary"]
    assert len(s["questions"]) == 38 and len(s["by_level"]) == 8
    m01 = next(q for q in s["questions"] if q["code"] == "M01")
    assert [o["count"] for o in m01["options"]] == [1, 0, 1]
    # 4. 沒有密碼不能看個資
    assert c.get("/api/results").status_code == 401
    assert c.get("/api/results?key=wrong").status_code == 401
    lst = c.get("/api/results?key=test-key").json
    assert lst["count"] == 2 and len(lst["results"][0]["answers"]) == 38
    # 5. CSV
    csv_text = c.get("/api/export.csv", headers={"X-API-Key": "test-key"}).get_data(as_text=True)
    lines = csv_text.strip().splitlines()
    assert len(lines) == 3 and "YI01_分數" in lines[0]
    # 6. 統計頁
    assert c.get("/dashboard?key=test-key").status_code == 200
    # 7. 刪除
    assert c.delete("/api/results/1?key=test-key").json["ok"]
    assert c.get("/api/stats").json["summary"]["n"] == 1
    print("全部測試通過 ✔")


def test_all():
    run()


if __name__ == "__main__":
    run()
