"""Mastery and weakness are computed only from stored attempts — never from an AI opinion."""
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Attempt, Chunk, KnowledgePoint, Material, Question, ReviewState
from ..schemas import KnowledgePointOut

WINDOW = 5            # most recent attempts considered
DECAY = 0.8           # each older attempt weighs 0.8x the next newer one
TYPE_WEIGHT = {"mcq": 1.0, "short": 0.7}
MIN_ATTEMPTS = 2      # fewer attempts -> "not assessed yet"
WEAK_BELOW = 0.6


def mastery_from(attempts: list[tuple[float, str]]) -> float | None:
    """attempts: (score, question_type), newest first."""
    recent = attempts[:WINDOW]
    if len(recent) < MIN_ATTEMPTS:
        return None
    num = den = 0.0
    for i, (score, qtype) in enumerate(recent):
        w = (DECAY ** i) * TYPE_WEIGHT.get(qtype, 1.0)
        num += w * score
        den += w
    return round(num / den, 4)


def is_weak(mastery: float | None) -> bool:
    return mastery is not None and mastery < WEAK_BELOW


def level(mastery: float | None) -> str:
    if mastery is None:
        return "unassessed"
    if mastery < WEAK_BELOW:
        return "weak"
    return "medium" if mastery < 0.85 else "strong"


def attempts_by_kp(db: Session, kp_ids: list[int]) -> dict[int, list[tuple[float, str]]]:
    out: dict[int, list[tuple[float, str]]] = defaultdict(list)
    if not kp_ids:
        return out
    rows = db.execute(
        select(Question.knowledge_point_id, Attempt.score, Question.type)
        .join(Attempt, Attempt.question_id == Question.id)
        .where(Question.knowledge_point_id.in_(kp_ids))
        .order_by(Attempt.created_at.desc(), Attempt.id.desc()))
    for kp_id, score, qtype in rows:
        out[kp_id].append((score, qtype))
    return out


def knowledge_points_out(db: Session, course_id: int | None = None, material_id: int | None = None,
                         kp_ids: list[int] | None = None) -> list[KnowledgePointOut]:
    q = (select(KnowledgePoint, Chunk.page_start, Chunk.page_end, Material.title, ReviewState)
         .join(Chunk, Chunk.id == KnowledgePoint.source_chunk_id)
         .join(Material, Material.id == KnowledgePoint.material_id)
         .outerjoin(ReviewState, ReviewState.knowledge_point_id == KnowledgePoint.id))
    if course_id is not None:
        q = q.where(KnowledgePoint.course_id == course_id)
    if material_id is not None:
        q = q.where(KnowledgePoint.material_id == material_id)
    if kp_ids is not None:
        q = q.where(KnowledgePoint.id.in_(kp_ids))
    rows = db.execute(q.order_by(KnowledgePoint.material_id, KnowledgePoint.source_chunk_id,
                                 KnowledgePoint.id)).all()
    history = attempts_by_kp(db, [r[0].id for r in rows])
    result = []
    for kp, ps, pe, title, rs in rows:
        out = KnowledgePointOut.model_validate(kp)
        out.page_start, out.page_end, out.material_title = ps, pe, title
        out.attempts = len(history[kp.id])
        out.mastery = mastery_from(history[kp.id])
        out.is_weak = is_weak(out.mastery)
        if rs:
            out.box, out.due_date = rs.box, rs.due_date
        result.append(out)
    return result
