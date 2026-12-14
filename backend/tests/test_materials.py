from pathlib import Path

from app.services.ingest import Page, chunk_pages
from app.services.search import query_terms, search_chunks

FIX = Path(__file__).parent / "fixtures"


def make_course(client, name="生物"):
    return client.post("/api/courses", json={"name": name}).json()["id"]


def upload(client, course_id, name, data=None, title=None):
    data = data if data is not None else (FIX / name).read_bytes()
    form = {"title": title} if title else {}
    return client.post(f"/api/courses/{course_id}/materials", files={"file": (name, data)}, data=form)


def test_upload_text_pdf(client):
    cid = make_course(client)
    r = upload(client, cid, "text.pdf")
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["page_count"] == 2 and m["status"] == "pending" and m["chunk_count"] >= 1
    assert m["title"] == "text"
    chunks = client.get(f"/api/materials/{m['id']}/chunks").json()
    full = "".join(c["text"] for c in chunks)
    assert "類囊體" in full and "卡爾文循環" in full
    assert chunks[0]["page_start"] == 1 and chunks[-1]["page_end"] == 2


def test_upload_scanned_pdf_rejected(client):
    cid = make_course(client)
    r = upload(client, cid, "scanned.pdf")
    assert r.status_code == 400 and r.json()["error"]["code"] == "SCANNED_PDF"
    assert client.get(f"/api/courses/{cid}/materials").json() == []


def test_upload_big5_txt(client):
    cid = make_course(client)
    r = upload(client, cid, "notes_big5.txt", title="筆記")
    assert r.status_code == 201
    assert r.json()["title"] == "筆記" and r.json()["file_type"] == "txt"


def test_reject_bad_type_and_empty(client):
    cid = make_course(client)
    assert upload(client, cid, "a.docx", b"xx").json()["error"]["code"] == "BAD_FILE_TYPE"
    assert upload(client, cid, "a.txt", b"").json()["error"]["code"] == "EMPTY_FILE"
    assert upload(client, cid, "a.pdf", b"not a pdf").json()["error"]["code"] == "BAD_FILE"


def test_too_many_chars(client, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "max_chars", 50)
    cid = make_course(client)
    assert upload(client, cid, "notes_big5.txt").json()["error"]["code"] == "TOO_LARGE"


def test_delete_material_and_course_cascade(client, db):
    from app.models import Chunk
    cid = make_course(client)
    mid = upload(client, cid, "text.pdf").json()["id"]
    assert client.delete(f"/api/materials/{mid}").status_code == 204
    assert db.query(Chunk).count() == 0
    upload(client, cid, "text.pdf")
    assert client.delete(f"/api/courses/{cid}").status_code == 204
    assert db.query(Chunk).count() == 0


def test_chunking_respects_target_and_pages():
    pages = [Page(1, "甲" * 1000 + "。\n" + "乙" * 1000 + "。"), Page(2, "丙。" * 600)]
    chunks = chunk_pages(pages)
    assert all(len(c.text) <= 2300 for c in chunks)
    assert chunks[0].page_start == 1 and chunks[-1].page_end == 2
    assert "".join(c.text for c in chunks).replace("\n", "").count("丙") == 600


def test_long_unpunctuated_text_is_cut():
    chunks = chunk_pages([Page(1, "字" * 5000)])
    assert len(chunks) >= 3 and sum(len(c.text) for c in chunks) == 5000


def test_query_terms():
    assert query_terms("光合作用") == ["光合作", "合作用"]
    assert "ATP" not in query_terms("ATP 是什麼") and "atp" in query_terms("ATP 是什麼")
    assert "葉綠" in query_terms("葉綠 在哪")


def test_search_chunks_chinese(client, db):
    cid = make_course(client)
    upload(client, cid, "notes_big5.txt")
    other = make_course(client, "化學")
    upload(client, other, "notes_big5.txt")
    hits = search_chunks(db, cid, "卡爾文循環在哪裡進行？")
    assert hits and "卡爾文循環" in hits[0]["text"]
    assert all(h["material_id"] for h in hits)
    # course scoping: results only from this course
    from app.models import Material
    mids = {m.id for m in db.query(Material).filter_by(course_id=cid)}
    assert {h["material_id"] for h in hits} <= mids
    assert search_chunks(db, cid, "量子力學") == []
