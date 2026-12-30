import uuid
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.core.logging import request_id_var
from app.core.permissions import Actor
from app.models import AuditEvent


def exported(db: Session, actor: Actor, what: str, entity_id: UUID | None = None) -> None:
    """Private data left the platform as a file: who took what, and when."""
    record(db, actor, f"{what}.exported", what, entity_id)
    db.commit()


def record(db: Session, actor: Actor, action: str, entity_type: str, entity_id: UUID | None,
           details: dict | None = None, org_id: UUID | None = None, before: dict | None = None,
           after: dict | None = None) -> None:
    """Written in the same transaction as the change, so there is never one without the other."""
    db.flush()
    # A plain INSERT without RETURNING: the application may add history for others, but not read it.
    db.execute(insert(AuditEvent).values(
        id=uuid.uuid4(), org_id=org_id or actor.org_id, actor_type=actor.type, actor_id=actor.id, action=action,
        entity_type=entity_type, entity_id=entity_id, details=jsonable_encoder(details or {}),
        before=jsonable_encoder(before), after=jsonable_encoder(after),
        request_id=request_id_var.get()).inline())
