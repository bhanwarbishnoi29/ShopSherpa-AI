from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

import app.models  # noqa: F401  registers all tables
from app.core.config import get_settings
from app.db.base import Base

if context.config.config_file_name:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

url = get_settings().database_url


def include_object(obj, name, type_, reflected, compare_to) -> bool:
    return name not in ("ix_product_words", "ix_variant_words")  # created by hand in migration 0003


if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with create_engine(url).connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True, include_object=include_object)
        with context.begin_transaction():
            context.run_migrations()
