from sqlalchemy.orm import Session

from app.repositories.identity import count
from app.schemas.common import PageParams


def paginate(db: Session, query, params: PageParams) -> tuple[list, int]:
    rows = db.scalars(query.limit(params.page_size).offset((params.page - 1) * params.page_size))
    return list(rows.unique()), count(db, query)
