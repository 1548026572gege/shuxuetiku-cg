from app.db.base import Base, SessionLocal, engine
from app.db.seed import seed


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed(db)
