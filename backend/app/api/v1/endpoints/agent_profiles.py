from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select

from app.core.permissions import DB, Actor, Buyer, CurrentUser
from app.models import AgentApp, AgentCall, AgentProfile
from app.schemas import agents as s
from app.schemas.common import Page, PageParams
from app.services import agent_profile_service as service
from app.services import audit_service, export_service
from app.utils.paging import paginate

router = APIRouter(tags=["Agent profiles"])


@router.post("/agent-apps", response_model=s.AgentAppCredentials, status_code=201)
def apply_for_agent(data: s.AgentAppCreate, user: CurrentUser, db: DB):
    """An agent developer applies. An operator must approve the agent before buyers can connect it."""
    app, secret = service.register_app(db, data)
    db.commit()
    return s.AgentAppCredentials(**s.AgentAppOut.model_validate(app).model_dump(), client_id=app.client_id,
                                 client_secret=secret)


@router.get("/agent-apps", response_model=list[s.ConnectRequestOut])
def approved_agents(user: CurrentUser, db: DB):
    return db.scalars(select(AgentApp).where(AgentApp.status == "approved").order_by(AgentApp.name)).all()


@router.get("/agent-apps/connect/{client_id}", response_model=s.ConnectRequestOut)
def connect_request(client_id: str, user: Buyer, db: DB):
    """What the consent page shows about the agent."""
    return service.app_for_connect(db, client_id)


@router.post("/agent-profiles", response_model=s.ProfileCreated, status_code=201)
def connect(data: s.ProfileCreate, user: Buyer, db: DB):
    """The buyer's consent. The browser then returns to the agent with a one-time authorization code."""
    profile, code = service.connect(db, user, data)
    db.commit()
    return s.ProfileCreated(**service.to_out(db, profile).model_dump(), authorization_code=code,
                            redirect_uri=profile.app.redirect_uri)


@router.get("/agent-profiles", response_model=list[s.ProfileOut])
def profiles(user: Buyer, db: DB):
    rows = db.scalars(select(AgentProfile).where(AgentProfile.user_id == user.id)
                      .order_by(AgentProfile.status, AgentProfile.created_at.desc()))
    return [service.to_out(db, p) for p in rows]


@router.patch("/agent-profiles/{profile_id}", response_model=s.ProfileOut)
def change(profile_id: UUID, data: s.Permissions, user: Buyer, db: DB):
    """Takes effect on the agent's next call. Raising a limit needs a one-time code; lowering it does not."""
    profile = service.get_for_user(db, profile_id, user)
    service.change(db, profile, user, data)
    db.commit()
    return service.to_out(db, profile)


@router.post("/agent-profiles/{profile_id}/revoke", response_model=s.RevokeOut)
def revoke(profile_id: UUID, user: Buyer, db: DB):
    """Stops the agent at once. Repeating it is safe."""
    result = service.revoke(db, service.get_for_user(db, profile_id, user), Actor.user(user))
    db.commit()
    return result


def _calls(profile_id: UUID):
    return select(AgentCall).where(AgentCall.profile_id == profile_id).order_by(AgentCall.created_at.desc())


@router.get("/agent-profiles/{profile_id}/calls", response_model=Page[s.AgentCallOut])
def calls(profile_id: UUID, user: Buyer, db: DB, paging: Annotated[PageParams, Depends()]):
    profile = service.get_for_user(db, profile_id, user)
    rows, total = paginate(db, _calls(profile.id), paging)
    return Page(items=rows, total=total, page=paging.page, page_size=paging.page_size)


@router.get("/agent-profiles/{profile_id}/calls.csv")
def calls_csv(profile_id: UUID, user: Buyer, db: DB):
    profile = service.get_for_user(db, profile_id, user)
    audit_service.exported(db, Actor.user(user), "agent_activity", profile_id)
    return Response(export_service.activity_csv(list(db.scalars(_calls(profile.id).limit(10_000)))), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="agent-activity.csv"'})
