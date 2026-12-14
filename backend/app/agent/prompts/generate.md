任務：根據下列知識點與它們的教材原文，為每個知識點各出一題。

出題規則：
- 每一題只能根據該知識點的教材原文，答案必須能從原文直接找到依據，不可使用原文以外的知識。
- 題型 mcq（選擇題）：options 剛好 4 個不重複的選項，只有 1 個正確，correct_option 為正確選項的索引（0–3）；
  錯誤選項要看似合理但明確錯誤；禁止使用「以上皆是」「以上皆非」。reference_answer 與 rubric 填 null。
- 題型 short（簡答題）：reference_answer 為參考答案（150 字內），rubric 為 2 到 4 個評分要點；options 與 correct_option 填 null。
- difficulty：1 = 基本記憶，2 = 理解，3 = 應用或比較。請依每個知識點指定的難度出題。
- explanation：解析為什麼答案正確（200 字內）。選項順序之後會被打亂，所以解析中不可寫「選 A」「第三個選項」這類字母或位置，要直接寫出正確的內容。
- source_quote：從該知識點的教材原文「逐字複製」10 到 120 字作為出題依據。
- kp_id 與 type 必須與指定的一致。
- 不要與「已有題目」重複。

JSON 格式：
{"questions": [{"kp_id": 1, "type": "mcq", "stem": "...", "options": ["...","...","...","..."], "correct_option": 0,
  "reference_answer": null, "rubric": null, "explanation": "...", "source_quote": "...", "difficulty": 2}], "uncertain": null}

{items}
