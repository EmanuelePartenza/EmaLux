import json
import os
import traceback
from datetime import timedelta
from pathlib import Path

from flask import Flask

from . import models  # noqa
from .auth import bp as auth_bp
from .auth import init_auth
from .db import db
from .projects import bp as projects_bp


def create_app():
    # cartelle
    pkg_dir = Path(__file__).parent           # .../EmaLux/emalux
    project_root = pkg_dir.parent             # .../EmaLux
    instance_dir = project_root / "instance"  # .../EmaLux/instance
    templates_dir = pkg_dir / "templates"
    static_dir = pkg_dir / "static"

    app = Flask(
        __name__,
        instance_path=str(instance_dir),            # <-- forziamo instance in root progetto
        template_folder=str(templates_dir),
        static_folder=str(static_dir),
    )

    # Config base
    app.secret_key = os.environ.get("SECRET_KEY", "chiave-provvisoria")
    app.permanent_session_lifetime = timedelta(days=7)
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() in ("1","true","yes")
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=SESSION_COOKIE_SECURE,
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
    )

    # Assicura la cartella instance
    os.makedirs(app.instance_path, exist_ok=True)

    # DB: default locale = instance/data.db ; in prod usa DATABASE_URL
    default_sqlite = "sqlite:///" + os.path.join(app.instance_path, "data.db")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", default_sqlite)
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)
    with app.app_context():
        db.create_all()

    # ... (resto: load USERS, blueprint, ecc.)
    init_auth(app)
    app.register_blueprint(auth_bp)
    app.register_blueprint(projects_bp)

    return app
