from flask import Flask
from ytkw.config import Settings
from ytkw.web.routes import bp

def create_app(settings: Settings, SessionLocal) -> Flask:
    app = Flask(__name__, template_folder="templates")
    app.config["SECRET_KEY"] = settings.SECRET_KEY

    app.extensions["ytkw_settings"] = settings
    app.extensions["ytkw_sessionmaker"] = SessionLocal

    app.register_blueprint(bp)
    return app
