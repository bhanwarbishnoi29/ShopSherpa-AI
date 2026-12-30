"""The door for external agents. One address per tool; all checks are in app/agents/gateway.py."""
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.agents import gateway
from app.agents.tools import TOOLS
from app.core import rate_limit
from app.core.permissions import DB, client_ip
from app.schemas import agents as s

router = APIRouter(tags=["Agent gateway"])
_bearer = HTTPBearer(auto_error=False, description="Token from POST /agent/v1/token. A person's login does not work here")


def _token(bearer: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> str | None:
    return bearer.credentials if bearer else None


AgentToken = Annotated[str | None, Depends(_token)]


@router.post("/agent/v1/token", response_model=s.TokenResponse)
def token(data: s.TokenRequest, request: Request, db: DB):
    """OAuth 2: swap the code from the consent page (or the refresh token) for a 30 minute token."""
    rate_limit.check(f"agent-token:{client_ip(request)}", 30)
    return gateway.issue_token(db, data)


@router.get("/agent/v1/tools", response_model=list[s.ToolInfo])
def tools(db: DB, token: AgentToken):
    ctx = gateway.load_context(db, gateway.authenticate(db, token))
    return [s.ToolInfo(name=t.name, description=t.description, required_scope=t.scope, input_schema=t.args.model_json_schema(),
                       changes_something=t.changes_something, allowed=ctx.profile.status == "active"
                       and t.scope in ctx.rules.scopes) for t in TOOLS.values()]


@router.post("/agent/v1/tools/{tool_name}")
def call_tool(tool_name: str, body: s.ToolCall, db: DB, token: AgentToken):
    """The body has a request_id, a purpose and the tool's arguments. Answers use rupees with a currency."""
    return gateway.call_tool(db, token, tool_name, body.arguments, body.request_id, body.purpose)
