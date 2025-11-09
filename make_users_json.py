import json
import logging
import os
from datetime import timedelta

from flask import (Flask, abort, redirect, render_template_string, request,
                   session, url_for)
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash


def create_app():
    app = Flask(__name__)

    # --- Config sicurezza / produzione ---
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)  # rispetta X-Forwarded-* (HTTPS)
    app.secret_key = os.environ["SECRET_KEY"]  # in prod DEVE essere settata
    app.permanent_session_lifetime = timedelta(days=7)
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=True,  # cookie valido solo su HTTPS
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,  # 2MB (difesa base)
    )

    # --- Carica utenti da ENV ---
    raw = os.environ.get("USERS_JSON", "")
    try:
        USERS = json.loads(raw) if raw else {}
        if not isinstance(USERS, dict):
            USERS = {}
    except Exception:
        USERS = {}

    if not USERS:
        # In produzione è meglio fallire presto se mancano gli utenti
        logging.error("USERS_JSON mancante o invalido: nessun utente configurato.")
        # puoi scegliere: sollevare errore o mostrare 503
        # raise RuntimeError("USERS_JSON mancante o invalido")
        # qui lasciamo girare ma con login impossibile

    PAGE = """
    <!doctype html>
    <html lang="it"><meta charset="utf-8">
    <title>Area riservata</title>
    <style>body{font-family:system-ui;margin:2rem;max-width:720px}</style>
    <h1>Ciao {{user}} 👋</h1>
    <p>Accesso effettuato.</p>
    <p><a href="{{ url_for('logout') }}">Logout</a></p>
    </html>
    """

    LOGIN = """
    <!doctype html>
    <html lang="it"><meta charset="utf-8">
    <title>Login</title>
    <style>body{font-family:system-ui;margin:2rem;max-width:420px}</style>
    <h1>Accedi</h1>
    {% if error %}<p style="color:#c00">{{error}}</p>{% endif %}
    <form method="post" autocomplete="off">
      <label>Utente<br><input name="username" required autofocus></label><br><br>
      <label>Password<br><input type="password" name="password" required></label><br><br>
      <button type="submit">Entra</button>
    </form>
    </html>
    """

    @app.route("/")
    def index():
        if "user" not in session:
            return redirect(url_for("login"))
        return render_template_string(PAGE, user=session["user"])

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            u = request.form.get("username", "")
            p = request.form.get("password", "")
            ok = (u in USERS) and check_password_hash(USERS[u], p)
            if ok:
                session["user"] = u
                session.permanent = True
                return redirect(url_for("index"))
            # piccolo delay anti-bruteforce “soft”
            # (in prod: valutare ratelimit a livello proxy)
            return render_template_string(LOGIN, error="Credenziali errate"), 401
        return render_template_string(LOGIN, error=None)

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/healthz")
    def healthz():
        # semplice healthcheck per il PaaS / uptime monitor
        return {"status": "ok"}, 200

    return app


app = create_app()

if __name__ == "__main__":
    # Per test locale (senza gunicorn). In prod parte via gunicorn.
    port = int(os.environ.get("PORT", "8080"))
    app.run(host="0.0.0.0", port=port, debug=False)
