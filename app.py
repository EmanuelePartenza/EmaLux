import os
from datetime import timedelta

from flask import (Flask, redirect, render_template_string, request, session,
                   url_for)
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "chiave-provvisoria")  # la cambieremo online
app.permanent_session_lifetime = timedelta(days=7)

USERS = {
    "ema": generate_password_hash("password")
}

PAGE = """
<h1>Ciao {{user}} 👋</h1>
<p>Sito privato funzionante!</p>
<a href="{{ url_for('logout') }}">Logout</a>
"""

@app.route("/")
def home():
    if "user" not in session:
        return redirect(url_for("login"))
    return render_template_string(PAGE, user=session["user"])

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        u = request.form["username"]
        p = request.form["password"]
        if u in USERS and check_password_hash(USERS[u], p):
            session["user"] = u
            session.permanent = True
            return redirect(url_for("home"))
        return "Credenziali errate"
    return """
    <form method="post">
      <input name="username" placeholder="utente"><br>
      <input type="password" name="password" placeholder="password"><br>
      <button>Entra</button>
    </form>
    """

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

if __name__ == "__main__":
    app.run(debug=True)
