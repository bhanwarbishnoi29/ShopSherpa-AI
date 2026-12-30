"""The AI gateway: the only way the application calls a language model.

Every call has a versioned prompt, a schema for the answer, a short timeout, one repair attempt, a daily
cost limit per organization, and a row in ai_call. On any problem it returns None and the caller continues
without AI.
"""
import json
import logging
import time
from datetime import timedelta
from pathlib import Path
from typing import TypeVar
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.llm import LLMError, LLMProvider, get_llm_provider
from app.models import AiCall
from app.services.notification_service import notify
from app.utils.time import utcnow

log = logging.getLogger("shopsherpa.ai")
PROMPTS = Path(__file__).parent / "prompts"
MAX_TEXT = 4000
Answer = TypeVar("Answer", bound=BaseModel)


def load_prompt(name: str, values: dict[str, object]) -> str:
    text = (PROMPTS / f"{name}.txt").read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
    return text


def spent_today(db: Session, org_id: UUID | None) -> float:
    return float(db.scalar(select(func.coalesce(func.sum(AiCall.cost_paise), 0)).where(
        AiCall.org_id == org_id if org_id else AiCall.org_id.is_(None), AiCall.created_at > utcnow() - timedelta(days=1))))


def ask(db: Session, prompt_name: str, values: dict[str, object], text: str, schema: type[Answer],
        org_id: UUID | None = None, provider: LLMProvider | None = None) -> Answer | None:
    provider = provider or get_llm_provider()
    if provider is None:
        return None
    limit, spent = get_settings().ai_daily_limit_paise, spent_today(db, org_id)
    if spent >= limit:
        log.warning("AI paused: daily limit reached")
        return None
    if org_id and spent >= 0.8 * limit:
        notify(db, org_id, "ai_budget", "80% of today's AI budget is used", dedupe_key=f"ai:{org_id}:{utcnow():%Y%m%d}")

    system, started, result, answer, sizes = load_prompt(prompt_name, values), time.perf_counter(), "error", None, 0
    message = text[:MAX_TEXT]
    try:
        for attempt in ("valid", "repaired"):
            raw = provider.complete_json(system, message)
            sizes += len(raw)
            try:
                answer, result = schema.model_validate_json(raw), attempt
                break
            except ValidationError as exc:
                result = "invalid"
                problems = "; ".join(f"{e['loc']}: {e['msg']}" for e in exc.errors()[:5])
                message = f"{text[:MAX_TEXT]}\n\nYour last answer was not valid ({problems}). Return only correct JSON."
    except LLMError:
        result = "error"
    tokens_in, tokens_out = (len(system) + len(message)) // 4, sizes // 4  # an estimate is enough for a limit
    db.add(AiCall(org_id=org_id, task=prompt_name.rsplit("_v", 1)[0], model=get_settings().llm_model or "test",
                  prompt_version=prompt_name, input_tokens=tokens_in, output_tokens=tokens_out,
                  cost_paise=(tokens_in + tokens_out) / 1000 * get_settings().llm_paise_per_1k_tokens,
                  latency_ms=round((time.perf_counter() - started) * 1000), result=result))
    db.flush()
    return answer
