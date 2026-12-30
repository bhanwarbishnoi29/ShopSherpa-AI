from typing import Annotated, Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

Pincode = Annotated[str, Field(pattern=r"^[1-9]\d{5}$", description="6-digit Indian PIN code", examples=["411038"])]
Paise = Annotated[int, Field(ge=0, le=10**13)]
Quantity = Annotated[int, Field(ge=1, le=1_000_000)]


class Out(BaseModel):
    """Response model that can be filled straight from a database object."""
    model_config = ConfigDict(from_attributes=True)


class In(BaseModel):
    """Request model. Unknown fields are refused so that typing mistakes are not ignored."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class PageParams(BaseModel):
    page: int = Query(1, ge=1, le=10_000)
    page_size: int = Query(20, ge=1, le=100)
