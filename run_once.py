from ytkw.config import Settings
from ytkw.db import init_engine, init_db
from ytkw.ingest import run_pipeline

def main():
    settings = Settings()
    engine, SessionLocal = init_engine(settings.DB_URL)
    init_db(engine)
    run_pipeline(settings, SessionLocal)

if __name__ == "__main__":
    main()
