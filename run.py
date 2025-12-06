from ytkw.config import Settings
from ytkw.db import init_engine, init_db
from ytkw.web.app import create_app
from ytkw.ingest import run_pipeline
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
import atexit
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

def main():
    settings = Settings()
    engine, SessionLocal = init_engine(settings.DB_URL)
    init_db(engine)

    app = create_app(settings, SessionLocal)

    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(
        func=lambda: run_pipeline(settings, SessionLocal),
        trigger=IntervalTrigger(minutes=settings.FETCH_INTERVAL_MINUTES),
        id="ytkw_pipeline",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=60
    )
    scheduler.start()
    atexit.register(lambda: scheduler.shutdown(wait=False))

    app.run(host=settings.FLASK_HOST, port=settings.FLASK_PORT, debug=settings.DEBUG)

if __name__ == "__main__":
    main()
