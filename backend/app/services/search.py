"""Keyword retrieval over chunks with SQLite FTS5 (trigram tokenizer), no vector database."""
import re

from sqlalchemy import text
from sqlalchemy.orm import Session

_CJK = r"㐀-䶿一-鿿豈-﫿"
_TOKEN = re.compile(rf"[{_CJK}]+|[A-Za-z0-9][A-Za-z0-9\-\+\.]*")


def query_terms(query: str, max_terms: int = 40) -> list[str]:
    """CJK runs become overlapping trigrams (FTS5 trigram can only match >= 3 chars);
    2-character runs and words are kept as-is and matched with LIKE."""
    terms: list[str] = []
    for tok in _TOKEN.findall(query):
        if re.match(rf"[{_CJK}]", tok):
            if len(tok) <= 3:
                terms.append(tok)
            else:
                terms.extend(tok[i:i + 3] for i in range(len(tok) - 2))
        elif len(tok) >= 2:
            terms.append(tok.lower())
    seen, out = set(), []
    for t in terms:
        if len(t) >= 2 and t not in seen:
            seen.add(t)
            out.append(t)
    return out[:max_terms]


def search_chunks(db: Session, course_id: int, query: str, k: int = 6,
                  material_id: int | None = None) -> list[dict]:
    terms = query_terms(query)
    if not terms:
        return []
    scope = "m.course_id = :course_id AND m.status != 'deleted'"
    params: dict = {"course_id": course_id}
    if material_id is not None:
        scope += " AND m.id = :material_id"
        params["material_id"] = material_id

    candidates: dict[int, dict] = {}
    long_terms = [t for t in terms if len(t) >= 3]
    if long_terms:
        match = " OR ".join('"' + t.replace('"', '""') + '"' for t in long_terms)
        rows = db.execute(text(
            f"""SELECT c.id, c.text, c.page_start, c.page_end, c.material_id, m.title
                FROM chunks_fts f JOIN chunks c ON c.id = f.rowid JOIN materials m ON m.id = c.material_id
                WHERE chunks_fts MATCH :match AND {scope}
                ORDER BY bm25(chunks_fts) LIMIT 60"""), {**params, "match": match}).mappings()
        for r in rows:
            candidates[r["id"]] = dict(r)
    for i, t in enumerate(t for t in terms if len(t) < 3):
        rows = db.execute(text(
            f"""SELECT c.id, c.text, c.page_start, c.page_end, c.material_id, m.title
                FROM chunks c JOIN materials m ON m.id = c.material_id
                WHERE c.text LIKE :pat AND {scope} LIMIT 60"""), {**params, "pat": f"%{t}%"}).mappings()
        for r in rows:
            candidates.setdefault(r["id"], dict(r))

    def score(c):
        body = c["text"].lower()
        return sum(1 for t in terms if t in body)

    ranked = sorted(candidates.values(), key=lambda c: (-score(c), c["id"]))
    return [{"chunk_id": c["id"], "material_id": c["material_id"], "material_title": c["title"],
             "page_start": c["page_start"], "page_end": c["page_end"], "text": c["text"],
             "score": score(c)} for c in ranked[:k] if score(c) > 0]
