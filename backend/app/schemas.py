from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CourseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    subject: str = Field(default="", max_length=50)
    description: str = Field(default="", max_length=1000)


class CourseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    subject: str | None = Field(default=None, max_length=50)
    description: str | None = Field(default=None, max_length=1000)


class CourseOut(ORM):
    id: int
    name: str
    subject: str
    description: str
    created_at: datetime
    material_count: int = 0
    knowledge_point_count: int = 0
    assessed_count: int = 0
    progress: float = 0.0  # share of knowledge points answered at least once


class MaterialOut(ORM):
    id: int
    course_id: int
    title: str
    file_type: str
    page_count: int
    char_count: int
    status: str
    error_message: str | None
    progress: int
    created_at: datetime
    analyzed_at: datetime | None
    chunk_count: int = 0
    knowledge_point_count: int = 0


class ChunkOut(ORM):
    id: int
    seq: int
    page_start: int
    page_end: int
    text: str


class KnowledgePointOut(ORM):
    id: int
    course_id: int
    material_id: int
    name: str
    summary: str
    importance: int
    source_chunk_id: int
    source_quote: str
    page_start: int | None = None
    page_end: int | None = None
    material_title: str | None = None
    mastery: float | None = None   # None = not enough attempts yet
    attempts: int = 0
    is_weak: bool = False
    box: int | None = None
    due_date: date | None = None


class GenerateRequest(BaseModel):
    course_id: int
    material_id: int | None = None
    count: int = Field(default=5, ge=1, le=10)
    types: list[str] = Field(default_factory=lambda: ["mcq", "short"])


class ReviewStartRequest(BaseModel):
    course_id: int | None = None


class AnswerRequest(BaseModel):
    question_id: int
    answer: str = Field(max_length=2000)


class AppealRequest(BaseModel):
    score: float


class SourceOut(BaseModel):
    chunk_id: int
    material_id: int
    material_title: str
    page_start: int
    page_end: int
    quote: str


class QuestionPublic(BaseModel):
    id: int
    type: str
    stem: str
    options: list[str] | None
    difficulty: int
    knowledge_point_id: int
    knowledge_point_name: str


class AttemptResult(BaseModel):
    attempt_id: int
    question_id: int
    user_answer: str
    score: float
    graded_by: str
    ai_feedback: str | None
    ai_uncertain: bool
    correct_option: int | None
    reference_answer: str | None
    rubric: list[str] | None
    explanation: str
    source: SourceOut


class SessionItem(BaseModel):
    question: QuestionPublic
    result: AttemptResult | None = None


class SessionOut(BaseModel):
    id: int
    course_id: int
    course_name: str
    mode: str
    started_at: datetime
    finished_at: datetime | None
    score: float | None
    items: list[SessionItem]
    notice: str | None = None


class KPResult(BaseModel):
    knowledge_point_id: int
    name: str
    scores: list[float]
    passed: bool
    box: int
    due_date: date
    mastery: float | None


class FinishOut(BaseModel):
    session_id: int
    score: float
    answered: int
    total: int
    knowledge_points: list[KPResult]


class WrongQuestionOut(BaseModel):
    question_id: int
    stem: str
    type: str
    user_answer: str
    score: float
    answered_at: datetime
    correct_answer: str
    knowledge_point_id: int
    knowledge_point_name: str
    material_title: str


class DayStat(BaseModel):
    date: date
    attempts: int
    accuracy: float | None


class AnalyticsOut(BaseModel):
    course_id: int
    total_attempts: int
    accuracy: float | None
    knowledge_point_count: int
    level_counts: dict[str, int]
    knowledge_points: list[KnowledgePointOut]
    weak: list[KnowledgePointOut]
    trend: list[DayStat]


class AdviceItemOut(BaseModel):
    knowledge_point_id: int
    knowledge_point_name: str
    mastery: float | None
    title: str
    advice: str


class AdviceOut(BaseModel):
    items: list[AdviceItemOut]
    uncertain: str | None
    based_on: str


class CourseDue(BaseModel):
    course_id: int
    course_name: str
    due: int


class ReviewTodayOut(BaseModel):
    total_due: int
    by_course: list[CourseDue]
    knowledge_points: list[KnowledgePointOut]


class DashboardOut(BaseModel):
    due_today: int
    due_by_course: list[CourseDue]
    unpracticed: int
    courses: list[CourseOut]
    last7: list[DayStat]
    weak: list[KnowledgePointOut]
    recent_sessions: list[dict]
    llm_configured: bool


class TutorAsk(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


class Citation(BaseModel):
    chunk_id: int
    material_id: int
    material_title: str
    page_start: int
    page_end: int
    text: str


class TutorMessageOut(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime
    citations: list[Citation] = []
    uncertain: str | None = None
