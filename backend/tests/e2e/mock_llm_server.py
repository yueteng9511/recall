"""TEST ONLY: an OpenAI-compatible chat server that returns deterministic, well-formed answers so the
whole app can be exercised end to end over real HTTP without spending API quota.
It is never used by the app itself; point GEMINI_BASE_URL at it in an e2e run.

    python tests/e2e/mock_llm_server.py  # listens on 127.0.0.1:9100
"""
import json
import re

import uvicorn
from fastapi import FastAPI, Request

app = FastAPI()


def block(text: str) -> str:
    m = re.search(r'"""\n(.*?)\n"""', text, re.S)
    return m.group(1) if m else ""


def sentences(text: str) -> list[str]:
    flat = re.sub(r"\s+", "", text)
    return [s for s in re.split(r"(?<=[。！？])", flat) if len(s) >= 15]


def extract(prompt):
    out = []
    for s in sentences(block(prompt))[:4]:
        core = s.rstrip("。！？")
        name = re.split(r"[，,是又為]", core)[0][:20] or core[:10]
        out.append({"name": name if len(name) >= 2 else core[:8], "summary": s[:200],
                    "importance": 2, "source_quote": core[:60]})
    return {"knowledge_points": out, "uncertain": None}


def generate(prompt):
    qs = []
    for kp_id, name, qtype, diff, body in re.findall(
            r"kp_id=(\d+)：(.*?)\n指定題型：(\w+)　指定難度：(\d).*?教材原文：\n\"\"\"\n(.*?)\n\"\"\"", prompt, re.S):
        sents = sentences(body) or [re.sub(r"\s+", "", body)[:60]]
        quote = sents[0].rstrip("。")[:60]
        q = {"kp_id": int(kp_id), "type": qtype, "difficulty": int(diff), "source_quote": quote,
             "explanation": f"教材原文：「{quote}」。"}
        if qtype == "mcq":
            q |= {"stem": f"關於「{name}」，下列敘述何者符合教材？", "correct_option": 0,
                  "options": [quote[:40], f"{name}與教材所述相反", f"{name}只發生在夜間", f"{name}與能量無關"],
                  "reference_answer": None, "rubric": None}
        else:
            q |= {"stem": f"請簡要說明「{name}」。", "options": None, "correct_option": None,
                  "reference_answer": quote, "rubric": [f"說明{name}的定義", "提到教材中的關鍵詞"]}
        qs.append(q)
    return {"questions": qs, "uncertain": None}


def grade(prompt):
    answer = prompt.rsplit('"""', 2)[-2].strip()
    score = 1 if len(answer) >= 20 else 0.5 if len(answer) >= 4 else 0
    return {"score": score, "matched_points": ["提到教材中的關鍵詞"] if score else [],
            "missing_points": [] if score == 1 else ["說明不夠完整"],
            "feedback": "（測試用評分）依答案長度給分。", "confident": score != 0.5}


def advice(prompt):
    ids = re.findall(r"kp_id=(\d+)「(.*?)」", prompt)[:2]
    return {"items": [{"kp_id": int(i), "title": f"加強「{n}」", "advice": "重讀原文段落，再重做錯題。"}
                      for i, n in ids], "uncertain": None}


def tutor(prompt):
    ids = re.findall(r"^\[(\d+)\]（", prompt, re.M)
    if not ids:
        return {"answer": "教材中沒有足夠的內容回答這個問題", "cited_chunk_ids": [], "uncertain": "無段落"}
    first = re.search(r"^\[" + ids[0] + r"\]（.*?）\n(.*?)(?:\n\n\[|\n\n先前對話)", prompt, re.M | re.S)
    snippet = sentences(first.group(1))[0] if first and sentences(first.group(1)) else "見教材"
    return {"answer": f"根據教材：{snippet} [{ids[0]}]", "cited_chunk_ids": [int(ids[0])], "uncertain": None}


@app.post("/chat/completions")
async def chat(req: Request):
    body = await req.json()
    prompt = body["messages"][1]["content"] if len(body["messages"]) > 1 else body["messages"][0]["content"]
    if "整理出 0 到 8 個「知識點」" in prompt:
        out = extract(prompt)
    elif "為每個知識點各出一題" in prompt:
        out = generate(prompt)
    elif "批改一題簡答題" in prompt:
        out = grade(prompt)
    elif "學習建議" in prompt:
        out = advice(prompt)
    elif "家教" in prompt:
        out = tutor(prompt)
    else:
        out = {"answer": "ok"}
    return {"choices": [{"message": {"role": "assistant", "content": json.dumps(out, ensure_ascii=False)}}],
            "usage": {"prompt_tokens": len(prompt), "completion_tokens": 50}}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=9100, log_level="warning")
