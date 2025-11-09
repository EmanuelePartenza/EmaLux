import json
import os
import traceback
from datetime import timedelta

from flask import (Flask, redirect, render_template_string, request, session,
                   url_for)
from werkzeug.security import check_password_hash

# -----------------------------------------------------------------------------
# Config app
# -----------------------------------------------------------------------------
app = Flask(__name__)

# In produzione DEVE essere settata via env; in locale va bene la fallback
app.secret_key = os.environ.get("SECRET_KEY", "chiave-provvisoria")
app.permanent_session_lifetime = timedelta(days=7)

# In locale SESSION_COOKIE_SECURE deve restare False, in prod True.
SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() in ("1", "true", "yes")

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=SESSION_COOKIE_SECURE,
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,  # 2MB
)

# -----------------------------------------------------------------------------
# Caricamento utenti: prima da ENV USERS_JSON, poi da file (fallback locale)
# -----------------------------------------------------------------------------
def load_users():
    # 1) ENV
    raw = os.environ.get("USERS_JSON")
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                print(f"[USERS] Caricati da ENV: {len(data)} utenti -> {list(data.keys())}")
                return data
            else:
                print("[USERS][ERR] USERS_JSON ENV non è un dict")
        except Exception:
            print("[USERS][ERR] USERS_JSON ENV non parseabile:")
            traceback.print_exc()

    # 2) File locale (più nomi accettati)
    base = os.path.dirname(__file__)
    candidates = ["Users_Json.txt", "User_JSON.txt", "users.json"]
    for name in candidates:
        path = os.path.join(base, name)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.loads(f.read())
                    if isinstance(data, dict):
                        print(f"[USERS] Caricati da file {name}: {len(data)} utenti -> {list(data.keys())}")
                        return data
                    else:
                        print(f"[USERS][ERR] {name} esiste ma non è un dict JSON")
            except Exception:
                print(f"[USERS][ERR] Impossibile leggere/parsare {name}:")
                traceback.print_exc()

    print("[USERS][WARN] Nessun utente caricato (ENV e file assenti/invalidi)")
    return {}

USERS = load_users()

# -----------------------------------------------------------------------------
# Template HTML minimi (inline)
# -----------------------------------------------------------------------------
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

# -----------------------------------------------------------------------------
# Helper: validazione + autenticazione
# -----------------------------------------------------------------------------
def validate_login_form(username: str, password: str):
    u = (username or "").strip()
    p = password or ""
    if not u and not p:
        return False, "Inserisci nome utente e password"
    if not u:
        return False, "Inserisci il nome utente"
    if not p:
        return False, "Inserisci la password"
    return True, None

def authenticate(username: str, password: str):
    if username not in USERS:
        return False, "Nome utente inesistente"
    if not check_password_hash(USERS[username], password):
        return False, "Password errata"
    return True, None

# -----------------------------------------------------------------------------
# Rotte
# -----------------------------------------------------------------------------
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

        ok, err = validate_login_form(u, p)
        if not ok:
            return render_template_string(LOGIN, error=err), 400

        ok, err = authenticate(u.strip(), p)
        if not ok:
            return render_template_string(LOGIN, error=err), 401

        session["user"] = u.strip()
        session.permanent = True
        return redirect(url_for("index"))

    return render_template_string(LOGIN, error=None)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# Rotta di debug (facoltativa): mostra gli username caricati (senza hash)
@app.route("/_debug_users")
def _debug_users():
    return {"users": list(USERS.keys()), "count": len(USERS)}

# -----------------------------------------------------------------------------
# Avvio
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    # In locale: debug On, cookie secure disattivato di default (vedi env)
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=True)
