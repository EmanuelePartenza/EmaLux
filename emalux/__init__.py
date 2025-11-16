# emalux/__init__.py
import os
import traceback
from datetime import timedelta
from pathlib import Path

from flask import Flask, session
from sqlalchemy import inspect, text
from werkzeug.security import generate_password_hash

from . import models  # noqa: F401
from .auth import bp as auth_bp
from .auth import init_auth
from .db import db
from .models import User  # per bootstrap e context_processor
from .projects import bp as projects_bp


def create_app():
    pkg_dir       = Path(__file__).parent
    project_root  = pkg_dir.parent
    instance_dir  = project_root / "instance"
    templates_dir = pkg_dir / "templates"
    static_dir    = pkg_dir / "static"

    app = Flask(
        __name__,
        instance_path=str(instance_dir),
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

    # Instance dir & DB
    os.makedirs(app.instance_path, exist_ok=True)
    default_sqlite = "sqlite:///" + os.path.join(app.instance_path, "data.db")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", default_sqlite)
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)
    with app.app_context():
        db.create_all()

        # Migrazione "kind" se manca
        try:
            insp = inspect(db.engine)
            cols = [c["name"] for c in insp.get_columns("project")]
            if "kind" not in cols:
                db.session.execute(
                    text("ALTER TABLE project ADD COLUMN kind VARCHAR(32) NOT NULL DEFAULT 'ledger'")
                )
                db.session.commit()
        except Exception:
            print("[SCHEMA][WARN] ALTER TABLE project.kind fallito:")
            traceback.print_exc()

        # Bootstrap: crea un admin se non esistono utenti
        if not User.query.first():
            username = os.environ.get("FIRST_ADMIN_USERNAME", "admin")
            password = os.environ.get("FIRST_ADMIN_PASSWORD", "AdminPass123!")
            db.session.add(User(
                username=username,
                role="admin",
                password_hash=generate_password_hash(password),
                is_active=True
            ))
            db.session.commit()
            print(f"[BOOTSTRAP] Admin creato: {username}")

    # Blueprints
    init_auth(app)
    app.register_blueprint(auth_bp)
    app.register_blueprint(projects_bp)

    # current_user nei template
    @app.context_processor
    def inject_user():
        uid = session.get("user_id")
        u = User.query.get(uid) if uid else None
        return {"current_user": u}

    return app
