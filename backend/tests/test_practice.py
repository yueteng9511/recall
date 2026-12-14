from datetime import date, timedelta

from app.agent.validators import QDraft, check_question
from app.llm import LLMError
from app.models import ReviewState
from app.services import scheduler
from app.services.mastery import mastery_from
from tests.helpers import analyzed_course, question_writer

SRC = "暗反應又稱卡爾文循環，發生在葉綠體的基質中。"


def mcq(**kw):
    base = dict(kp_id=1, type="mcq", stem="暗反應發生在哪裡？", options=["基質", "類囊體", "粒線體", "細胞核"],
                correct_option=0, explanation="教材指出暗反應在基質中進行。", source_quote="發生在葉綠體的基質中",
                difficulty=2)
    return QDraft(**(base | kw))


def test_question_checks():
    assert check_question(mcq(), "mcq", SRC, set()) is None
    assert "4 個" in check_question(mcq(options=["a", "b", "c"]), "mcq", SRC, set())
    assert "重複" in check_question(mcq(options=["基質", "基質 ", "c", "d"]), "mcq", SRC, set())
    assert "以上皆" in check_question(mcq(options=["基質", "類囊體", "粒線體", "以上皆是"]), "mcq", SRC, set())
    assert check_question(mcq(correct_option=4), "mcq", SRC, set())
    assert "原文" in check_question(mcq(source_quote="暗反應發生在細胞核內喔"), "mcq", SRC, set())
    assert "題型" in check_question(mcq(), "short", SRC, set())
    assert "重複" in check_question(mcq(), "mcq", SRC, {"暗反應發生在哪裡?"})
    short = QDraft(kp_id=1, type="short", stem="請說明暗反應的位置。", reference_answer="基質",
                   rubric=[], explanation="見教材說明。", source_quote="發生在葉綠體的基質中")
    assert "評分要點" in check_question(short, "short", SRC, set())


def test_mastery_formula():
    assert mastery_from([(1, "mcq")]) is None                       # not enough data
    assert mastery_from([(1, "mcq"), (1, "mcq")]) == 1
    assert mastery_from([(0, "mcq"), (1, "mcq")]) == round(0.8 / 1.8, 4)  # newest weighs more
    assert mastery_from([(1, "short"), (0, "mcq")]) == round(0.7 / 1.5, 4)
    assert mastery_from([(1, "mcq")] * 5 + [(0, "mcq")] * 10) == 1  # only last 5 count


def test_leitner():
    assert scheduler.next_box(None, True) == 1 and scheduler.next_box(3, True) == 4
    assert scheduler.next_box(5, True) == 5 and scheduler.next_box(4, False) == 1
    assert scheduler.passed([1, 0.5]) and not scheduler.passed([1, 0]) and not scheduler.passed([0.5])


def start(client, cid, **kw):
    return client.post("/api/practice/generate", json={"course_id": cid, **kw})


def test_full_practice_flow(client, fake_llm, db):
    cid, _ = analyzed_course(client, fake_llm)
    fake_llm.push(question_writer, question_writer)  # 4 kps -> 2 batches of <= 3
    r = start(client, cid, count=4, types=["mcq", "short"])
    assert r.status_code == 201, r.text
    s = r.json()
    items = s["items"]
    assert len(items) == 4 and [i["question"]["type"] for i in items].count("short") == 1
    assert "correct_option" not in items[0]["question"]  # answers hidden
    assert s["notice"] is None

    # answer every mcq wrong except the first, short answer graded by AI
    from app.models import Question
    results = []
    for n, item in enumerate(items):
        q = db.get(Question, item["question"]["id"])
        if q.type == "mcq":
            ans = str(q.correct_option if n == 0 else (q.correct_option + 1) % 4)
        else:
            fake_llm.push({"score": 0.5, "matched_points": ["位置"], "missing_points": ["產物"],
                           "feedback": "少了產物", "confident": False})
            ans = "在基質"
        r = client.post(f"/api/quiz-sessions/{s['id']}/answers", json={"question_id": q.id, "answer": ans})
        assert r.status_code == 200, r.text
        results.append(r.json())
    assert results[0]["score"] == 1 and results[0]["graded_by"] == "rule"
    short = next(x for x in results if x["graded_by"] == "ai")
    assert short["score"] == 0.5 and short["ai_uncertain"] and "產物" in short["ai_feedback"]
    assert short["source"]["page_start"] == 1 and short["source"]["material_title"]

    # cannot answer twice
    again = client.post(f"/api/quiz-sessions/{s['id']}/answers",
                        json={"question_id": items[0]["question"]["id"], "answer": "0"})
    assert again.json()["error"]["code"] == "ALREADY_ANSWERED"

    # wrong questions view: everything not scored 1
    wrong = client.get(f"/api/courses/{cid}/wrong-questions").json()
    assert len(wrong) == 3 and all(w["correct_answer"] for w in wrong)

    # appeal the short answer -> leaves the wrong list
    r = client.patch(f"/api/attempts/{short['attempt_id']}", json={"score": 1})
    assert r.json()["graded_by"] == "user"
    assert len(client.get(f"/api/courses/{cid}/wrong-questions").json()) == 2
    assert client.patch(f"/api/attempts/{results[0]['attempt_id']}", json={"score": 0}).status_code == 400

    fin = client.post(f"/api/quiz-sessions/{s['id']}/finish").json()
    assert fin["answered"] == 4 and fin["score"] == 0.5
    passed = {k["name"]: k for k in fin["knowledge_points"]}
    assert sum(k["passed"] for k in passed.values()) == 2
    for k in passed.values():
        assert k["box"] == 1 and k["due_date"] == str(date.today() + timedelta(days=1))
    # session state survives a reload
    again = client.get(f"/api/quiz-sessions/{s['id']}").json()
    assert again["finished_at"] and all(i["result"] for i in again["items"])


def test_generation_drops_ungrounded_question(client, fake_llm, db):
    cid, _ = analyzed_course(client, fake_llm)
    from app.models import KnowledgePoint
    bad = db.query(KnowledgePoint).first().id
    writer = lambda m: question_writer(m, bad_kp=bad)  # noqa: E731
    fake_llm.push(writer, writer, writer, writer)  # first try + corrective retry, per batch
    s = start(client, cid, count=4, types=["mcq"]).json()
    assert len(s["items"]) == 3 and "捨棄" in s["notice"]
    assert bad not in {i["question"]["knowledge_point_id"] for i in s["items"]}


def test_existing_unanswered_questions_are_reused(client, fake_llm):
    cid, _ = analyzed_course(client, fake_llm)
    fake_llm.push(question_writer, question_writer)
    start(client, cid, count=4, types=["mcq"])
    calls = len(fake_llm.calls)
    s = start(client, cid, count=4, types=["mcq"]).json()  # nothing answered yet -> no new LLM call
    assert len(s["items"]) == 4 and len(fake_llm.calls) == calls


def test_weak_points_come_first(client, fake_llm, db):
    cid, _ = analyzed_course(client, fake_llm)
    fake_llm.push(question_writer, question_writer)
    s = start(client, cid, count=4, types=["mcq"]).json()
    from app.models import Question
    weak_kp = s["items"][0]["question"]["knowledge_point_id"]
    q = db.get(Question, s["items"][0]["question"]["id"])
    # answer that knowledge point wrong twice across two sessions -> weak
    client.post(f"/api/quiz-sessions/{s['id']}/answers",
                json={"question_id": q.id, "answer": str((q.correct_option + 1) % 4)})
    for item in s["items"][1:]:
        q2 = db.get(Question, item["question"]["id"])
        client.post(f"/api/quiz-sessions/{s['id']}/answers",
                    json={"question_id": q2.id, "answer": str(q2.correct_option)})
    fake_llm.push(question_writer, question_writer)
    s2 = start(client, cid, count=4, types=["mcq"]).json()
    for item in s2["items"]:
        q2 = db.get(Question, item["question"]["id"])
        right = item["question"]["knowledge_point_id"] != weak_kp
        client.post(f"/api/quiz-sessions/{s2['id']}/answers", json={
            "question_id": q2.id, "answer": str(q2.correct_option if right else (q2.correct_option + 1) % 4)})
    kps = client.get(f"/api/courses/{cid}/knowledge-points").json()
    weak = [k for k in kps if k["is_weak"]]
    assert [k["id"] for k in weak] == [weak_kp] and weak[0]["mastery"] == 0
    fake_llm.push(question_writer)
    s3 = start(client, cid, count=1, types=["mcq"]).json()
    assert s3["items"][0]["question"]["knowledge_point_id"] == weak_kp
    assert s3["items"][0]["question"]["difficulty"] == 1


def test_review_flow(client, fake_llm, db):
    cid, _ = analyzed_course(client, fake_llm)
    assert client.post("/api/review/start", json={}).json()["error"]["code"] == "NOTHING_DUE"
    fake_llm.push(question_writer, question_writer)
    s = start(client, cid, count=4, types=["mcq"]).json()
    for item in s["items"]:
        client.post(f"/api/quiz-sessions/{s['id']}/answers",
                    json={"question_id": item["question"]["id"], "answer": "0"})
    client.post(f"/api/quiz-sessions/{s['id']}/finish")
    db.query(ReviewState).update({ReviewState.due_date: date.today()})
    db.commit()
    r = client.post("/api/review/start", json={"course_id": cid})
    assert r.status_code == 201 and r.json()["mode"] == "review" and len(r.json()["items"]) == 4
    assert len(fake_llm.calls) == 3  # analyze + 2 generation batches; review reused questions


def test_flagged_question_is_not_reused(client, fake_llm):
    cid, _ = analyzed_course(client, fake_llm)
    fake_llm.push(question_writer)
    s = start(client, cid, count=1, types=["mcq"]).json()
    qid = s["items"][0]["question"]["id"]
    assert client.post(f"/api/questions/{qid}/flag").status_code == 204
    fake_llm.push(question_writer)
    s2 = start(client, cid, count=1, types=["mcq"]).json()
    assert s2["items"][0]["question"]["id"] != qid


def test_llm_quota_error_surfaces(client, fake_llm):
    cid, _ = analyzed_course(client, fake_llm)
    fake_llm.push(LLMError("QUOTA", "429", retry_after=120))  # longer than an interactive wait
    r = start(client, cid, count=2, types=["mcq"])
    assert r.status_code == 429 and r.json()["error"]["code"] == "LLM_QUOTA"
    from app.llm import get_llm
    get_llm()._cool_until.clear()
    fake_llm.push(LLMError("QUOTA_DAILY", "daily"))
    r = start(client, cid, count=2, types=["mcq"])
    assert r.status_code == 429 and r.json()["error"]["code"] == "LLM_QUOTA_DAILY"


def test_finish_requires_an_answer(client, fake_llm):
    cid, _ = analyzed_course(client, fake_llm)
    fake_llm.push(question_writer)
    s = start(client, cid, count=1, types=["mcq"]).json()
    assert client.post(f"/api/quiz-sessions/{s['id']}/finish").json()["error"]["code"] == "NO_ANSWERS"


def test_practice_without_analyzed_material(client):
    cid = client.post("/api/courses", json={"name": "空"}).json()["id"]
    assert start(client, cid).json()["error"]["code"] == "NO_KNOWLEDGE_POINTS"


def test_rejected_new_question_falls_back_to_old_one(client, fake_llm, db):
    cid, _ = analyzed_course(client, fake_llm)
    fake_llm.push(question_writer, question_writer)
    s = start(client, cid, count=4, types=["mcq"]).json()
    for item in s["items"]:
        client.post(f"/api/quiz-sessions/{s['id']}/answers",
                    json={"question_id": item["question"]["id"], "answer": "0"})
    stems = [i["question"]["stem"] for i in s["items"]]

    def duplicate_writer(messages):  # every new question repeats an existing stem -> rejected
        out = question_writer(messages)
        for q in out["questions"]:
            q["stem"] = next(st for st in stems if f"「{db.get(__import__('app.models', fromlist=['KnowledgePoint']).KnowledgePoint, q['kp_id']).name}」" in st)
        return out
    fake_llm.push(*[duplicate_writer] * 4)
    s2 = start(client, cid, count=4, types=["mcq"]).json()
    assert len(s2["items"]) == 4 and "之前做過" in s2["notice"]


def test_explanation_must_not_reference_option_position():
    for bad in ["故選第三個選項。", "答案是 C。", "正確答案為選項B", "所以選(A)", "因此 option 2 正確"]:
        assert "位置" in check_question(mcq(explanation="教材指出暗反應在基質中進行，" + bad), "mcq", SRC, set())
    ok = mcq(explanation="教材指出暗反應（Calvin cycle）在基質中進行，ATP 與 NADPH 提供能量。")
    assert check_question(ok, "mcq", SRC, set()) is None
