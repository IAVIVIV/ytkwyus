from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.engine import Engine

def init_engine(db_url: str) -> tuple[Engine, sessionmaker]:
    engine = create_engine(
        db_url,
        pool_pre_ping=True,
        pool_recycle=3600,
        future=True,
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False, future=True)
    return engine, SessionLocal

def init_db(engine: Engine) -> None:
    from ytkw.models import Base  # noqa
    Base.metadata.create_all(bind=engine)
