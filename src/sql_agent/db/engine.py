"""SQLAlchemy engine factory."""

from __future__ import annotations

from sqlalchemy import Engine, create_engine


def build_engine(database_url: str) -> Engine:
    if database_url.startswith("sqlite"):
        return create_engine(database_url)
    return create_engine(
        database_url,
        pool_pre_ping=True,  # survive DB restarts / idle connection drops
        pool_size=5,
        max_overflow=5,
        pool_recycle=1800,
    )
