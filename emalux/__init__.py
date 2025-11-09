# emalux/__init__.py
import json
import os
import traceback
from datetime import timedelta
from pathlib import Path

from flask import Flask
from sqlalchemy import inspect, text

from . import models  # noqa: F401 (importa i modelli per create_all)
from .auth import bp as auth_bp
from .auth import init_auth
from .db import db
from .projects import bp as projects_bp


def create_app():
    # Percorsi
    pkg_dir       = Path(__file__).parent             # .../EmaLux/emalux
    project_root  = pkg_dir.parent                    # .../EmaLux
    instance_dir  = project_root / "instance"         # .../EmaLux/instance
    templates_dir = pkg_dir / "templates"             # .../EmaLux/emalux/templates
    static_dir    = pkg_dir / "static"                # .../EmaLux/emalux/static

    app = Flask(
        __name__,
        instance_path=str(instance_dir),              # forza l'instance nella root progetto
        template_folder=str(templates_dir),
        static_folder=str(static_dir),
    )

    # ---------------- Config base ----------------
    app.secret_key = os.environ.get("SECRET_KEY", "chiave-provvisoria")
    app.permanent_session_lifetime = timedelta(days=7)
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() in ("1","true","yes")
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=SESSION_COOKIE_SECURE,
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,  # 2MB
    )

    # Assicura la cartella instance
    os.makedirs(app.instance_path, exist_ok=True)

    # ---------------- DB ----------------
    # Default locale: SQLite in instance/data.db ; in prod usa DATABASE_URL (es. Postgres)
    default_sqlite = "sqlite:///" + os.path.join(app.instance_path, "data.db")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", default_sqlite)
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)
    with app.app_context():
        db.create_all()   # crea tabelle mancanti per i modelli attuali

        # Micro-migrazione: aggiungi colonna 'kind' a 'project' se manca (per progetti esistenti)
        try:
            insp = inspect(db.engine)
            cols = [c["name"] for c in insp.get_columns("project")]
            if "kind" not in cols:
                db.session.execute(
                    text("ALTER TABLE project ADD COLUMN kind VARCHAR(32) NOT NULL DEFAULT 'ledger'")
                )
                db.session.commit()
        except Exception:
            # Non bloccare l'avvio se l'ALTER non fosse supportato in qualche scenario
            print("[SCHEMA][WARN] Impossibile applicare ALTER TABLE per 'kind':")
            traceback.print_exc()

    # ---------------- USERS (login) ----------------
    def load_users():
        raw = os.environ.get("USERS_JSON")
        if raw:
            try:
                data = json.loads(raw)
                if isinstance(data, dict):
                    print(f"[USERS] ENV → {list(data.keys())}")
                    return data
            except Exception:
                print("[USERS][ERR] USERS_JSON non parseabile:")
                traceback.print_exc()

        # fallback: file nella root progetto
        for name in ("Users_Json.txt", "User_JSON.txt", "users.json"):
            path = project_root / name
            if path.exists():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        print(f"[USERS] File {name} → {list(data.keys())}")
                        return data
                except Exception:
                    print(f"[USERS][ERR] File {name} non parseabile:")
                    traceback.print_exc()

        print("[USERS][WARN] Nessun utente caricato")
        return {}

    app.config["USERS"] = load_users()

    # ---------------- Blueprints ----------------
    init_auth(app)
    app.register_blueprint(auth_bp)
    app.register_blueprint(projects_bp)

    return app
