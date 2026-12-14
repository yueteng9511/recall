"""Simplified Leitner spaced repetition, one schedule per knowledge point."""
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from ..models import ReviewState

INTERVALS = {1: 1, 2: 2, 3: 4, 4: 7, 5: 15}  # box -> days until next review
DAILY_LIMIT = 20


def passed(scores: list[float]) -> bool:
    """A knowledge point passes a session when no answer was fully wrong and the mean is >= 0.75."""
    return bool(scores) and min(scores) >= 0.5 and sum(scores) / len(scores) >= 0.75


def next_box(current: int | None, ok: bool) -> int:
    if not ok:
        return 1
    return min((current or 0) + 1, 5)


def record_result(db: Session, kp_id: int, ok: bool, today: date | None = None) -> ReviewState:
    today = today or date.today()
    rs = db.get(ReviewState, kp_id)
    if rs is None:
        rs = ReviewState(knowledge_point_id=kp_id, box=0, due_date=today)
        db.add(rs)
    rs.box = next_box(rs.box or None, ok)
    rs.due_date = today + timedelta(days=INTERVALS[rs.box])
    rs.last_reviewed_at = datetime.now()
    return rs
