from fastapi import APIRouter
from sqlalchemy import text

from app.core.permissions import DB
from app.integrations.llm import get_llm_provider

router = APIRouter(tags=["Health"])


@router.get("/health")
def health(db: DB) -> dict[str, str]:
    db.execute(text("select 1"))
    return {"status": "ok", "database": "ok", "assistant": "llm" if get_llm_provider() else "rules",
            "payments": "simulated", "delivery": "simulated"}
