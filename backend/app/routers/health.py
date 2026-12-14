from fastapi import APIRouter

from ..llm import get_llm

router = APIRouter(tags=["system"])


@router.get("/api/health")
def health():
    llm = get_llm()
    return {
        "status": "ok",
        "llm_configured": llm.configured,
        "llm_providers": [{"name": p.name, "model": p.model} for p in llm.providers],
    }
