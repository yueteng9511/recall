from app.agent.validators import KPDraft, check_kp, quote_in_source
from app.llm import LLMError
from tests.test_materials import make_course, upload

QUOTE_OK = "暗反應又稱卡爾文循環，發生在葉綠體的基質中"


def kp(name="暗反應", quote=QUOTE_OK, summary="暗反應在葉綠體基質中進行，把二氧化碳固定成醣類。", importance=3):
    return {"name": name, "summary": summary, "importance": importance, "source_quote": quote}


def test_quote_matching_is_whitespace_and_width_insensitive():
    src = "暗反應又稱卡爾文循環，\n發生在葉綠體的基質中，利用 ATP"
    assert quote_in_source("暗反應又稱卡爾文循環,發生在葉綠體的基質中", src)
    assert quote_in_source("基質中，利用ＡＴＰ", src)
    assert not quote_in_source("暗反應發生在粒線體", src)
    assert not quote_in_source("暗反", src)  # too short to be evidence


def test_check_kp_rules():
    src = "暗反應又稱卡爾文循環，發生在葉綠體的基質中。"
    assert check_kp(KPDraft(**kp()), src) is None
    assert "source_quote" in check_kp(KPDraft(**kp(quote="捏造的內容不在教材中")), src)
    assert check_kp(KPDraft(**kp(importance=5)), src)
    assert check_kp(KPDraft(**kp(name="暗")), src)


def setup_material(client):
    cid = make_course(client)
    mid = upload(client, cid, "notes_big5.txt").json()["id"]
    return cid, mid


def test_analyze_keeps_only_grounded_points(client, fake_llm):
    cid, mid = setup_material(client)
    fake_llm.push({"knowledge_points": [
        kp(),
        kp(name="光反應", quote="光反應發生在葉綠體的類囊體膜上", summary="光反應在類囊體膜上進行並產生 ATP 與 NADPH。"),
        kp(name="捏造知識點", quote="這句話不在教材裡面喔喔喔"),
        kp(name="暗反應 ", quote=QUOTE_OK),  # duplicate name -> dropped
    ], "uncertain": None})
    r = client.post(f"/api/materials/{mid}/analyze")
    assert r.status_code == 202 and r.json()["status"] == "processing"
    m = client.get(f"/api/materials/{mid}").json()
    assert m["status"] == "ready" and m["knowledge_point_count"] == 2
    kps = client.get(f"/api/materials/{mid}/knowledge-points").json()
    assert {k["name"] for k in kps} == {"暗反應", "光反應"}
    assert kps[0]["page_start"] == 1 and kps[0]["mastery"] is None and kps[0]["material_title"]
    assert client.post(f"/api/materials/{mid}/analyze").json()["error"]["code"] == "ALREADY_ANALYZED"


def test_analyze_retries_when_every_point_is_ungrounded(client, fake_llm):
    _, mid = setup_material(client)
    fake_llm.push({"knowledge_points": [kp(quote="完全捏造的原文內容在這裡")]},
                  {"knowledge_points": [kp()]})
    client.post(f"/api/materials/{mid}/analyze")
    assert client.get(f"/api/materials/{mid}").json()["knowledge_point_count"] == 1
    assert "請修正" in fake_llm.calls[1][-1]["content"]


def test_analyze_failure_is_resumable(client, fake_llm, monkeypatch):
    from app.services import ingest
    from app.agent import orchestrator
    monkeypatch.setattr(ingest, "CHUNK_TARGET", 60)  # one paragraph per chunk
    monkeypatch.setattr(orchestrator, "MIN_CHUNK_CHARS", 10)
    cid = make_course(client)
    mid = upload(client, cid, "notes_big5.txt").json()["id"]
    n = client.get(f"/api/materials/{mid}").json()["chunk_count"]
    assert n >= 3
    first = kp(name="光合作用", quote="光合作用是植物利用光能", summary="植物利用光能把二氧化碳和水轉換成葡萄糖。")
    fake_llm.push({"knowledge_points": [first]}, LLMError("QUOTA_DAILY", "daily"))
    client.post(f"/api/materials/{mid}/analyze")
    m = client.get(f"/api/materials/{mid}").json()
    assert m["status"] == "failed" and m["progress"] == 1 and "繼續分析" in m["error_message"]
    # resume (next day, quota reset): remaining chunks only
    from app.llm import get_llm
    get_llm()._cool_until.clear()
    fake_llm.push(*[{"knowledge_points": []} for _ in range(n - 1)])
    client.post(f"/api/materials/{mid}/analyze")
    m = client.get(f"/api/materials/{mid}").json()
    assert m["status"] == "ready" and m["knowledge_point_count"] == 1 and m["progress"] == n
    assert len(fake_llm.calls) == n + 1  # the failed call is retried on resume


def test_analyze_with_no_points_fails_clearly(client, fake_llm):
    _, mid = setup_material(client)
    fake_llm.push({"knowledge_points": []})
    client.post(f"/api/materials/{mid}/analyze")
    m = client.get(f"/api/materials/{mid}").json()
    assert m["status"] == "failed" and "沒有" in m["error_message"]


def test_analyze_without_llm_configured(client):
    from app.llm import LLMClient, set_llm
    _, mid = setup_material(client)
    set_llm(LLMClient([]))
    assert client.post(f"/api/materials/{mid}/analyze").json()["error"]["code"] == "LLM_NOT_CONFIGURED"
