"""Quiz sessions: choosing what to ask (from recorded performance), grading, and finishing."""
import random
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agent import orchestrator
from ..errors import AppError, NotFound
from ..llm import LLMError
from ..models import (Attempt, Chunk, Course, KnowledgePoint, Material, Question, QuizSession,
                      SessionQuestion)
from ..schemas import (AttemptResult, FinishOut, KPResult, QuestionPublic, SessionItem,
                       SessionOut, SourceOut)
from . import scheduler
from .mastery import knowledge_points_out


def llm_error(e: LLMError) -> AppError:
    status = {"QUOTA": 429, "QUOTA_DAILY": 429, "OVERLOADED": 503,
              "NOT_CONFIGURED": 400, "AUTH": 400}.get(e.code, 502)
    return AppError(f"LLM_{e.code}", f"AI 服務暫時無法使用：{e}", status)


def _priority(kp, today: date) -> tuple:
    if kp.is_weak:
        group = 0
    elif kp.mastery is None:
        group = 1
    elif kp.due_date is not None and kp.due_date <= today:
        group = 2
    else:
        group = 3
    return (group, kp.mastery if kp.mastery is not None else 0.5, kp.attempts)


def difficulty_for(mastery: float | None, weak: bool) -> int:
    if weak:
        return 1
    if mastery is not None and mastery >= 0.85:
        return 3
    return 2


def choose_types(n: int, types: list[str]) -> list[str]:
    types = [t for t in types if t in ("mcq", "short")] or ["mcq"]
    if len(set(types)) == 1:
        return [types[0]] * n
    return ["short" if i % 3 == 2 else "mcq" for i in range(n)]  # about one third short answers


def _ready_kps(db: Session, course_id: int, material_id: int | None, kp_ids: list[int] | None = None):
    kps = knowledge_points_out(db, course_id=course_id, material_id=material_id, kp_ids=kp_ids)
    ready = set(db.scalars(select(Material.id).where(Material.course_id == course_id,
                                                     Material.status == "ready")))
    return [k for k in kps if k.material_id in ready]


def _unused_question(db: Session, kp_id: int, qtype: str) -> Question | None:
    answered = select(Attempt.question_id)
    return db.scalars(select(Question).where(
        Question.knowledge_point_id == kp_id, Question.type == qtype, Question.status == "active",
        Question.id.not_in(answered)).order_by(Question.id).limit(1)).first()


def _least_recent_question(db: Session, kp_id: int, qtype: str | None = None) -> Question | None:
    """For review: prefer a question answered wrong most recently, else the one asked longest ago."""
    q = select(Question).where(Question.knowledge_point_id == kp_id, Question.status == "active")
    if qtype:
        q = q.where(Question.type == qtype)
    questions = db.scalars(q).all()
    if not questions:
        return None

    def key(question):
        last = db.scalars(select(Attempt).where(Attempt.question_id == question.id)
                          .order_by(Attempt.created_at.desc(), Attempt.id.desc()).limit(1)).first()
        if last is None:
            return (1, datetime.min)
        return (0 if last.score < 1 else 2, last.created_at)
    return sorted(questions, key=key)[0]


def _create_session(db: Session, course_id: int, mode: str, questions: list[Question]) -> QuizSession:
    s = QuizSession(course_id=course_id, mode=mode)
    db.add(s)
    db.flush()
    db.add_all(SessionQuestion(session_id=s.id, question_id=q.id, position=i)
               for i, q in enumerate(questions))
    db.commit()
    return s


def start_practice(db: Session, course_id: int, material_id: int | None, count: int,
                   types: list[str], rng=None) -> tuple[QuizSession, str | None]:
    rng = rng or random.Random()
    if not db.get(Course, course_id):
        raise NotFound("課程")
    kps = _ready_kps(db, course_id, material_id)
    if not kps:
        raise AppError("NO_KNOWLEDGE_POINTS", "這個範圍還沒有分析完成的教材，請先到 My Library 上傳並分析教材")
    today = date.today()
    shuffled = kps[:]
    rng.shuffle(shuffled)  # random tie-break inside the same priority
    chosen = sorted(shuffled, key=lambda k: _priority(k, today))[:count]
    notice = None
    if len(chosen) < count:
        notice = f"這個範圍只有 {len(chosen)} 個知識點，因此本次出 {len(chosen)} 題"
    plan_types = choose_types(len(chosen), types)

    questions: dict[int, Question] = {}
    to_generate = []
    for kp, qtype in zip(chosen, plan_types):
        existing = _unused_question(db, kp.id, qtype)
        if existing:
            questions[kp.id] = existing
        else:
            to_generate.append((db.get(KnowledgePoint, kp.id), qtype,
                                difficulty_for(kp.mastery, kp.is_weak)))
    if to_generate:
        try:
            for q in orchestrator.generate_questions(db, to_generate, rng):
                questions[q.knowledge_point_id] = q
        except LLMError as e:
            db.rollback()
            raise llm_error(e) from e
    reused = 0
    for kp in chosen:  # a new question failed validation: fall back to an earlier one for that point
        if kp.id not in questions:
            old = _least_recent_question(db, kp.id)
            if old:
                questions[kp.id] = old
                reused += 1
    ordered = [questions[k.id] for k in chosen if k.id in questions]
    if not ordered:
        raise AppError("GENERATION_FAILED", "AI 產生的題目都沒有通過品質檢查，請再試一次")
    if len(ordered) < len(chosen):
        notice = f"有 {len(chosen) - len(ordered)} 題未通過品質檢查已捨棄，本次共 {len(ordered)} 題"
    elif reused:
        notice = f"有 {reused} 題新題目未通過品質檢查，改用之前做過的題目"
    return _create_session(db, course_id, "practice", ordered), notice


def start_review(db: Session, course_id: int | None, rng=None) -> tuple[QuizSession, str | None]:
    from ..models import ReviewState
    today = date.today()
    q = (select(KnowledgePoint).join(ReviewState, ReviewState.knowledge_point_id == KnowledgePoint.id)
         .join(Material, Material.id == KnowledgePoint.material_id)
         .where(ReviewState.due_date <= today, Material.status == "ready")
         .order_by(ReviewState.due_date, ReviewState.box))
    if course_id is not None:
        q = q.where(KnowledgePoint.course_id == course_id)
    due = db.scalars(q.limit(scheduler.DAILY_LIMIT)).all()
    if not due:
        raise AppError("NOTHING_DUE", "今天沒有需要複習的知識點")
    target_course = course_id or due[0].course_id
    due = [kp for kp in due if kp.course_id == target_course]  # one course per session
    questions, missing = [], []
    for kp in due:
        existing = _least_recent_question(db, kp.id)
        if existing:
            questions.append(existing)
        else:
            missing.append((kp, "mcq", 2))
    if missing:
        try:
            questions += orchestrator.generate_questions(db, missing, rng)
        except LLMError as e:
            if not questions:
                db.rollback()
                raise llm_error(e) from e
    if not questions:
        raise AppError("GENERATION_FAILED", "無法為到期知識點準備題目，請稍後再試")
    return _create_session(db, target_course, "review", questions), None


# ---------------------------------------------------------------- answering

def _source(db: Session, q: Question) -> SourceOut:
    chunk = db.get(Chunk, q.source_chunk_id)
    material = db.get(Material, chunk.material_id)
    return SourceOut(chunk_id=chunk.id, material_id=material.id, material_title=material.title,
                     page_start=chunk.page_start, page_end=chunk.page_end, quote=q.source_quote)


def attempt_result(db: Session, a: Attempt) -> AttemptResult:
    q = a.question
    return AttemptResult(attempt_id=a.id, question_id=q.id, user_answer=a.user_answer, score=a.score,
                         graded_by=a.graded_by, ai_feedback=a.ai_feedback, ai_uncertain=a.ai_uncertain,
                         correct_option=q.correct_option, reference_answer=q.reference_answer,
                         rubric=q.rubric, explanation=q.explanation, source=_source(db, q))


def get_session(db: Session, session_id: int) -> QuizSession:
    s = db.get(QuizSession, session_id)
    if not s:
        raise NotFound("測驗")
    return s


def session_out(db: Session, s: QuizSession, notice: str | None = None) -> SessionOut:
    items = []
    for sq in s.items:
        q = sq.question
        a = db.scalars(select(Attempt).where(Attempt.quiz_session_id == s.id,
                                             Attempt.question_id == q.id)).first()
        items.append(SessionItem(
            question=QuestionPublic(id=q.id, type=q.type, stem=q.stem, options=q.options,
                                    difficulty=q.difficulty, knowledge_point_id=q.knowledge_point_id,
                                    knowledge_point_name=q.knowledge_point.name),
            result=attempt_result(db, a) if a else None))
    course = db.get(Course, s.course_id)
    return SessionOut(id=s.id, course_id=s.course_id, course_name=course.name, mode=s.mode,
                      started_at=s.started_at, finished_at=s.finished_at, score=s.score, items=items,
                      notice=notice)


def answer(db: Session, session_id: int, question_id: int, raw_answer: str) -> AttemptResult:
    s = get_session(db, session_id)
    if s.finished_at:
        raise AppError("FINISHED", "這次測驗已經結束", 409)
    if question_id not in {sq.question_id for sq in s.items}:
        raise AppError("NOT_IN_SESSION", "這題不屬於這次測驗")
    if db.scalars(select(Attempt).where(Attempt.quiz_session_id == s.id,
                                        Attempt.question_id == question_id)).first():
        raise AppError("ALREADY_ANSWERED", "這題已經作答過了", 409)
    q = db.get(Question, question_id)
    text = raw_answer.strip()
    feedback, uncertain = None, False
    if q.type == "mcq":
        if text not in {"0", "1", "2", "3"}:
            raise AppError("BAD_ANSWER", "請選擇一個選項")
        score, graded_by = (1.0 if int(text) == q.correct_option else 0.0), "rule"
    elif not text:
        score, graded_by, feedback = 0.0, "rule", "沒有作答"
    else:
        try:
            g = orchestrator.grade_short_answer(q, text)
        except LLMError as e:
            raise llm_error(e) from e
        score, graded_by, uncertain = g.score, "ai", not g.confident
        parts = [g.feedback.strip()]
        if g.missing_points:
            parts.append("缺少的要點：" + "；".join(g.missing_points))
        feedback = "\n".join(p for p in parts if p)
    a = Attempt(question_id=q.id, quiz_session_id=s.id, user_answer=text, score=score,
                graded_by=graded_by, ai_feedback=feedback, ai_uncertain=uncertain)
    db.add(a)
    db.commit()
    db.refresh(a)
    return attempt_result(db, a)


def appeal(db: Session, attempt_id: int, score: float) -> AttemptResult:
    a = db.get(Attempt, attempt_id)
    if not a:
        raise NotFound("作答紀錄")
    if a.question.type != "short":
        raise AppError("NOT_APPEALABLE", "選擇題由標準答案自動批改，無法改分")
    if score not in (0, 0.5, 1):
        raise AppError("BAD_SCORE", "分數只能是 0、0.5 或 1")
    a.score, a.graded_by = score, "user"
    db.commit()
    return attempt_result(db, a)


def finish(db: Session, session_id: int, today: date | None = None) -> FinishOut:
    s = get_session(db, session_id)
    attempts = db.scalars(select(Attempt).where(Attempt.quiz_session_id == s.id)).all()
    if not attempts:
        raise AppError("NO_ANSWERS", "至少要作答一題才能結束測驗")
    by_kp: dict[int, list[float]] = {}
    for a in attempts:
        by_kp.setdefault(a.question.knowledge_point_id, []).append(a.score)
    if s.finished_at is None:
        for kp_id, scores in by_kp.items():
            scheduler.record_result(db, kp_id, scheduler.passed(scores), today)
        s.finished_at = datetime.now()
        s.score = round(sum(a.score for a in attempts) / len(attempts), 4)
        db.commit()
    kps = {k.id: k for k in knowledge_points_out(db, kp_ids=list(by_kp))}
    return FinishOut(session_id=s.id, score=s.score, answered=len(attempts), total=len(s.items),
                     knowledge_points=[KPResult(
                         knowledge_point_id=kp_id, name=kps[kp_id].name, scores=scores,
                         passed=scheduler.passed(scores), box=kps[kp_id].box,
                         due_date=kps[kp_id].due_date, mastery=kps[kp_id].mastery)
                         for kp_id, scores in by_kp.items()])
