# 養寵人生闖關 API（Python + SQL）

玩家玩完遊戲，結果會自動送到這支 API，用 SQL 存進資料庫（SQLite）。
API 放在 PythonAnywhere 的免費雲端主機上，**你們的電腦不用開著**，隨時都能用網址查資料。

```
遊戲（GitHub Pages）──POST──▶ API（PythonAnywhere，Python Flask）──SQL──▶ 資料庫 pet_game.db
                                       │
                  組員用網址即時查看 ◀──┘  /dashboard、/api/stats、/api/export.csv
```

## 檔案說明

| 檔案 | 內容 |
|---|---|
| `app.py` | API 主程式（Flask），所有 SQL 都寫在這裡 |
| `schema.sql` | 建立資料表的 SQL（4 個表：questions、options、responses、answers） |
| `questions_data.py` | 38 題題目和選項（依關卡順序，含對應研究問卷的構面） |
| `templates/dashboard.html` | 即時統計頁 |
| `analysis_queries.sql` | 做報告用的 SQL 範例（人數、平均、分組、交叉表、假設） |
| `test_app.py` | 自動測試（`python test_app.py`） |

## API 一覽

| 方法 | 網址 | 用途 | 要密碼嗎 |
|---|---|---|---|
| POST | `/api/results` | 遊戲送出一局結果 | 不用 |
| GET | `/api/stats` | 統計（人數、平均、各關分數、每題選項分佈、假設相關係數） | 不用（只有統計，看不到個人） |
| GET | `/api/results?key=密碼` | 每個人的作答明細（JSON） | 要 |
| GET | `/api/export.csv?key=密碼` | 匯出 CSV（Excel、SPSS、Python 都能讀） | 要 |
| DELETE | `/api/results/編號?key=密碼` | 刪掉一筆（例如自己測試的資料） | 要 |
| GET | `/dashboard?key=密碼` | 即時統計頁（每 10 秒自動更新） | 要 |

## 資料表

- **questions**：題目（代碼、第幾關、分類、標籤、題目、選項數、對應構面）
- **options**：選項（代碼、A/B/C/D、文字、分數 0～2）
- **responses**：一位玩家一列（寵物、性別、年齡、居住環境、照顧中斷風險、心情、預算、總分…）
- **answers**：一位玩家每題一列（玩家編號、題目代碼、選項、分數），一人 38 列

分數：每題第一個選項 0 分、最後一個 2 分，中間平均分配；分數越高，照顧中斷風險越高。

---

## 部署到 PythonAnywhere（免費，大約 15 分鐘）

### 1. 註冊
到 https://www.pythonanywhere.com 註冊 **Beginner（免費）** 帳號，不用信用卡。
帳號名稱會變成網址，例如帳號 `petgame` → `https://petgame.pythonanywhere.com`。

### 2. 上傳程式
1. 上方選 **Files**，在 `/home/你的帳號/` 下面按 **Upload a file**，上傳 `pet-api.zip`。
2. 上方選 **Consoles → Bash**，輸入：
   ```bash
   unzip pet-api.zip
   cd pet-api
   python3 test_app.py
   ```
   看到「全部測試通過 ✔」就代表程式沒問題。

### 3. 建立網站
1. 上方選 **Web → Add a new web app → Next**。
2. 選 **Manual configuration**（不要選 Flask），Python 版本選最新的。
3. 建好之後，在 **Code** 區塊點 **WSGI configuration file** 那個連結，把裡面的內容**全部刪掉**，換成：
   ```python
   import os
   import sys

   path = "/home/你的帳號/pet-api"          # ← 改成你的帳號
   if path not in sys.path:
       sys.path.insert(0, path)

   os.environ["ADMIN_KEY"] = "改成你們自己的密碼"   # ← 查資料用的密碼，不要告訴別人

   from app import app as application
   ```
4. 按 **Save**，回到 **Web** 頁按綠色的 **Reload**。
5. 打開 `https://你的帳號.pythonanywhere.com/`，看到 API 說明（JSON）就成功了。

### 4. 接到遊戲
打開遊戲的 `jump.html`，第 513 行左右改成：
```js
const API_URL = "https://你的帳號.pythonanywhere.com/api/results";
```
上傳到 GitHub，等 1～2 分鐘 GitHub Pages 更新。自己玩一次，結算報告下面出現「結果已送出（你是第 1 位參與者）」就成功了。

### 5. 查資料
- 即時統計頁：`https://你的帳號.pythonanywhere.com/dashboard?key=你們的密碼`
- 下載 CSV：`https://你的帳號.pythonanywhere.com/api/export.csv?key=你們的密碼`
- 自己測試的資料可以刪掉：在 Bash 主控台輸入
  `curl -X DELETE "https://你的帳號.pythonanywhere.com/api/results/1?key=你們的密碼"`

### 6. 用 SQL 查資料（做報告）
在 PythonAnywhere 的 Bash 主控台：
```bash
cd pet-api
sqlite3 pet_game.db
.headers on
.mode column
```
然後貼上 `analysis_queries.sql` 裡的 SQL。輸入 `.quit` 離開。

---

## 注意事項
- **免費網站每個月要續一次**：每個月登入 PythonAnywhere，到 **Web** 頁按 **Run until 1 month from today**，不然網站會停掉（資料不會不見，按了就恢復）。
- **定期備份**：記得常常下載 CSV。帳號超過 6 個月沒登入，PythonAnywhere 可以刪掉資料。
- **密碼不要寫進程式碼上傳到 GitHub**：密碼只放在 PythonAnywhere 的 WSGI 設定檔裡。`pet_game.db`（資料庫檔）也不要上傳到 GitHub，裡面有大家的作答。
- 改了程式（例如上傳新的 `app.py`）之後，要回到 **Web** 頁按 **Reload** 才會生效。
- 在自己電腦測試：`pip install flask`，然後 `python app.py`，打開 http://127.0.0.1:5000 。
