import os

from sqlalchemy import URL, Engine, create_engine, make_url
from sqlalchemy.exc import ArgumentError


def resolve_database_url(database_url: str | URL | None = None) -> URL:
    if database_url is None:
        database_url = os.getenv("WILDBURNY_DATABASE_URL")
    error = "WILDBURNY_DATABASE_URL must specify a postgresql+psycopg database"
    try:
        url = make_url(database_url)
    except (ArgumentError, ValueError):
        raise ValueError(error) from None
    if url.drivername != "postgresql+psycopg" or not url.database:
        raise ValueError(error)
    return url


def create_database_engine(database_url: str | URL | None = None) -> Engine:
    return create_engine(
        resolve_database_url(database_url),
        hide_parameters=True,
        pool_pre_ping=True,
        isolation_level="READ COMMITTED",
    )
