from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from config import settings

engine_options: dict = {"pool_pre_ping": True, "future": True}
connect_args: dict = {}

if settings.database_url.startswith("sqlite"):
    connect_args["check_same_thread"] = False
    if ":memory:" in settings.database_url:
        engine_options["poolclass"] = StaticPool

engine = create_engine(
    settings.database_url, connect_args=connect_args, **engine_options
)

SessionLocal = sessionmaker(
    bind=engine, autoflush=False, autocommit=False, future=True
)
