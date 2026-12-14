"""Schemas for LLM output plus the deterministic checks every output must pass."""
import re
import unicodedata

from pydantic import BaseModel, Field


def norm(text: str) -> str:
    """For quote matching: NFKC (full/half-width), drop whitespace, unify common punctuation."""
    text = unicodedata.normalize("NFKC", text or "")
    text = text.translate(str.maketrans({"「": '"', "」": '"', "『": '"', "』": '"', "“": '"', "”": '"',
                                         "‘": "'", "’": "'", "、": ","}))
    return re.sub(r"\s+", "", text).lower()


def quote_in_source(quote: str, source: str, min_len: int = 6) -> bool:
    q = norm(quote).strip("….。\"'")
    return len(q) >= min_len and q in norm(source)


# ---- knowledge extraction ----

class KPDraft(BaseModel):
    name: str
    summary: str
    importance: int = 2
    source_quote: str


class KPExtraction(BaseModel):
    knowledge_points: list[KPDraft] = Field(default_factory=list)
    uncertain: str | None = None


def check_kp(kp: KPDraft, source: str) -> str | None:
    """Return a problem description, or None when the knowledge point is acceptable."""
    if not 2 <= len(kp.name.strip()) <= 40:
        return f"知識點名稱長度不符（{kp.name!r}）"
    if not 10 <= len(kp.summary.strip()) <= 300:
        return f"知識點「{kp.name}」的說明長度不符"
    if kp.importance not in (1, 2, 3):
        return f"知識點「{kp.name}」的 importance 必須是 1、2 或 3"
    if not quote_in_source(kp.source_quote, source):
        return f"知識點「{kp.name}」的 source_quote 不是教材原文的逐字片段"
    return None


# ---- question generation ----

class QDraft(BaseModel):
    kp_id: int
    type: str
    stem: str
    options: list[str] | None = None
    correct_option: int | None = None
    reference_answer: str | None = None
    rubric: list[str] | None = None
    explanation: str = ""
    source_quote: str = ""
    difficulty: int = 2


class QBatch(BaseModel):
    questions: list[QDraft] = Field(default_factory=list)
    uncertain: str | None = None


# Options are shuffled after generation, so an explanation must never point at a position.
_POSITION = re.compile(r"選項\s*[A-Da-d一二三四1-4]|第\s*[一二三四1-4]\s*(個|項)?選項|[選答]\s*[（(]?[A-Da-d][）)]?(?![A-Za-z])|答案[是為]\s*[A-Da-d](?![A-Za-z])|option\s*[A-Da-d1-4]\b", re.I)

_BANNED = ("以上皆是", "以上皆非", "以上都是", "以上都不是", "all of the above", "none of the above")


def check_question(q: QDraft, expected_type: str, source: str, existing_stems: set[str]) -> str | None:
    label = f"kp_id={q.kp_id} 的題目"
    if q.type != expected_type:
        return f"{label}題型應為 {expected_type}"
    if not 8 <= len(q.stem.strip()) <= 300:
        return f"{label}題幹長度不符"
    if norm(q.stem) in existing_stems:
        return f"{label}與已有題目重複"
    if not 5 <= len(q.explanation.strip()) <= 500:
        return f"{label}缺少解析"
    if q.type == "mcq" and _POSITION.search(q.explanation):
        return f"{label}的解析不可提到選項的字母或位置（選項順序會被打亂），請直接寫出正確內容"
    if q.difficulty not in (1, 2, 3):
        return f"{label}difficulty 必須是 1–3"
    if not quote_in_source(q.source_quote, source):
        return f"{label}的 source_quote 不是教材原文的逐字片段"
    if q.type == "mcq":
        opts = [o.strip() for o in (q.options or [])]
        if len(opts) != 4 or any(not o for o in opts):
            return f"{label}必須剛好有 4 個非空選項"
        if len({norm(o) for o in opts}) != 4:
            return f"{label}選項重複"
        if any(b in norm(o) for o in opts for b in _BANNED):
            return f"{label}不可使用「以上皆是／以上皆非」"
        if q.correct_option not in (0, 1, 2, 3):
            return f"{label}correct_option 必須是 0–3"
    elif q.type == "short":
        if not q.reference_answer or not 2 <= len(q.reference_answer.strip()) <= 400:
            return f"{label}缺少參考答案"
        if not q.rubric or not 1 <= len([r for r in q.rubric if r.strip()]) <= 5:
            return f"{label}必須有 2 到 4 個評分要點"
    else:
        return f"{label}題型不明"
    return None


# ---- short answer grading ----

class Grade(BaseModel):
    score: float
    matched_points: list[str] = Field(default_factory=list)
    missing_points: list[str] = Field(default_factory=list)
    feedback: str = ""
    confident: bool = True


def check_grade(g: Grade) -> list[str]:
    return [] if g.score in (0, 0.5, 1) else ["score 只能是 0、0.5 或 1"]


# ---- learning advice ----

class AdviceItem(BaseModel):
    kp_id: int
    title: str
    advice: str


class Advice(BaseModel):
    items: list[AdviceItem] = Field(default_factory=list)
    uncertain: str | None = None


# ---- tutor ----

class TutorAnswer(BaseModel):
    answer: str
    cited_chunk_ids: list[int] = Field(default_factory=list)
    uncertain: str | None = None


_CITE = re.compile(r"\[(\d+)\]")


def check_tutor(ans: TutorAnswer, allowed: set[int]) -> list[str]:
    problems = []
    cited = set(ans.cited_chunk_ids) | {int(x) for x in _CITE.findall(ans.answer)}
    if cited - allowed:
        problems.append(f"引用了不存在的段落編號 {sorted(cited - allowed)}，只能引用 {sorted(allowed)}")
    if not ans.answer.strip():
        problems.append("answer 不可為空")
    return problems
