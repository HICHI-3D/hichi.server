"""SQLAlchemy 선언적 베이스."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """모든 ORM 모델의 부모. 모델은 여기를 상속한다."""

    pass
