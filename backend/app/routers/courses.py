from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import AppError, NotFound
from ..models import Attempt, Course, KnowledgePoint, Material, Question
from ..schemas import CourseCreate, CourseOut, CourseUpdate

router = APIRouter(prefix="/api/courses", tags=["courses"])


def course_stats(db: Session, course: Course) -> CourseOut:
    materials = db.scalar(select(func.count()).where(Material.course_id == course.id)) or 0
    kps = db.scalar(select(func.count()).where(KnowledgePoint.course_id == course.id)) or 0
    assessed = db.scalar(
        select(func.count(distinct(Question.knowledge_point_id)))
        .join(Attempt, Attempt.question_id == Question.id)
        .join(KnowledgePoint, KnowledgePoint.id == Question.knowledge_point_id)
        .where(KnowledgePoint.course_id == course.id)) or 0
    out = CourseOut.model_validate(course)
    out.material_count, out.knowledge_point_count, out.assessed_count = materials, kps, assessed
    out.progress = round(assessed / kps, 4) if kps else 0.0
    return out


def get_course_or_404(db: Session, course_id: int) -> Course:
    course = db.get(Course, course_id)
    if not course:
        raise NotFound("課程")
    return course


@router.get("", response_model=list[CourseOut])
def list_courses(db: Session = Depends(get_db)):
    courses = db.scalars(select(Course).order_by(Course.created_at.desc(), Course.id.desc())).all()
    return [course_stats(db, c) for c in courses]


@router.post("", response_model=CourseOut, status_code=201)
def create_course(body: CourseCreate, db: Session = Depends(get_db)):
    course = Course(name=body.name.strip(), subject=body.subject.strip(),
                    description=body.description.strip())
    db.add(course)
    db.commit()
    db.refresh(course)
    return course_stats(db, course)


@router.get("/{course_id}", response_model=CourseOut)
def get_course(course_id: int, db: Session = Depends(get_db)):
    return course_stats(db, get_course_or_404(db, course_id))


@router.patch("/{course_id}", response_model=CourseOut)
def update_course(course_id: int, body: CourseUpdate, db: Session = Depends(get_db)):
    course = get_course_or_404(db, course_id)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(course, field, value.strip())
    db.commit()
    return course_stats(db, course)


@router.delete("/{course_id}", status_code=204)
def delete_course(course_id: int, db: Session = Depends(get_db)):
    course = get_course_or_404(db, course_id)
    if any(m.status == "processing" for m in course.materials):
        raise AppError("BUSY", "課程中有教材正在分析，請稍後再刪除", 409)
    paths = [Path(m.file_path) for m in course.materials]
    db.delete(course)
    db.commit()
    for p in paths:
        p.unlink(missing_ok=True)
