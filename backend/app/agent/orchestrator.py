"""The coordinating agent: fixed workflows that fetch data with tools, call the LLM for language
work only, validate every output, and store results. Scores and schedules are never decided here."""
import logging
import re
from datetime import datetime

from sqlalchemy import delete, select

from ..db import SessionLocal
from ..llm import LLMError, get_llm
from ..models import Chunk, KnowledgePoint, Material, Question
from . import prompt
from .validators import Advice, Grade, TutorAnswer, check_tutor, KPExtraction, QBatch, check_grade, check_kp, check_question, norm

log = logging.getLogger("recall.agent")
MIN_CHUNK_CHARS = 80
MAX_KP_PER_CHUNK = 8


ANALYSIS_MAX_WAIT = 240.0  # a background job may wait out rate limits instead of stopping


def _set_note(material_id: int, note: str | None) -> None:
    """Show a short status line (e.g. waiting for the AI service) while a material is processing."""
    with SessionLocal() as db:
        m = db.get(Material, material_id)
        if m is not None and m.status == "processing":
            m.error_message = note
            db.commit()


def _extract_chunk(material: Material, chunk: Chunk, on_wait=None) -> list[KnowledgePoint]:
    llm = get_llm()
    msgs = prompt.messages("extract", title=material.title, page_start=chunk.page_start,
                           page_end=chunk.page_end, text=chunk.text)

    def structural(out: KPExtraction):
        items = out.knowledge_points
        if items and all(check_kp(kp, chunk.text) for kp in items):
            return [p for p in (check_kp(kp, chunk.text) for kp in items) if p][:5]
        return []

    out = llm.json("extract_knowledge", msgs, KPExtraction, check=structural,
                   max_wait=ANALYSIS_MAX_WAIT, on_wait=on_wait)
    kept = []
    for kp in out.knowledge_points[:MAX_KP_PER_CHUNK]:
        problem = check_kp(kp, chunk.text)
        if problem:
            log.info("dropped knowledge point: %s", problem)
            continue
        kept.append(KnowledgePoint(course_id=material.course_id, material_id=material.id,
                                   name=kp.name.strip(), summary=kp.summary.strip(),
                                   importance=kp.importance, source_chunk_id=chunk.id,
                                   source_quote=kp.source_quote.strip()))
    return kept


def analyze_material(material_id: int) -> None:
    """Background job. Resumable: chunks before `progress` were already analysed."""
    with SessionLocal() as db:
        m = db.get(Material, material_id)
        if m is None:
            return
        chunks = db.scalars(select(Chunk).where(Chunk.material_id == m.id).order_by(Chunk.seq)).all()
        if m.progress == 0:  # fresh run: clear leftovers
            db.execute(delete(KnowledgePoint).where(KnowledgePoint.material_id == m.id))
        m.status, m.error_message = "processing", None
        db.commit()
        seen = {norm(n) for n in db.scalars(
            select(KnowledgePoint.name).where(KnowledgePoint.material_id == m.id))}
        try:
            for chunk in chunks[m.progress:]:
                if len(chunk.text) >= MIN_CHUNK_CHARS:
                    def on_wait(seconds, _id=m.id):
                        _set_note(_id, f"AI 服務忙碌或達到每分鐘上限，{round(seconds)} 秒後自動重試…")
                    drafts = _extract_chunk(m, chunk, on_wait)
                    db.refresh(m)
                    m.error_message = None
                    for kp in drafts:
                        key = norm(kp.name)
                        if key not in seen:
                            seen.add(key)
                            db.add(kp)
                m.progress += 1
                db.commit()
            count = db.scalar(select(KnowledgePoint.id).where(KnowledgePoint.material_id == m.id).limit(1))
            if count is None:
                m.status = "failed"
                m.error_message = "AI 沒有從這份教材整理出任何知識點，請確認教材內容是否為可學習的文字"
                m.progress = 0
            else:
                m.status, m.analyzed_at = "ready", datetime.now()
            db.commit()
        except LLMError as e:
            db.rollback()
            m = db.get(Material, material_id)
            m.status = "failed"
            m.error_message = f"分析在第 {m.progress + 1}/{len(chunks)} 段中斷：{e}。可按「繼續分析」從中斷處接續。"
            db.commit()
        except Exception as e:  # unexpected bug: record it instead of leaving 'processing' forever
            log.exception("analyze_material failed")
            db.rollback()
            m = db.get(Material, material_id)
            m.status, m.error_message = "failed", f"分析時發生系統錯誤：{type(e).__name__}"
            db.commit()


# ---------------------------------------------------------------- question generation

GEN_BATCH = 3  # knowledge points per LLM call (keeps prompts small enough for free-tier TPM limits)


def _shuffle_options(q: Question, rng) -> None:
    order = list(range(4))
    rng.shuffle(order)
    q.options = [q.options[i] for i in order]
    q.correct_option = order.index(q.correct_option)


def generate_questions(db, plan: list[tuple[KnowledgePoint, str, int]], rng=None) -> list[Question]:
    """plan: (knowledge point, question type, difficulty). Returns validated questions, added to the
    session only after every LLM call is done: holding a SQLite write lock during slow LLM calls
    would block every other writer (including llm_calls logging). Invalid items are dropped."""
    import random

    rng = rng or random.Random()
    llm = get_llm()
    saved: list[Question] = []
    for start in range(0, len(plan), GEN_BATCH):
        batch = plan[start:start + GEN_BATCH]
        by_id = {kp.id: (kp, qtype, diff) for kp, qtype, diff in batch}
        existing = {kp.id: {norm(s) for s in db.scalars(
            select(Question.stem).where(Question.knowledge_point_id == kp.id))} for kp, _, _ in batch}
        blocks = []
        for kp, qtype, diff in batch:
            stems = "；".join(db.scalars(select(Question.stem).where(
                Question.knowledge_point_id == kp.id).limit(5))) or "無"
            blocks.append(
                f"### 知識點 kp_id={kp.id}：{kp.name}\n指定題型：{qtype}　指定難度：{diff}\n"
                f"知識點說明：{kp.summary}\n已有題目：{stems}\n教材原文：\n\"\"\"\n{kp.source_chunk.text}\n\"\"\"")
        msgs = prompt.messages("generate", items="\n\n".join(blocks))

        def problems(out: QBatch):
            issues = []
            got = {q.kp_id for q in out.questions}
            for kp_id in by_id:
                if kp_id not in got:
                    issues.append(f"缺少 kp_id={kp_id} 的題目")
            for q in out.questions:
                if q.kp_id not in by_id:
                    issues.append(f"kp_id={q.kp_id} 不在指定清單中")
                    continue
                kp, qtype, _ = by_id[q.kp_id]
                p = check_question(q, qtype, kp.source_chunk.text, existing[q.kp_id])
                if p:
                    issues.append(p)
            return issues

        out = llm.json("generate_questions", msgs, QBatch, check=problems, partial_ok=True)
        done: set[int] = set()
        for q in out.questions:
            if q.kp_id not in by_id or q.kp_id in done:
                continue
            kp, qtype, diff = by_id[q.kp_id]
            if check_question(q, qtype, kp.source_chunk.text, existing[q.kp_id]):
                continue
            row = Question(knowledge_point_id=kp.id, type=qtype, stem=q.stem.strip(),
                           options=[o.strip() for o in q.options] if qtype == "mcq" else None,
                           correct_option=q.correct_option if qtype == "mcq" else None,
                           reference_answer=q.reference_answer.strip() if qtype == "short" else None,
                           rubric=[r.strip() for r in q.rubric if r.strip()] if qtype == "short" else None,
                           explanation=q.explanation.strip(), difficulty=q.difficulty,
                           source_chunk_id=kp.source_chunk_id, source_quote=q.source_quote.strip())
            if qtype == "mcq":
                _shuffle_options(row, rng)  # models tend to put the answer in the same slot
            saved.append(row)
            done.add(kp.id)
            existing[kp.id].add(norm(row.stem))
    db.add_all(saved)
    db.flush()
    return saved


# ---------------------------------------------------------------- short answer grading

def grade_short_answer(question: Question, answer: str) -> Grade:
    rubric = "\n".join(f"- {r}" for r in (question.rubric or []))
    msgs = prompt.messages("grade", stem=question.stem, reference_answer=question.reference_answer,
                           rubric=rubric, answer=answer)
    return get_llm().json("grade_short_answer", msgs, Grade, check=check_grade)


# ---------------------------------------------------------------- advice & tutor

def learning_advice(kps: list, wrong: list) -> Advice:
    """kps: KnowledgePointOut with computed mastery; the model only writes text around them."""
    allowed = {k.id for k in kps}
    kp_lines = "\n".join(
        f"- kp_id={k.id}「{k.name}」掌握度 {round(k.mastery * 100)}%，作答 {k.attempts} 次：{k.summary}"
        for k in kps)
    wrong_lines = "\n".join(
        f"- [{w.knowledge_point_name}] 題目：{w.stem}｜學生答：{w.user_answer}｜正解：{w.correct_answer}"
        for w in wrong) or "無"
    msgs = prompt.messages("advice", kps=kp_lines, wrong=wrong_lines)

    def check(out: Advice):
        bad = [i.kp_id for i in out.items if i.kp_id not in allowed]
        issues = [f"kp_id {bad} 不在清單中"] if bad else []
        if not 1 <= len(out.items) <= 3:
            issues.append("建議必須是 1 到 3 條")
        return issues

    out = get_llm().json("learning_advice", msgs, Advice, check=check, partial_ok=True)
    out.items = [i for i in out.items if i.kp_id in allowed][:3]
    if not out.items:
        raise LLMError("BAD_OUTPUT", "AI 產生的建議未通過檢查")
    return out


def tutor_answer(question: str, chunks: list[dict], weak: list[str], history: list[tuple[str, str]],
                 kp_lines: list[str] | None = None, mode: str = "matched") -> TutorAnswer:
    allowed = {c["chunk_id"] for c in chunks}
    chunk_text = "\n\n".join(
        f"[{c['chunk_id']}]（{c['material_title']} 第 {c['page_start']}–{c['page_end']} 頁）\n{c['text']}"
        for c in chunks)
    hist = "\n".join(f"{'學生' if r == 'user' else '家教'}：{t[:300]}" for r, t in history) or "無"
    note = ("沒有段落直接對應學生的用詞（可能是中英文不同或問題較廣），以下是課程的概覽段落，"
            "請判斷其中是否有相關內容。" if mode == "overview"
            else "這些段落是依先前對話選出的，問題本身沒有直接對應的段落；若問題與先前對話無關，請據實說明。"
            if mode == "followup" else "以下段落與問題相關。")
    msgs = prompt.messages("tutor", weak="、".join(weak) or "目前沒有", chunks=chunk_text,
                           history=hist, question=question, note=note,
                           kps="\n".join(kp_lines or []) or "尚無")
    out = get_llm().json("tutor", msgs, TutorAnswer, check=lambda a: check_tutor(a, allowed))
    cited = set(out.cited_chunk_ids) | {int(x) for x in re.findall(r"\[(\d+)\]", out.answer)}
    out.cited_chunk_ids = [c["chunk_id"] for c in chunks if c["chunk_id"] in cited]
    return out
