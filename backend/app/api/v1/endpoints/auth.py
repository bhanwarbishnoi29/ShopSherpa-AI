from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response

from app.core import rate_limit
from app.core.config import get_settings
from app.core.permissions import DB, SESSION_COOKIE, CurrentUser, OrgAdmin, client_ip
from app.repositories.identity import users_in_org
from app.schemas.identity import ColleagueCreate, LoginRequest, RegisterRequest, SessionOut, UserOut
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


def set_session_cookie(response: Response, raw: str) -> None:
    """JavaScript cannot read an HttpOnly cookie, so a script injected into the page cannot steal the session."""
    s = get_settings()
    response.set_cookie(SESSION_COOKIE, raw, max_age=s.session_hours * 3600, httponly=True, samesite="lax",
                        secure=s.is_production, path="/")


@router.post("/register", response_model=SessionOut, status_code=201)
def register(data: RegisterRequest, request: Request, response: Response, db: DB):
    rate_limit.check(f"register:{client_ip(request)}", 10)
    session, raw = auth_service.start_session(db, auth_service.register(db, data))
    db.commit()
    set_session_cookie(response, raw)
    return session


@router.post("/login", response_model=SessionOut)
def login(data: LoginRequest, request: Request, response: Response, db: DB):
    """Five wrong passwords for one e-mail lock it for 15 minutes."""
    rate_limit.check(f"login:{client_ip(request)}", 30)
    session, raw = auth_service.start_session(db, auth_service.login(db, data.email, data.password))
    db.commit()
    set_session_cookie(response, raw)
    return session


@router.post("/logout", status_code=204)
def logout(response: Response, db: DB, shopsherpa_session: Annotated[str | None, Cookie()] = None):
    auth_service.end_session(db, shopsherpa_session)
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/colleagues", response_model=list[UserOut])
def colleagues(user: CurrentUser, db: DB):
    return [auth_service.user_out(u) for u in users_in_org(db, user.org_id)]


@router.post("/colleagues", response_model=UserOut, status_code=201)
def add_colleague(data: ColleagueCreate, user: OrgAdmin, db: DB):
    """A requester adds requesters and approvers. A merchant owner adds catalogue managers."""
    colleague = auth_service.add_colleague(db, user, data)
    db.commit()
    return auth_service.user_out(colleague)
