from datetime import date

from app.models import Question, ReviewState
from tests.helpers import analyzed_course, question_writer


def practice_round(client, fake_llm, db, cid, wrong_kps=(), count=4):
    fake_llm.push(question_writer, question_writer)
    s = client.post("/api/practice/generate", json={"course_id": cid, "count": count, "types": ["mcq"]}).json()
    for item in s["items"]:
        q = db.get(Question, item["question"]["id"])
        ans = (q.correct_option + 1) % 4 if q.knowledge_point_id in wrong_kps else q.correct_option
        client.post(f"/api/quiz-sessions/{s['id']}/answers", json={"question_id": q.id, "answer": str(ans)})
    client.post(f"/api/quiz-sessions/{s['id']}/finish")
    return s


def test_analytics_and_dashboard(client, fake_llm, db):
    cid, _ = analyzed_course(client, fake_llm)
    empty = client.get(f"/api/courses/{cid}/analytics").json()
    assert empty["total_attempts"] == 0 and empty["accuracy"] is None
    assert empty["level_counts"]["unassessed"] == 4 and len(empty["trend"]) == 14
    assert client.post(f"/api/courses/{cid}/analytics/advice").json()["error"]["code"] == "NOT_ENOUGH_DATA"

    first = db.query(Question).count()  # 0
    assert first == 0
    s1 = practice_round(client, fake_llm, db, cid)
    weak_kp = s1["items"][0]["question"]["knowledge_point_id"]
    practice_round(client, fake_llm, db, cid, wrong_kps={weak_kp})
    practice_round(client, fake_llm, db, cid, wrong_kps={weak_kp})

    a = client.get(f"/api/courses/{cid}/analytics").json()
    assert a["total_attempts"] == 12 and a["accuracy"] == round(10 / 12, 4)
    assert [k["id"] for k in a["weak"]] == [weak_kp]
    assert a["trend"][-1]["attempts"] == 12
    assert a["level_counts"]["weak"] == 1 and a["level_counts"]["strong"] == 3

    d = client.get("/api/dashboard").json()
    assert d["due_today"] == 0 and d["unpracticed"] == 0 and d["weak"][0]["id"] == weak_kp
    assert d["last7"][-1]["attempts"] == 12 and len(d["recent_sessions"]) == 3
    assert d["courses"][0]["progress"] == 1

    db.query(ReviewState).update({ReviewState.due_date: date.today()})
    db.commit()
    t = client.get("/api/review/today").json()
    assert t["total_due"] == 4 and t["by_course"][0]["due"] == 4

    # advice: model may only talk about listed (weak) knowledge points
    fake_llm.push({"items": [{"kp_id": 99999, "title": "x", "advice": "y"}]},
                  {"items": [{"kp_id": weak_kp, "title": "再讀一次", "advice": "重讀原文並重做錯題"}]})
    adv = client.post(f"/api/courses/{cid}/analytics/advice").json()
    assert [i["knowledge_point_id"] for i in adv["items"]] == [weak_kp]
    assert adv["based_on"] == "弱點知識點" and adv["items"][0]["mastery"] < 0.6
    assert "錯題" in fake_llm.calls[-2][1]["content"] or "最近的錯題" in fake_llm.calls[-2][1]["content"]


def test_tutor_with_citations(client, fake_llm, db):
    cid, _ = analyzed_course(client, fake_llm)

    def reply(messages):
        import re
        ids = re.findall(r"^\[(\d+)\]", messages[1]["content"], re.M)
        return {"answer": f"暗反應在葉綠體基質中進行 [{ids[0]}]。", "cited_chunk_ids": [int(ids[0])], "uncertain": None}

    fake_llm.push(reply)
    r = client.post(f"/api/courses/{cid}/tutor/messages", json={"question": "卡爾文循環在哪裡進行？"})
    assert r.status_code == 200, r.text
    user, bot = r.json()
    assert user["role"] == "user" and bot["citations"] and "基質" in bot["citations"][0]["text"]
    prompt = fake_llm.calls[-1][1]["content"]
    assert "卡爾文循環" in prompt and "教材段落" in prompt

    # a fabricated citation triggers a corrective retry
    fake_llm.push({"answer": "見 [424242]", "cited_chunk_ids": [424242]}, reply)
    client.post(f"/api/courses/{cid}/tutor/messages", json={"question": "暗反應是什麼"})
    assert "不存在的段落" in fake_llm.calls[-1][-1]["content"]

    # no word overlap: the model still gets material (here via the previous turn) and says what is missing
    fake_llm.push({"answer": "教材中沒有足夠的內容回答這個問題", "cited_chunk_ids": [], "uncertain": "教材未提到量子糾纏"})
    _, bot = client.post(f"/api/courses/{cid}/tutor/messages", json={"question": "量子糾纏"}).json()
    prompt = fake_llm.calls[-1][1]["content"]
    assert "依先前對話選出" in prompt and "光反應" in prompt
    assert "沒有足夠" in bot["content"] and bot["uncertain"] and bot["citations"] == []

    hist = client.get(f"/api/courses/{cid}/tutor/messages").json()
    assert len(hist) == 6 and hist[1]["citations"]
    assert client.delete(f"/api/courses/{cid}/tutor/messages").status_code == 204
    assert client.get(f"/api/courses/{cid}/tutor/messages").json() == []



ENGLISH_NOTES = (
    "Linear Systems. A linear system is a collection of linear equations in the same variables. "
    "The augmented matrix of a system stores the coefficients and the constants in one matrix. "
    "Row reduction uses elementary row operations to bring the augmented matrix to echelon form. "
    "A system is consistent if it has at least one solution, and inconsistent if it has none. "
) * 3


def test_tutor_bridges_chinese_question_to_english_material(client, fake_llm):
    from tests.test_materials import make_course, upload
    cid = make_course(client, "線性代數")
    mid = upload(client, cid, "ch1.txt", data=ENGLISH_NOTES.encode()).json()["id"]
    fake_llm.push({"knowledge_points": [
        {"name": "增廣矩陣（augmented matrix）", "summary": "增廣矩陣把係數和常數放在同一個矩陣",
         "importance": 3, "source_quote": "The augmented matrix of a system stores the coefficients"},
        {"name": "相容系統（consistent system）", "summary": "至少有一組解的線性系統稱為相容",
         "importance": 2, "source_quote": "A system is consistent if it has at least one solution"}]})
    client.post(f"/api/materials/{mid}/analyze")

    # Chinese words never appear in the English text, but the knowledge point bridges them
    import re
    fake_llm.push(lambda m: {"answer": "增廣矩陣（augmented matrix）把係數與常數放在一起 [%s]。"
                             % re.findall(r"^\[(\d+)\]", m[1]["content"], re.M)[0], "cited_chunk_ids": []})
    _, bot = client.post(f"/api/courses/{cid}/tutor/messages", json={"question": "什麼是增廣矩陣？"}).json()
    prompt = fake_llm.calls[-1][1]["content"]
    assert "augmented matrix" in prompt and "以下段落與問題相關" in prompt
    assert "增廣矩陣（augmented matrix）（核心" in prompt
    assert bot["citations"] and "augmented" in bot["citations"][0]["text"]

    # a broad question gets the course overview instead of "not found"
    fake_llm.push({"answer": "我無法知道實際考題，但核心概念是增廣矩陣。", "cited_chunk_ids": []})
    _, bot = client.post(f"/api/courses/{cid}/tutor/messages", json={"question": "第一章有什麼必考的地方"}).json()
    prompt = fake_llm.calls[-1][1]["content"]
    assert "概覽段落" in prompt and "Row reduction" in prompt
    assert "增廣矩陣" in bot["content"]


def test_tutor_without_materials(client, fake_llm):
    from tests.test_materials import make_course
    cid = make_course(client)
    n = len(fake_llm.calls)
    _, bot = client.post(f"/api/courses/{cid}/tutor/messages", json={"question": "光合作用"}).json()
    assert "還沒有分析完成的教材" in bot["content"] and len(fake_llm.calls) == n
