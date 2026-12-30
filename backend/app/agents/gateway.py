"""The Agent Gateway: every external agent call passes through call_tool(), in this order.

token -> agent app -> profile -> rate limit -> scope -> arguments -> tool (category, limits) -> output filter -> log
"""
import base64
import hashlib
import logging
import time
from datetime import timedelta

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.agents.context import AgentContext, refuse
from app.agents.tools import TOOLS
from app.core.config import get_settings
from app.core.errors import AppError, not_found
from app.core.logging import request_id_var
from app.core.permissions import is_blocked_demo
from app.core.security import hash_token, new_token
from app.db.session import set_scope, system_scope
from app.models import AgentCall, AgentProfile, AgentToken, AppUser
from app.repositories import agents as repo
from app.schemas.agents import TokenRequest, TokenResponse
from app.utils.time import utcnow

log = logging.getLogger("shopsherpa.gateway")


def _check_profile(db: Session, profile: AgentProfile) -> None:
    if profile.app.status != "approved":
        raise refuse("AGENT_STOPPED", f"This agent is {profile.app.status} by ShopSherpa")
    if profile.status != "active" or profile.expires_at <= utcnow():
        why = "stopped this agent" if profile.status != "active" else "gave a permission that has ended"
        raise refuse("PROFILE_INACTIVE", f"The buyer has {why}", 401)
    buyer = db.get(AppUser, profile.user_id)
    if not buyer.is_active or is_blocked_demo(buyer.organization, buyer.email):
        raise refuse("PROFILE_INACTIVE", "The buyer's account is not active", 401)


def issue_token(db: Session, data: TokenRequest) -> TokenResponse:
    """OAuth: swap the one-time code from the consent page, or the refresh token, for a 30-minute token."""
    wrong = AppError(401, "INVALID_AGENT_CREDENTIALS", "The agent credentials or the code are wrong or were already used")
    app = repo.app_by_client_id(db, data.client_id)
    if app is None or app.client_secret_hash != hash_token(data.client_secret):
        raise wrong
    refresh = None
    with system_scope(db):
        if data.grant_type == "authorization_code":
            code = repo.auth_code_by_hash(db, hash_token(data.code or ""))
            if code is None or code.used_at or code.expires_at <= utcnow() or not _verifier_ok(code.code_challenge, data):
                raise wrong
            profile = db.get(AgentProfile, code.profile_id)
            code.used_at, refresh = utcnow(), new_token("agr")
        else:
            profile = repo.profile_by_refresh_hash(db, hash_token(data.refresh_token or ""))
        if profile is None or profile.agent_app_id != app.id:
            raise wrong
        _check_profile(db, profile)
        if refresh:
            profile.refresh_token_hash = hash_token(refresh)
        minutes, raw = get_settings().agent_token_minutes, new_token("agt")
        db.add(AgentToken(profile_id=profile.id, token_hash=hash_token(raw), expires_at=utcnow() + timedelta(minutes=minutes)))
        scopes = repo.current_version(db, profile).scopes
    db.commit()
    return TokenResponse(access_token=raw, expires_in=minutes * 60, refresh_token=refresh, scopes=scopes)


def _verifier_ok(challenge: str | None, data: TokenRequest) -> bool:
    """PKCE: only the program that started the connection knows the verifier."""
    if challenge is None:
        return True
    digest = hashlib.sha256((data.code_verifier or "").encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == challenge


def authenticate(db: Session, raw_token: str | None) -> AgentProfile:
    token = repo.token_by_hash(db, hash_token(raw_token)) if raw_token else None
    if token is None:
        raise AppError(401, "INVALID_AGENT_TOKEN", "Send a valid agent token")
    if token.revoked_at is None and token.expires_at <= utcnow():
        raise AppError(401, "AGENT_TOKEN_EXPIRED", "This token has expired. Get a new one")
    with system_scope(db):
        profile = db.get(AgentProfile, token.profile_id)  # a stopped profile is refused and logged by _check_profile
        buyer = db.get(AppUser, profile.user_id)
        if is_blocked_demo(buyer.organization, buyer.email):
            raise refuse("PROFILE_INACTIVE", "The buyer's account is not active", 401)
    # From here on the agent sees the database only as its buyer.
    set_scope(db, buyer.org_id)
    return profile


def load_context(db: Session, profile: AgentProfile, purpose: str = "") -> AgentContext:
    return AgentContext(profile, repo.current_version(db, profile), db.get(AppUser, profile.user_id), purpose)


def call_tool(db: Session, raw_token: str | None, tool_name: str, arguments: dict, request_id: str | None = None,
              purpose: str = "") -> BaseModel:
    started = time.perf_counter()
    if tool_name not in TOOLS:
        raise not_found("Tool")
    profile = authenticate(db, raw_token)
    entry = dict(profile_id=profile.id, profile_version=profile.current_version, tool=tool_name, purpose=purpose[:200],
                 arguments=_short(tool_name, arguments), request_id=request_id_var.get())
    try:
        result = _run(db, profile.id, tool_name, arguments, request_id, purpose)
        _log_call(db, entry, started, "ok")
        db.commit()
        return result
    except AppError as exc:
        db.rollback()  # undo the tool's work first, then save the refusal
        _log_call(db, entry, started, "refused", exc.code, exc.message)
        db.commit()
        raise
    except Exception:
        db.rollback()
        _log_call(db, entry, started, "error", "INTERNAL_ERROR", "Internal error")
        db.commit()
        raise


def _run(db: Session, profile_id, tool_name: str, arguments: dict, request_id: str | None, purpose: str) -> BaseModel:
    profile = repo.lock_profile(db, profile_id)
    _check_profile(db, profile)
    if repo.calls_since(db, profile_id, 1) >= get_settings().agent_calls_per_minute:
        raise refuse("RATE_LIMITED", "Too many calls. Wait one minute", 429)
    tool, ctx = TOOLS[tool_name], load_context(db, profile, purpose)
    ctx.check_scope(tool.scope)
    try:
        args = tool.args.model_validate(arguments)
    except ValidationError as exc:
        first = exc.errors()[0]
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise refuse("INVALID_ARGUMENTS", problems[:500], 422, ".".join(map(str, first["loc"])), first["msg"]) from exc
    return tool.run(db, ctx, args, request_id)


def _short(tool: str, arguments: dict) -> dict:
    """Only short values of known arguments are kept, so a hostile agent cannot fill the log."""
    known = TOOLS[tool].args.model_fields
    return {k: str(v)[:300] for k, v in arguments.items() if k in known and v is not None}


def _log_call(db: Session, entry: dict, started: float, outcome: str, code: str | None = None,
              reason: str | None = None) -> None:
    db.add(AgentCall(**entry, outcome=outcome, refusal_code=code, refusal_reason=(reason or "")[:500] or None,
                     duration_ms=round((time.perf_counter() - started) * 1000)))
    if outcome != "ok":
        log.info("agent call refused: profile=%s tool=%s code=%s", entry["profile_id"], entry["tool"], code)
