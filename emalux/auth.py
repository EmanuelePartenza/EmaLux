from flask import (Blueprint, current_app, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash

bp = Blueprint("auth", __name__)

def init_auth(app):
    # qui potresti aggiungere rate limit, ecc.
    pass

def validate_login_form(username: str, password: str):
    u = (username or "").strip(); p = password or ""
    if not u and not p: return False, "Inserisci nome utente e password"
    if not u:          return False, "Inserisci il nome utente"
    if not p:          return False, "Inserisci la password"
    return True, None

def authenticate(username: str, password: str):
    users = current_app.config.get("USERS", {})
    if username not in users:
        return False, "Nome utente inesistente"
    if not check_password_hash(users[username], password):
        return False, "Password errata"
    return True, None

@bp.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        u = request.form.get("username","")
        p = request.form.get("password","")
        ok, err = validate_login_form(u, p)
        if not ok: return render_template("login.html", error=err), 400
        ok, err = authenticate(u.strip(), p)
        if not ok: return render_template("login.html", error=err), 401
        session["user"] = u.strip(); session.permanent = True
        return redirect(url_for("projects.index"))
    return render_template("login.html", error=None)

@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
