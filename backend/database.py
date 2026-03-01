from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from config import settings
import os

# In Vercel serverless, the filesystem is read-only except /tmp
_db_url = settings.DATABASE_URL
if os.environ.get("VERCEL") and "sqlite" in _db_url:
    _db_url = "sqlite:////tmp/command_center.db"

engine = create_engine(
    _db_url,
    connect_args={"check_same_thread": False} if "sqlite" in _db_url else {},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    Base.metadata.create_all(bind=engine)
