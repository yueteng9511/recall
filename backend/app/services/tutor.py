"""Builds the material context for an AI tutor question.

Keyword search alone fails when the student asks in Chinese about English slides, or asks a
broad question ("what is important in chapter 1?") that shares no words with any paragraph.
So the context is built in three layers:
1. paragraphs that match the question's words;
2. paragraphs behind knowledge points whose (Chinese) name or summary matches the question;
3. if that is still thin, an overview: paragraphs holding the course's core knowledge points,
   in reading order, up to a character budget.
The knowledge point list is always sent too, so overview questions can be answered from it.
"""
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Chunk, KnowledgePoint, Material
from .search import query_terms, search_chunks

CHAR_BUDGET = 12000
MIN_MATCHED = 2
MAX_KPS_LISTED = 40


@dataclass
class TutorContext:
    chunks: list[dict] = field(default_factory=list)
    kp_lines: list[str] = field(default_factory=list)
    mode: str = "matched"  # matched | followup | overview | empty


def _chunk_dict(c: Chunk) -> dict:
    return {"chunk_id": c.id, "material_id": c.material_id, "material_title": c.material.title,
            "page_start": c.page_start, "page_end": c.page_end, "text": c.text}


def build_context(db: Session, course_id: int, question: str, history_text: str = "") -> TutorContext:
    kps = db.scalars(
        select(KnowledgePoint).join(Material, Material.id == KnowledgePoint.material_id)
        .where(KnowledgePoint.course_id == course_id, Material.status != "deleted")
        .order_by(KnowledgePoint.material_id, KnowledgePoint.source_chunk_id, KnowledgePoint.id)).all()
    all_chunks = db.scalars(
        select(Chunk).join(Material, Material.id == Chunk.material_id)
        .where(Material.course_id == course_id, Material.status == "ready")
        .order_by(Chunk.material_id, Chunk.id)).all()
    ctx = TutorContext(kp_lines=[
        f"- {k.name}（{'核心' if k.importance >= 3 else '一般'}，段落 [{k.source_chunk_id}]）"
        for k in sorted(kps, key=lambda k: -k.importance)[:MAX_KPS_LISTED]])
    if not all_chunks:
        ctx.mode = "empty"
        return ctx
    by_id = {c.id: c for c in all_chunks}

    picked: list[int] = []
    used = 0

    def add(cid: int) -> None:
        nonlocal used
        c = by_id.get(cid)
        if c is None or cid in picked or used + len(c.text) > CHAR_BUDGET:
            return
        picked.append(cid)
        used += len(c.text)

    # 1. direct keyword matches (the question, plus the last turn for follow-ups like "再解釋一次")
    for hit in search_chunks(db, course_id, question, k=6):
        add(hit["chunk_id"])
    if not picked and history_text:
        for hit in search_chunks(db, course_id, history_text, k=3):
            add(hit["chunk_id"])
        if picked:
            ctx.mode = "followup"

    # 2. knowledge point bridge: KP names and summaries are Chinese even for English material
    terms = query_terms(question)
    if terms:
        scored = []
        for k in kps:
            body = f"{k.name} {k.summary}".lower()
            s = sum(1 for t in terms if t in body)
            if s:
                scored.append((-s, -k.importance, k.source_chunk_id))
        for _, _, cid in sorted(scored)[:6]:
            add(cid)

    # 3. overview fallback for broad or cross-language questions
    if len(picked) < min(MIN_MATCHED, len(all_chunks)):
        ctx.mode = "overview"
        core = sorted({k.source_chunk_id for k in kps if k.importance >= 3})
        for cid in core + [c.id for c in all_chunks]:
            add(cid)

    order = {c.id: i for i, c in enumerate(all_chunks)}
    ctx.chunks = [_chunk_dict(by_id[cid]) for cid in sorted(picked, key=order.get)]
    return ctx
