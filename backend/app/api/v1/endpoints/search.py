from fastapi import APIRouter, Request

from app.ai.assistant import parse_request
from app.core import rate_limit
from app.core.config import get_settings
from app.core.permissions import DB, OptionalUser, client_ip
from app.schemas.search import ParseRequest, ParseResponse, SearchRequest, SearchResponse
from app.services import search_service
from app.services.catalogue_service import is_business

router = APIRouter(tags=["Buyer assistant and search"])


def _parse(db, text: str, user, request: Request) -> ParseResponse:
    who = f"user:{user.id}" if user else f"visitor:{client_ip(request)}"
    rate_limit.check(f"ai:{who}", get_settings().ai_requests_per_minute)
    return parse_request(db, text, user.org_id if user else None)


@router.post("/assistant/parse", response_model=ParseResponse)
def parse(data: ParseRequest, request: Request, db: DB, user: OptionalUser):
    """Plain text in, filters out. The buyer can edit the filters before searching."""
    result = _parse(db, data.text, user, request)
    db.commit()  # the AI call log
    return result


@router.post("/search", response_model=SearchResponse)
def search(data: SearchRequest, request: Request, db: DB, user: OptionalUser):
    parsed = ParseResponse(filters=data.filters, mode="patterns") if data.filters else _parse(db, data.query, user, request)
    if data.deliver_to and not parsed.filters.deliver_to:
        parsed.filters.deliver_to, parsed.question = data.deliver_to, None
    result = search_service.search(db, parsed, query_text=data.query, business=is_business(user))
    db.commit()
    return result
