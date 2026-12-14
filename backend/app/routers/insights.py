"""Analytics, dashboard, today's review list, and the AI tutor."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..agent import orchestrator
from ..db import get_db
from ..errors import AppError
from ..llm import LLMError, get_llm
from ..models import (Attempt, Chunk, Course, KnowledgePoint, Material, Question, QuizSession,
                      ReviewState, TutorMessage)
from ..schemas import (AdviceItemOut, AdviceOut, AnalyticsOut, Citation, CourseDue, DashboardOut,
                       DayStat, ReviewTodayOut, TutorAsk, TutorMessageOut)
from ..services import scheduler, tutor
from ..services.mastery import knowledge_points_out, level
from ..services.practice import llm_error
from .courses import course_stats, get_course_or_404
from .practice import wrong_questions

router = APIRouter(tags=["insights"])


def _daily(db: Session, days: int, course_id: int | None = None) -> list[DayStat]:
    start = date.today() - timedelta(days=days - 1)
    q = (select(func.date(Attempt.created_at), func.count(), func.avg(Attempt.score))
         .where(Attempt.created_at >= datetime.combine(start, datetime.min.time())))
    if course_id is not None:
        q = (q.join(Question, Question.id == Attempt.question_id)
             .join(KnowledgePoint, KnowledgePoint.id == Question.knowledge_point_id)
             .where(KnowledgePoint.course_id == course_id))
    rows = {d: (n, avg) for d, n, avg in db.execute(q.group_by(func.date(Attempt.created_at)))}
    out = []
    for i in range(days):
        d = start + timedelta(days=i)
        n, avg = rows.get(d.isoformat(), (0, None))
        out.append(DayStat(date=d, attempts=n, accuracy=round(avg, 4) if avg is not None else None))
    return out


@router.get("/api/courses/{course_id}/analytics", response_model=AnalyticsOut)
def analytics(course_id: int, days: int = Query(default=14, ge=7, le=60), db: Session = Depends(get_db)):
    get_course_or_404(db, course_id)
    kps = knowledge_points_out(db, course_id=course_id)
    counts = {"unassessed": 0, "weak": 0, "medium": 0, "strong": 0}
    for k in kps:
        counts[level(k.mastery)] += 1
    total, avg = db.execute(
        select(func.count(Attempt.id), func.avg(Attempt.score))
        .join(Question, Question.id == Attempt.question_id)
        .join(KnowledgePoint, KnowledgePoint.id == Question.knowledge_point_id)
        .where(KnowledgePoint.course_id == course_id)).one()
    weak = sorted([k for k in kps if k.is_weak], key=lambda k: k.mastery)
    return AnalyticsOut(course_id=course_id, total_attempts=total,
                        accuracy=round(avg, 4) if avg is not None else None,
                        knowledge_point_count=len(kps), level_counts=counts,
                        knowledge_points=kps, weak=weak, trend=_daily(db, days, course_id))


@router.post("/api/courses/{course_id}/analytics/advice", response_model=AdviceOut)
def advice(course_id: int, db: Session = Depends(get_db)):
    get_course_or_404(db, course_id)
    assessed = [k for k in knowledge_points_out(db, course_id=course_id) if k.mastery is not None]
    if not assessed:
        raise AppError("NOT_ENOUGH_DATA", "作答資料還不夠：每個知識點至少作答 2 次後才會評估掌握度並產生建議")
    weak = [k for k in assessed if k.is_weak]
    focus = sorted(weak or assessed, key=lambda k: k.mastery)[:6]
    based_on = "弱點知識點" if weak else "目前掌握度最低的知識點（尚無弱點）"
    wrong = [w for w in wrong_questions(course_id, db) if w.knowledge_point_id in {k.id for k in focus}][:10]
    try:
        out = orchestrator.learning_advice(focus, wrong)
    except LLMError as e:
        raise llm_error(e) from e
    by_id = {k.id: k for k in focus}
    return AdviceOut(items=[AdviceItemOut(knowledge_point_id=i.kp_id, knowledge_point_name=by_id[i.kp_id].name,
                                          mastery=by_id[i.kp_id].mastery, title=i.title, advice=i.advice)
                            for i in out.items], uncertain=out.uncertain, based_on=based_on)


def _due(db: Session, course_id: int | None = None):
    today = date.today()
    q = (select(KnowledgePoint.id, KnowledgePoint.course_id)
         .join(ReviewState, ReviewState.knowledge_point_id == KnowledgePoint.id)
         .join(Material, Material.id == KnowledgePoint.material_id)
         .where(ReviewState.due_date <= today, Material.status == "ready")
         .order_by(ReviewState.due_date, ReviewState.box))
    if course_id is not None:
        q = q.where(KnowledgePoint.course_id == course_id)
    return db.execute(q).all()


def _due_by_course(db: Session, rows) -> list[CourseDue]:
    counts: dict[int, int] = {}
    for _, cid in rows:
        counts[cid] = counts.get(cid, 0) + 1
    names = dict(db.execute(select(Course.id, Course.name).where(Course.id.in_(counts))).all())
    return [CourseDue(course_id=c, course_name=names[c], due=n) for c, n in counts.items()]


@router.get("/api/review/today", response_model=ReviewTodayOut)
def review_today(course_id: int | None = None, db: Session = Depends(get_db)):
    rows = _due(db, course_id)
    ids = [kp_id for kp_id, _ in rows[:scheduler.DAILY_LIMIT]]
    kps = {k.id: k for k in knowledge_points_out(db, kp_ids=ids)}
    return ReviewTodayOut(total_due=len(rows), by_course=_due_by_course(db, rows),
                          knowledge_points=[kps[i] for i in ids])


@router.get("/api/dashboard", response_model=DashboardOut)
def dashboard(db: Session = Depends(get_db)):
    rows = _due(db)
    practiced = select(Question.knowledge_point_id).join(Attempt, Attempt.question_id == Question.id)
    unpracticed = db.scalar(select(func.count()).select_from(KnowledgePoint)
                            .join(Material, Material.id == KnowledgePoint.material_id)
                            .where(Material.status == "ready", KnowledgePoint.id.not_in(practiced))) or 0
    courses = [course_stats(db, c) for c in db.scalars(select(Course).order_by(Course.created_at.desc()))]
    weak = sorted([k for k in knowledge_points_out(db) if k.is_weak], key=lambda k: k.mastery)[:5]
    sessions = db.execute(
        select(QuizSession.id, QuizSession.mode, QuizSession.score, QuizSession.finished_at, Course.name)
        .join(Course, Course.id == QuizSession.course_id)
        .where(QuizSession.finished_at.is_not(None))
        .order_by(QuizSession.finished_at.desc()).limit(5)).all()
    return DashboardOut(
        due_today=len(rows), due_by_course=_due_by_course(db, rows), unpracticed=unpracticed,
        courses=courses, last7=_daily(db, 7), weak=weak,
        recent_sessions=[{"id": s.id, "mode": s.mode, "score": s.score, "finished_at": s.finished_at,
                          "course_name": s.name} for s in sessions],
        llm_configured=get_llm().configured)


# ---------------------------------------------------------------- tutor

def _citations(db: Session, ids: list[int]) -> list[Citation]:
    out = []
    for cid in ids:
        c = db.get(Chunk, cid)
        if c is None:
            continue
        out.append(Citation(chunk_id=c.id, material_id=c.material_id, material_title=c.material.title,
                            page_start=c.page_start, page_end=c.page_end, text=c.text))
    return out


def _message_out(db: Session, m: TutorMessage, uncertain: str | None = None) -> TutorMessageOut:
    return TutorMessageOut(id=m.id, role=m.role, content=m.content, created_at=m.created_at,
                           citations=_citations(db, m.cited_chunk_ids or []), uncertain=uncertain)


@router.get("/api/courses/{course_id}/tutor/messages", response_model=list[TutorMessageOut])
def tutor_messages(course_id: int, db: Session = Depends(get_db)):
    get_course_or_404(db, course_id)
    msgs = db.scalars(select(TutorMessage).where(TutorMessage.course_id == course_id)
                      .order_by(TutorMessage.id)).all()
    return [_message_out(db, m) for m in msgs]


@router.delete("/api/courses/{course_id}/tutor/messages", status_code=204)
def clear_tutor(course_id: int, db: Session = Depends(get_db)):
    get_course_or_404(db, course_id)
    db.query(TutorMessage).filter(TutorMessage.course_id == course_id).delete()
    db.commit()


@router.post("/api/courses/{course_id}/tutor/messages", response_model=list[TutorMessageOut])
def tutor_ask(course_id: int, body: TutorAsk, db: Session = Depends(get_db)):
    """Returns the stored user message and the assistant reply."""
    get_course_or_404(db, course_id)
    question = body.question.strip()
    history = [(m.role, m.content) for m in reversed(db.scalars(
        select(TutorMessage).where(TutorMessage.course_id == course_id)
        .order_by(TutorMessage.id.desc()).limit(6)).all())]
    last_user = next((t for r, t in reversed(history) if r == "user"), "")
    ctx = tutor.build_context(db, course_id, question, history_text=last_user)
    uncertain = None
    if ctx.mode == "empty":
        answer, cited = "這門課還沒有分析完成的教材，請先到 My Library 上傳並分析教材。", []
        uncertain = "課程沒有可用的教材段落"
    else:
        weak = [k.name for k in knowledge_points_out(db, course_id=course_id) if k.is_weak][:5]
        try:
            out = orchestrator.tutor_answer(question, ctx.chunks, weak, history, ctx.kp_lines, ctx.mode)
        except LLMError as e:
            raise llm_error(e) from e
        answer, cited, uncertain = out.answer, out.cited_chunk_ids, out.uncertain
    user_msg = TutorMessage(course_id=course_id, role="user", content=question, cited_chunk_ids=[])
    bot_msg = TutorMessage(course_id=course_id, role="assistant", content=answer, cited_chunk_ids=cited)
    db.add_all([user_msg, bot_msg])
    db.commit()
    return [_message_out(db, user_msg), _message_out(db, bot_msg, uncertain)]
