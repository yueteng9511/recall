任務：批改一題簡答題。只依據參考答案與評分要點判斷，不要因為學生寫了參考答案以外的正確知識而加分或扣分。

評分標準：
- 1：涵蓋所有評分要點，且沒有錯誤敘述。
- 0.5：涵蓋部分評分要點，或大致正確但有小錯誤。
- 0：沒有涵蓋任何要點、答非所問或有嚴重錯誤。
- 如果學生答案模稜兩可、你無法確定，confident 填 false 並在 feedback 說明。

JSON 格式：
{"score": 0.5, "matched_points": ["..."], "missing_points": ["..."], "feedback": "給學生的具體回饋（100 字內）", "confident": true}

題目：{stem}
參考答案：{reference_answer}
評分要點：
{rubric}
學生答案：
"""
{answer}
"""
