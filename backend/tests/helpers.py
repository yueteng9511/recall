"""Scripted LLM behaviour for workflow tests."""
import itertools
import re

_serial = itertools.count(1)

from app.db import SessionLocal
from app.models import KnowledgePoint
from tests.test_materials import make_course, upload

KPS = [
    ("光合作用", "光合作用是植物利用光能", "植物利用光能把二氧化碳和水轉換成葡萄糖並釋放氧氣。"),
    ("光反應", "光反應發生在葉綠體的類囊體膜上", "光反應在類囊體膜上進行，產生 ATP 與 NADPH。"),
    ("暗反應", "暗反應又稱卡爾文循環", "暗反應在葉綠體基質中把二氧化碳固定成醣類。"),
    ("細胞呼吸", "細胞呼吸是生物分解葡萄糖以獲得能量的過程", "細胞呼吸在粒線體中分解葡萄糖產生 ATP。"),
]


def analyzed_course(client, fake_llm):
    cid = make_course(client)
    mid = upload(client, cid, "notes_big5.txt").json()["id"]
    fake_llm.push({"knowledge_points": [
        {"name": n, "summary": s, "importance": 2, "source_quote": q} for n, q, s in KPS]})
    client.post(f"/api/materials/{mid}/analyze")
    assert client.get(f"/api/materials/{mid}").json()["status"] == "ready"
    return cid, mid


def question_writer(messages, bad_kp: int | None = None):
    """Answer a generation prompt with one valid question per requested knowledge point."""
    prompt = messages[1]["content"]  # the original task, also on a corrective retry
    out = []
    with SessionLocal() as db:
        for kp_id, qtype, diff in re.findall(r"kp_id=(\d+)：.*?\n指定題型：(\w+)　指定難度：(\d)", prompt):
            kp = db.get(KnowledgePoint, int(kp_id))
            q = {"kp_id": kp.id, "type": qtype, "stem": f"關於「{kp.name}」下列何者正確？（{next(_serial)}）",
                 "explanation": f"依教材：{kp.summary}", "source_quote": kp.source_quote,
                 "difficulty": int(diff)}
            if qtype == "mcq":
                q |= {"options": [kp.summary, "錯誤選項甲", "錯誤選項乙", "錯誤選項丙"],
                      "correct_option": 0, "reference_answer": None, "rubric": None}
            else:
                q |= {"stem": f"請說明「{kp.name}」。（{next(_serial)}）", "options": None, "correct_option": None,
                      "reference_answer": kp.summary, "rubric": ["提到發生位置", "提到產物"]}
            if bad_kp == kp.id:
                q["source_quote"] = "這段引用不在教材之中喔"
            out.append(q)
    return {"questions": out, "uncertain": None}
