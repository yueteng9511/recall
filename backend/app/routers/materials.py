from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..errors import AppError, NotFound
from ..models import Chunk, KnowledgePoint, Material
from ..agent.orchestrator import analyze_material
from ..llm import get_llm
from ..schemas import ChunkOut, KnowledgePointOut, MaterialOut
from ..services.mastery import knowledge_points_out
from ..services import ingest
from .courses import get_course_or_404

router = APIRouter(tags=["materials"])


def material_out(db: Session, m: Material) -> MaterialOut:
    out = MaterialOut.model_validate(m)
    out.chunk_count = db.scalar(select(func.count()).where(Chunk.material_id == m.id)) or 0
    out.knowledge_point_count = db.scalar(
        select(func.count()).where(KnowledgePoint.material_id == m.id)) or 0
    return out


def get_material_or_404(db: Session, material_id: int) -> Material:
    m = db.get(Material, material_id)
    if not m:
        raise NotFound("教材")
    return m


@router.get("/api/courses/{course_id}/materials", response_model=list[MaterialOut])
def list_materials(course_id: int, db: Session = Depends(get_db)):
    get_course_or_404(db, course_id)
    ms = db.scalars(select(Material).where(Material.course_id == course_id)
                    .order_by(Material.created_at.desc(), Material.id.desc())).all()
    return [material_out(db, m) for m in ms]


@router.post("/api/courses/{course_id}/materials", response_model=MaterialOut, status_code=201)
async def upload_material(course_id: int, file: UploadFile = File(...),
                          title: str | None = Form(default=None), db: Session = Depends(get_db)):
    get_course_or_404(db, course_id)
    raw = await file.read()
    file_type, path = ingest.save_upload(file.filename or "", raw)
    try:
        pages, drafts = ingest.parse_file(file_type, path)
    except AppError:
        path.unlink(missing_ok=True)
        raise
    if not drafts:
        path.unlink(missing_ok=True)
        raise AppError("EMPTY_FILE", "沒有從檔案中讀到可用的文字")
    m = Material(course_id=course_id,
                 title=(title or Path(file.filename or "教材").stem).strip()[:200] or "未命名教材",
                 file_type=file_type, file_path=str(path),
                 page_count=len(pages) if file_type == "pdf" else 0,
                 char_count=sum(len(p.text) for p in pages), status="pending")
    db.add(m)
    db.flush()
    db.add_all(Chunk(material_id=m.id, seq=d.seq, page_start=d.page_start, page_end=d.page_end,
                     text=d.text) for d in drafts)
    db.commit()
    return material_out(db, m)


@router.get("/api/materials/{material_id}", response_model=MaterialOut)
def get_material(material_id: int, db: Session = Depends(get_db)):
    return material_out(db, get_material_or_404(db, material_id))


@router.get("/api/materials/{material_id}/chunks", response_model=list[ChunkOut])
def list_chunks(material_id: int, db: Session = Depends(get_db)):
    get_material_or_404(db, material_id)
    return db.scalars(select(Chunk).where(Chunk.material_id == material_id).order_by(Chunk.seq)).all()


@router.get("/api/chunks/{chunk_id}", response_model=ChunkOut)
def get_chunk(chunk_id: int, db: Session = Depends(get_db)):
    c = db.get(Chunk, chunk_id)
    if not c:
        raise NotFound("段落")
    return c


@router.delete("/api/materials/{material_id}", status_code=204)
def delete_material(material_id: int, db: Session = Depends(get_db)):
    m = get_material_or_404(db, material_id)
    if m.status == "processing":
        raise AppError("BUSY", "教材正在分析中，請等分析結束後再刪除", 409)
    path = Path(m.file_path)
    db.delete(m)
    db.commit()
    path.unlink(missing_ok=True)


@router.post("/api/materials/{material_id}/analyze", response_model=MaterialOut, status_code=202)
def analyze(material_id: int, background: BackgroundTasks, db: Session = Depends(get_db)):
    m = get_material_or_404(db, material_id)
    if m.status == "processing":
        raise AppError("BUSY", "這份教材正在分析中", 409)
    if m.status == "ready":
        raise AppError("ALREADY_ANALYZED", "這份教材已分析完成", 409)
    if not get_llm().configured:
        raise AppError("LLM_NOT_CONFIGURED", "尚未設定 LLM API Key，請在 backend/.env 設定 GEMINI_API_KEY 或 GROQ_API_KEY")
    m.status, m.error_message = "processing", None
    db.commit()
    background.add_task(analyze_material, m.id)
    return material_out(db, m)


@router.get("/api/materials/{material_id}/knowledge-points", response_model=list[KnowledgePointOut])
def material_knowledge_points(material_id: int, db: Session = Depends(get_db)):
    get_material_or_404(db, material_id)
    return knowledge_points_out(db, material_id=material_id)


@router.get("/api/courses/{course_id}/knowledge-points", response_model=list[KnowledgePointOut])
def course_knowledge_points(course_id: int, db: Session = Depends(get_db)):
    get_course_or_404(db, course_id)
    return knowledge_points_out(db, course_id=course_id)
