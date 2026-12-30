from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.schemas.common import In, Out, Pincode


class RegisterRequest(In):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    account_type: Literal["consumer", "merchant", "business"] = "consumer"
    organization_name: str | None = Field(None, min_length=2, max_length=160)
    pincode: Pincode | None = None
    supplies_b2b: bool = Field(False, description="Merchants only: also receive business RFQs")

    @model_validator(mode="after")
    def company_needs_a_name(self):
        if self.account_type != "consumer" and not self.organization_name:
            raise ValueError("organization_name is required for merchant and business accounts")
        return self


class LoginRequest(In):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(Out):
    id: UUID
    email: str
    full_name: str
    role: str
    org_id: UUID
    organization_name: str
    pincode: str | None
    spending_limit_paise: int


class SessionOut(BaseModel):
    """The session itself travels in an HttpOnly cookie, so page scripts cannot read it."""
    user: UserOut
    expires_at: datetime


class AddressIn(In):
    label: str = Field(min_length=1, max_length=40, examples=["Home"])
    text: str = Field(min_length=5, max_length=500, examples=["12 Kothrud Road, Pune"])
    pincode: Pincode


class AddressOut(AddressIn):
    id: UUID


class NotificationOut(Out):
    id: UUID
    kind: str
    title: str
    body: str
    link: str | None
    read_at: datetime | None
    created_at: datetime


class NotificationList(BaseModel):
    items: list[NotificationOut]
    unread: int


class CodeRequest(In):
    purpose: Literal["agent", "bank"] = "agent"


class CodeSent(BaseModel):
    simulated_sms: str = Field(description="No SMS partner is connected, so the message is shown on the screen")
    minutes: int


class ColleagueCreate(In):
    """A requester adds company colleagues; a merchant owner adds catalogue managers."""
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    role: Literal["requester", "approver", "catalogue_manager"]
    spending_limit_paise: int = Field(0, ge=0, le=10**12)
