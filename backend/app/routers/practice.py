from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import NotFound
from ..models import Question
from ..schemas import (AnswerRequest, AppealRequest, AttemptResult, FinishOut, GenerateRequest,
                       ReviewStartRequest, SessionOut, WrongQuestionOut)
from ..services import practice
from .courses import get_course_or_404

router = APIRouter(tags=["practice"])


@router.post("/api/practice/generate", response_model=SessionOut, status_code=201)
def generate(body: GenerateRequest, db: Session = Depends(get_db)):
    s, notice = practice.start_practice(db, body.course_id, body.material_id, body.count, body.types)
    return practice.session_out(db, s, notice)


@router.post("/api/review/start", response_model=SessionOut, status_code=201)
def review_start(body: ReviewStartRequest, db: Session = Depends(get_db)):
    s, notice = practice.start_review(db, body.course_id)
    return practice.session_out(db, s, notice)


@router.get("/api/quiz-sessions/{session_id}", response_model=SessionOut)
def get_session(session_id: int, db: Session = Depends(get_db)):
    return practice.session_out(db, practice.get_session(db, session_id))


@router.post("/api/quiz-sessions/{session_id}/answers", response_model=AttemptResult)
def answer(session_id: int, body: AnswerRequest, db: Session = Depends(get_db)):
    return practice.answer(db, session_id, body.question_id, body.answer)


@router.post("/api/quiz-sessions/{session_id}/finish", response_model=FinishOut)
def finish(session_id: int, db: Session = Depends(get_db)):
    return practice.finish(db, session_id)


@router.patch("/api/attempts/{attempt_id}", response_model=AttemptResult)
def appeal(attempt_id: int, body: AppealRequest, db: Session = Depends(get_db)):
    return practice.appeal(db, attempt_id, body.score)


@router.post("/api/questions/{question_id}/flag", status_code=204)
def flag(question_id: int, db: Session = Depends(get_db)):
    q = db.get(Question, question_id)
    if not q:
        raise NotFound("題目")
    q.status = "flagged"
    db.commit()


@router.get("/api/courses/{course_id}/wrong-questions", response_model=list[WrongQuestionOut])
def wrong_questions(course_id: int, db: Session = Depends(get_db)):
    get_course_or_404(db, course_id)
    rows = db.execute(text(
        """SELECT w.question_id, w.user_answer, w.score, w.created_at AS answered_at,
                  q.stem, q.type, q.options, q.correct_option, q.reference_answer,
                  k.id AS kp_id, k.name AS kp_name, m.title AS material_title
           FROM wrong_questions w
           JOIN questions q ON q.id = w.question_id
           JOIN knowledge_points k ON k.id = q.knowledge_point_id
           JOIN materials m ON m.id = k.material_id
           WHERE k.course_id = :cid AND q.status = 'active'
           ORDER BY w.created_at DESC"""), {"cid": course_id}).mappings()
    out = []
    import json
    for r in rows:
        if r["type"] == "mcq":
            opts = json.loads(r["options"])
            correct = f"{'ABCD'[r['correct_option']]}. {opts[r['correct_option']]}"
            ua = r["user_answer"]
            user = f"{'ABCD'[int(ua)]}. {opts[int(ua)]}" if ua in ("0", "1", "2", "3") else ua
        else:
            correct, user = r["reference_answer"], r["user_answer"]
        out.append(WrongQuestionOut(question_id=r["question_id"], stem=r["stem"], type=r["type"],
                                    user_answer=user, score=r["score"], answered_at=r["answered_at"],
                                    correct_answer=correct, knowledge_point_id=r["kp_id"],
                                    knowledge_point_name=r["kp_name"], material_title=r["material_title"]))
    return out
