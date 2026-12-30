import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Fixed constraint names keep Alembic migrations predictable.
NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)
    # BIGINT because amounts in paise pass the 32-bit limit at about ₹2.1 crore.
    type_annotation_map = {datetime: DateTime(timezone=True), int: BigInteger}


class IdMixin:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)


class CreatedMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp(), index=True)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp(), onupdate=func.clock_timestamp())


def fk(target: str, **kwargs):
    """A foreign-key column that is indexed by default."""
    ondelete = kwargs.pop("ondelete", None)
    kwargs.setdefault("index", True)
    return mapped_column(ForeignKey(target, ondelete=ondelete), **kwargs)
