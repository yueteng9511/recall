# Recall — AI Personal Learning Platform

*Learn smarter. Remember longer.*

上傳講義（PDF / TXT）→ AI 整理知識點（附來源頁碼與原文）→ AI 出題 → 線上作答與評分 →
由作答紀錄計算掌握度與弱點 → Leitner 間隔複習 → 下一次出題優先考弱點。

- Demo 影片：<https://youtu.be/whmFDseAFoU>

## 使用的模型

| 順序 | 模型 | 供應商 |
|---|---|---|
| 主力 | `gemini-3.5-flash-lite` | Google AI Studio（免費方案） |
| 主力忙碌（503）時 | `gemini-3.1-flash-lite` | Google AI Studio（免費方案） |
| 備援 | `openai/gpt-oss-120b` | Groq（免費方案） |

三者都透過 OpenAI 相容 API 呼叫，模型與順序在 `backend/.env` 設定。

## 需求

- Python 3.11 以上
- Node.js 20 以上
- 一組 LLM API Key（擇一即可，皆有免費額度）：
  - Google Gemini：<https://aistudio.google.com/apikey>
  - Groq：<https://console.groq.com/keys>

## 第一次安裝

```bash
# 後端
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
# 編輯 .env，填入 GEMINI_API_KEY（或 GROQ_API_KEY）

# 前端
cd ../frontend
npm install
```

## 啟動（開兩個終端機）

```bash
# 終端機 1：後端 http://127.0.0.1:8000（API 文件在 /docs）
cd backend && source .venv/bin/activate
uvicorn app.main:app --reload

# 終端機 2：前端 http://localhost:5173
cd frontend
npm run dev
```

Windows 也可以直接雙擊根目錄的 `start-backend.bat` 與 `start-frontend.bat`（需先完成上面的安裝）。

打開 <http://localhost:5173>。資料存在 `backend/data/recall.db`，上傳檔案存在 `backend/data/uploads/`。

## 測試

```bash
cd backend && source .venv/bin/activate
pytest            # 49 項測試，使用 FakeProvider，不消耗 API 額度
```

端到端測試（選用）：`tests/e2e/mock_llm_server.py` 是只給測試用的 OpenAI 相容假伺服器，
讓整個網站可以在不花額度的情況下跑完整流程；正式使用時不會用到它。

## 設計重點

- **AI Agent = 後端固定流程**（`backend/app/agent/orchestrator.py`）：教材分析、出題、簡答評分、學習建議、Tutor。
  每個流程都是「工具取資料 → LLM 輸出 JSON → 驗證 → 寫入資料庫」，驗證失敗會帶著錯誤重試一次。
- **不捏造**：每個知識點與題目都必須附上教材原文的逐字引用，後端比對引用確實出現在來源段落，否則丟棄。
  Tutor 只能引用檢索到的段落，回答附段落編號。檢索分層：關鍵字 → 以知識點名稱做中英對照 → 接續上一題 → 課程概覽，
  所以英文講義也能用中文提問；教材真的沒有相關內容時才回答找不到。
- **能力只看作答紀錄**（`services/mastery.py`）：掌握度 = 最近 5 次作答的加權平均（越新越重，選擇題權重 1.0、簡答題 0.7），
  少於 2 次顯示「尚未評估」，低於 60% 為弱點。AI 只撰寫文字建議，不改任何分數。
- **簡答題 AI 評分**：0 / 0.5 / 1 分並標示「AI 評分」；AI 不確定時會提示，使用者可以申訴改分。
- **複習排程**（`services/scheduler.py`）：Leitner 五盒，間隔 1、2、4、7、15 天；答錯回第 1 盒。
- **免費額度**：供應商依 `LLM_PROVIDERS` 順序嘗試，額度用完（429）自動換下一個；每個供應商有最小呼叫間隔
  （Gemini 4.5 秒）避免超過每分鐘上限；所有 AI 產出都存進資料庫，頁面載入不呼叫 AI；尚未作答的舊題目會優先重複使用。
- 檢索使用 SQLite FTS5（trigram 分詞，支援中文），不需要向量資料庫。

## 目前限制

- 只支援文字型 PDF（掃描檔會被拒絕並提示），單份教材 50 頁、8 萬字以內。
- 單一使用者、無登入。
- 免費方案的資料可能被供應商用於改進模型，請勿上傳私人或有版權疑慮的教材。
