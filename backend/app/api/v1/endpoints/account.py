"""The signed-in person: profile, addresses, notifications, one-time codes and files."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, Response, UploadFile
from sqlalchemy import select

from app.core.config import get_settings
from app.core.crypto import decrypt, encrypt
from app.core.errors import conflict, not_found
from app.core.permissions import DB, SESSION_COOKIE, CurrentUser
from app.models import Address, Approval, Product, StoredFile
from app.schemas import identity as s
from app.services import auth_service, code_service, file_service, notification_service

router = APIRouter(tags=["My account"])


@router.get("/me", response_model=s.UserOut)
def me(user: CurrentUser):
    return auth_service.user_out(user)


@router.delete("/me")
def delete_me(user: CurrentUser, response: Response, db: DB) -> dict[str, list[str]]:
    """Deletes personal data and signs out. The answer lists what the law asks us to keep."""
    kept = auth_service.delete_account(db, user)
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"kept": kept}


# ---- Addresses (encrypted in the database) ----
def _address_out(a: Address) -> s.AddressOut:
    return s.AddressOut(id=a.id, label=a.label, text=decrypt(a.text_encrypted), pincode=a.pincode)


@router.get("/me/addresses", response_model=list[s.AddressOut])
def addresses(user: CurrentUser, db: DB):
    return [_address_out(a) for a in db.scalars(select(Address).where(Address.user_id == user.id).order_by(Address.created_at))]


@router.post("/me/addresses", response_model=s.AddressOut, status_code=201)
def add_address(data: s.AddressIn, user: CurrentUser, db: DB):
    row = Address(org_id=user.org_id, user_id=user.id, label=data.label, pincode=data.pincode,
                  text_encrypted=encrypt(data.text))
    db.add(row)
    db.commit()
    return _address_out(row)


@router.delete("/me/addresses/{address_id}", status_code=204)
def delete_address(address_id: UUID, user: CurrentUser, db: DB):
    row = db.scalar(select(Address).where(Address.id == address_id, Address.user_id == user.id))
    if row is None:
        raise not_found("Address")
    if db.scalar(select(Approval.id).where(Approval.address_id == row.id).limit(1)):
        raise conflict("ADDRESS_IN_USE", "This address belongs to an order and cannot be deleted")
    db.delete(row)
    db.commit()


# ---- Notifications ----
@router.get("/notifications", response_model=s.NotificationList)
def notifications(user: CurrentUser, db: DB):
    rows, unread = notification_service.latest(db, user.org_id)
    return s.NotificationList(items=[s.NotificationOut.model_validate(n) for n in rows], unread=unread)


@router.post("/notifications/read", status_code=204)
def read_notifications(user: CurrentUser, db: DB):
    notification_service.mark_read(db, user.org_id)
    db.commit()


@router.post("/codes", response_model=s.CodeSent)
def send_code(data: s.CodeRequest, user: CurrentUser, db: DB):
    """A one-time code for risky steps. SIMULATED: there is no SMS partner, so the answer contains the message."""
    code = code_service.send_code(db, user, data.purpose)
    db.commit()
    return s.CodeSent(simulated_sms=f"{code} is your ShopSherpa code. Do not share it.", minutes=code_service.MINUTES)


# ---- Files ----
@router.post("/files", status_code=201)
def upload_file(user: CurrentUser, db: DB, file: Annotated[UploadFile, File()],
                kind: Annotated[str, Form(pattern="^(product_image|return_photo|merchant_document)$")]) -> dict[str, UUID]:
    """Only JPG, PNG and (for merchant documents) PDF. The content is checked, not the name."""
    content = file.file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    row = file_service.save(db, user.org_id, kind, file.filename or "file", content)
    db.commit()
    return {"id": row.id}


@router.get("/files/{file_id}")
def get_file(file_id: UUID, db: DB, user: CurrentUser):
    """Row-level security decides: only the owner, the other party of a return, and the operator see a file."""
    row = db.scalar(select(StoredFile).where(StoredFile.id == file_id))
    if row is None:
        raise not_found("File")
    return _send(row)


@router.get("/product-images/{file_id}")
def product_image(file_id: UUID, db: DB):
    """Public, but only for a file that a product really shows."""
    from app.db.session import system_scope
    with system_scope(db):
        row = db.scalar(select(StoredFile).join(Product, Product.image_file_id == StoredFile.id)
                        .where(StoredFile.id == file_id, StoredFile.kind == "product_image", Product.image_reported.is_(False)).limit(1))
    if row is None:
        raise not_found("Image")
    return _send(row)


def _send(row: StoredFile) -> Response:
    return Response(file_service.read(row), media_type=row.content_type, headers={
        "Content-Disposition": "inline", "X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"})
