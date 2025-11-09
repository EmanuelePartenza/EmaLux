import json
import os
import re
import traceback
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from flask import (Flask, abort, flash, redirect, render_template_string,
                   request, session, url_for)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash

# -----------------------------------------------------------------------------
# Config base
# -----------------------------------------------------------------------------
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "chiave-provvisoria")
app.permanent_session_lifetime = timedelta(days=7)

SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() in ("1","true","yes")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=SESSION_COOKIE_SECURE,
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)

# DB SQLite (file locale)
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///data.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

# -----------------------------------------------------------------------------
# Autenticazione: carica utenti da ENV o file fallback
# -----------------------------------------------------------------------------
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

    base = os.path.dirname(__file__)
    for name in ("Users_Json.txt", "User_JSON.txt", "users.json"):
        path = os.path.join(base, name)
        if os.path.exists(path):
            try:
                data = json.loads(open(path, "r", encoding="utf-8").read())
                if isinstance(data, dict):
                    print(f"[USERS] File {name} → {list(data.keys())}")
                    return data
            except Exception:
                print(f"[USERS][ERR] File {name} non parseabile:")
                traceback.print_exc()

    print("[USERS][WARN] Nessun utente caricato")
    return {}

USERS = load_users()

# -----------------------------------------------------------------------------
# Modelli
# -----------------------------------------------------------------------------
class Project(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    # per espansioni future: partecipanti custom; ora fissiamo Ema/Lux

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    lender = db.Column(db.String(10), nullable=False)  # "Ema" o "Lux"
    amount_cents = db.Column(db.Integer, nullable=False)  # salviamo in centesimi
    note = db.Column(db.String(250), nullable=True)

    project = db.relationship("Project", backref=db.backref("transactions", lazy="dynamic", cascade="all, delete-orphan"))

with app.app_context():
    db.create_all()

# -----------------------------------------------------------------------------
# Utilità
# -----------------------------------------------------------------------------
EMALUX = ("Ema", "Lux")

def parse_amount_to_cents(text: str) -> int:
    """
    Accetta '500', '+500', '22,43', '22.43'.
    Ritorna importo in centesimi (int), >0 sempre.
    """
    s = (text or "").strip()
    # togli eventuale '+'
    if s.startswith("+"):
        s = s[1:].strip()
    # sostituisci virgola con punto
    s = s.replace(",", ".")
    try:
        val = Decimal(s)
    except InvalidOperation:
        raise ValueError("Importo non valido")

    if val <= 0:
        raise ValueError("L'importo deve essere positivo")

    # arrotonda a 2 decimali e converti in centesimi
    cents = int((val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100))
    return cents

def format_eur(cents: int) -> str:
    val = Decimal(cents) / Decimal(100)
    # formato italiano: virgola decimale
    return f"{val:.2f}".replace(".", ",")

def compute_balance(project: Project) -> dict:
    """
    Calcola saldo netto:
    saldo_ema = somme prestate da Ema - somme prestate da Lux (visto dal lato Ema).
    Se saldo_ema > 0 → Lux deve soldi a Ema.
    Se saldo_ema < 0 → Ema deve soldi a Lux.
    """
    q = project.transactions
    ema_cents = sum(t.amount_cents for t in q.filter_by(lender="Ema").all())
    lux_cents = sum(t.amount_cents for t in q.filter_by(lender="Lux").all())
    saldo = ema_cents - lux_cents
    return {"ema": ema_cents, "lux": lux_cents, "saldo": saldo}

def login_required(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

# -----------------------------------------------------------------------------
# Template (inline per semplicità)
# -----------------------------------------------------------------------------
BASE = """
<!doctype html><html lang="it"><meta charset="utf-8">
<title>{{ title or "EmaLux" }}</title>
<style>
  body{font-family:system-ui;margin:2rem;max-width:900px}
  a{color:#0a58ca;text-decoration:none} a:hover{text-decoration:underline}
  .row{display:flex;gap:1rem;align-items:center;flex-wrap:wrap}
  .card{border:1px solid #ddd;border-radius:12px;padding:1rem;margin:.5rem 0;box-shadow:0 1px 3px rgba(0,0,0,.04)}
  .muted{color:#666}
  .right{text-align:right}
  input,select,button{font-size:1rem;padding:.5rem;border:1px solid #ccc;border-radius:8px}
  button{cursor:pointer}
  .err{color:#b00020}
  .ok{color:#0a8}
  table{width:100%;border-collapse:collapse}
  th,td{padding:.5rem;border-bottom:1px solid #eee}
</style>
<body>
  <div class="row" style="justify-content:space-between">
    <div><strong>EmaLux</strong></div>
    <div>
    {% if session.get('user') %}
      Ciao <strong>{{session['user']}}</strong> — <a href="{{ url_for('logout') }}">Logout</a>
    {% endif %}
    </div>
  </div>
  {% with msgs = get_flashed_messages(with_categories=true) %}
    {% if msgs %}
      <div>
        {% for cat, m in msgs %}
          <p class="{{cat}}">{{m}}</p>
        {% endfor %}
      </div>
    {% endif %}
  {% endwith %}
  {{ body|safe }}
</body></html>
"""

def render(page_title, body_html):
    return render_template_string(BASE, title=page_title, body=body_html)

LOGIN = """
<h1>Accedi</h1>
{% if error %}<p class="err">{{error}}</p>{% endif %}
<form method="post" autocomplete="off" class="card">
  <label>Utente<br><input name="username" required autofocus></label><br>
  <label>Password<br><input type="password" name="password" required></label><br>
  <button>Entra</button>
</form>
"""

HOME = """
<div class="row" style="justify-content:space-between;align-items:center">
  <h1>Progetti</h1>
  <form method="post" action="{{ url_for('create_project') }}" class="row">
    <input name="name" placeholder="Nuovo progetto" required>
    <button type="submit">Crea</button>
  </form>
</div>

{% if projects %}
  {% for p in projects %}
    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div>
          <a href="{{ url_for('project_detail', project_id=p.id) }}"><strong>{{ p.name }}</strong></a>
          <div class="muted">Partecipanti: Ema & Lux</div>
        </div>
        <div class="right">
          {% set saldo = balances[p.id]['saldo'] %}
          {% if saldo > 0 %}
            <div><strong>Saldo:</strong> Lux deve € {{ balances[p.id]['saldo_fmt'] }} a Ema</div>
          {% elif saldo < 0 %}
            <div><strong>Saldo:</strong> Ema deve € {{ balances[p.id]['saldo_fmt'] }} a Lux</div>
          {% else %}
            <div><strong>Saldo:</strong> pari</div>
          {% endif %}
          <div class="muted">Ema ha prestato: € {{ balances[p.id]['ema_fmt'] }} • Lux ha prestato: € {{ balances[p.id]['lux_fmt'] }}</div>
        </div>
      </div>
    </div>
  {% endfor %}
{% else %}
  <p class="muted">Nessun progetto. Crea il primo qui sopra.</p>
{% endif %}
"""

PROJECT_DETAIL = """
<div class="row" style="justify-content:space-between;align-items:center">
  <h1>{{ project.name }}</h1>
  <form method="post" action="{{ url_for('delete_project', project_id=project.id) }}" onsubmit="return confirm('Eliminare il progetto?');">
    <button type="submit">Elimina progetto</button>
  </form>
</div>

<div class="card">
  {% set saldo = balance['saldo'] %}
  {% if saldo > 0 %}
    <div><strong>Saldo:</strong> Lux deve € {{ balance['saldo_fmt'] }} a Ema</div>
  {% elif saldo < 0 %}
    <div><strong>Saldo:</strong> Ema deve € {{ balance['saldo_fmt'] }} a Lux</div>
  {% else %}
    <div><strong>Saldo:</strong> pari</div>
  {% endif %}
  <div class="muted">Ema ha prestato: € {{ balance['ema_fmt'] }} • Lux ha prestato: € {{ balance['lux_fmt'] }}</div>
</div>

<h2>Aggiungi transazione</h2>
<form method="post" action="{{ url_for('add_tx', project_id=project.id) }}" class="card">
  <div class="row">
    <label>Chi ha prestato?
      <select name="lender">
        <option value="Ema">Ema</option>
        <option value="Lux">Lux</option>
      </select>
    </label>
    <label>Importo
      <input name="amount" placeholder="es. 500 o 22,43" required>
    </label>
    <label>Nota (opzionale)
      <input name="note" placeholder="descrizione">
    </label>
    <button type="submit">Aggiungi</button>
  </div>
</form>

<h2>Oppure incolla riga veloce</h2>
<form method="post" action="{{ url_for('quick_add', project_id=project.id) }}" class="card">
  <input name="line" placeholder="Ema + 500  |  Lux 22,43  |  Ema 10.00">
  <button type="submit">Aggiungi riga</button>
  <div class="muted">Formato: <code>Ema + 500</code> (Ema → Lux) oppure <code>Lux 22,43</code> (Lux → Ema)</div>
</form>

<h2>Transazioni</h2>
{% if txs %}
  <table>
    <thead><tr><th>Chi presta</th><th class="right">Importo</th><th>Nota</th><th></th></tr></thead>
    <tbody>
    {% for t in txs %}
      <tr>
        <td>{{ t.lender }}</td>
        <td class="right">€ {{ t.amount_fmt }}</td>
        <td>{{ t.note or "" }}</td>
        <td class="right">
  <div class="row" style="gap:.5rem; justify-content:flex-end">
    <a href="{{ url_for('edit_tx_form', project_id=project.id, tx_id=t.id) }}">Modifica</a>
    <form method="post" action="{{ url_for('delete_tx', project_id=project.id, tx_id=t.id) }}" onsubmit="return confirm('Eliminare la transazione?');">
      <button type="submit">Elimina</button>
    </form>
  </div>
</td>

      </tr>
    {% endfor %}
    </tbody>
  </table>
{% else %}
  <p class="muted">Nessuna transazione ancora.</p>
{% endif %}

<p><a href="{{ url_for('index') }}">← Torna ai progetti</a></p>
"""
EDIT_TX = """
<h1>Modifica transazione</h1>

<div class="card">
  <form method="post" action="{{ url_for('edit_tx', project_id=project.id, tx_id=tx.id) }}" class="row">
    <label>Chi ha prestato?
      <select name="lender">
        <option value="Ema" {{ 'selected' if tx.lender=='Ema' else '' }}>Ema</option>
        <option value="Lux" {{ 'selected' if tx.lender=='Lux' else '' }}>Lux</option>
      </select>
    </label>
    <label>Importo
      <input name="amount" value="{{ tx.amount_prefill }}" required>
    </label>
    <label>Nota (opzionale)
      <input name="note" value="{{ tx.note or '' }}">
    </label>
    <div class="row" style="gap:.5rem">
      <button type="submit">Salva</button>
      <a href="{{ url_for('project_detail', project_id=project.id) }}">Annulla</a>
    </div>
  </form>
</div>
"""

# -----------------------------------------------------------------------------
# Login / Logout
# -----------------------------------------------------------------------------
def validate_login_form(username: str, password: str):
    u = (username or "").strip()
    p = password or ""
    if not u and not p: return False, "Inserisci nome utente e password"
    if not u:          return False, "Inserisci il nome utente"
    if not p:          return False, "Inserisci la password"
    return True, None

def authenticate(username: str, password: str):
    if username not in USERS:
        return False, "Nome utente inesistente"
    if not check_password_hash(USERS[username], password):
        return False, "Password errata"
    return True, None

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        u = request.form.get("username","")
        p = request.form.get("password","")

        ok, err = validate_login_form(u, p)
        if not ok: return render_template_string(LOGIN, error=err), 400

        ok, err = authenticate(u.strip(), p)
        if not ok: return render_template_string(LOGIN, error=err), 401

        session["user"] = u.strip()
        session.permanent = True
        return redirect(url_for("index"))

    return render_template_string(LOGIN, error=None)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# -----------------------------------------------------------------------------
# Progetti
# -----------------------------------------------------------------------------
@app.route("/")
@login_required
def index():
    projects = Project.query.order_by(Project.name.asc()).all()
    balances = {}
    for p in projects:
        b = compute_balance(p)
        balances[p.id] = {
            "ema_fmt": format_eur(b["ema"]),
            "lux_fmt": format_eur(b["lux"]),
            "saldo": b["saldo"],
            "saldo_fmt": format_eur(abs(b["saldo"]))
        }
    return render("Progetti", render_template_string(HOME, projects=projects, balances=balances))

@app.route("/projects/create", methods=["POST"])
@login_required
def create_project():
    name = (request.form.get("name") or "").strip()
    if not name:
        flash(("err", "Inserisci un nome progetto"))
        return redirect(url_for("index"))
    if Project.query.filter_by(name=name).first():
        flash(("err", "Esiste già un progetto con questo nome"))
        return redirect(url_for("index"))
    db.session.add(Project(name=name))
    db.session.commit()
    flash(("ok", f"Progetto '{name}' creato"))
    return redirect(url_for("index"))

@app.route("/projects/<int:project_id>")
@login_required
def project_detail(project_id):
    project = Project.query.get_or_404(project_id)
    b = compute_balance(project)
    txs = (Transaction.query
           .filter_by(project_id=project.id)
           .order_by(Transaction.id.desc())
           .all())
    txs_view = [{"id":t.id, "lender":t.lender, "amount_fmt":format_eur(t.amount_cents), "note":t.note} for t in txs]
    ctx = {
        "project": project,
        "balance": {"ema_fmt":format_eur(b["ema"]),
                    "lux_fmt":format_eur(b["lux"]),
                    "saldo": b["saldo"],
                    "saldo_fmt": format_eur(abs(b["saldo"]))},
        "txs": txs_view
    }
    return render(project.name, render_template_string(PROJECT_DETAIL, **ctx))

@app.route("/projects/<int:project_id>/delete", methods=["POST"])
@login_required
def delete_project(project_id):
    project = Project.query.get_or_404(project_id)
    db.session.delete(project)
    db.session.commit()
    flash(("ok", "Progetto eliminato"))
    return redirect(url_for("index"))


# -----------------------------------------------------------------------------
# Transazioni
# -----------------------------------------------------------------------------
@app.route("/projects/<int:project_id>/add", methods=["POST"])
@login_required
def add_tx(project_id):
    project = Project.query.get_or_404(project_id)
    lender = request.form.get("lender")
    amount = request.form.get("amount")
    note = (request.form.get("note") or "").strip()

    if lender not in EMALUX:
        flash(("err","Scegli Ema o Lux"))
        return redirect(url_for("project_detail", project_id=project.id))
    try:
        cents = parse_amount_to_cents(amount)
    except ValueError as e:
        flash(("err", str(e)))
        return redirect(url_for("project_detail", project_id=project.id))

    db.session.add(Transaction(project_id=project.id, lender=lender, amount_cents=cents, note=note or None))
    db.session.commit()
    flash(("ok","Transazione aggiunta"))
    return redirect(url_for("project_detail", project_id=project.id))

# Aggiunta rapida: "Ema + 500" oppure "Lux 22,43"
LINE_RE = re.compile(r"^\s*(Ema|Lux)\s*[+ ]\s*([0-9]+(?:[.,][0-9]{1,2})?)\s*$", re.IGNORECASE)
@app.route("/projects/<int:project_id>/quick", methods=["POST"])
@login_required
def quick_add(project_id):
    project = Project.query.get_or_404(project_id)
    line = request.form.get("line","")
    m = LINE_RE.match(line)
    if not m:
        flash(("err","Formato riga non valido. Esempi: 'Ema + 500' • 'Lux 22,43'"))
        return redirect(url_for("project_detail", project_id=project.id))
    lender = m.group(1).capitalize()
    amount = m.group(2)
    try:
        cents = parse_amount_to_cents(amount)
    except ValueError as e:
        flash(("err", str(e)))
        return redirect(url_for("project_detail", project_id=project.id))

    db.session.add(Transaction(project_id=project.id, lender=lender, amount_cents=cents))
    db.session.commit()
    flash(("ok","Transazione aggiunta"))
    return redirect(url_for("project_detail", project_id=project.id))

@app.route("/projects/<int:project_id>/tx/<int:tx_id>/delete", methods=["POST"])
@login_required
def delete_tx(project_id, tx_id):
    project = Project.query.get_or_404(project_id)
    tx = Transaction.query.filter_by(id=tx_id, project_id=project.id).first_or_404()
    db.session.delete(tx)
    db.session.commit()
    flash(("ok","Transazione eliminata"))
    return redirect(url_for("project_detail", project_id=project.id))

@app.route("/projects/<int:project_id>/tx/<int:tx_id>/edit", methods=["GET"])
@login_required
def edit_tx_form(project_id, tx_id):
    project = Project.query.get_or_404(project_id)
    tx = Transaction.query.filter_by(id=tx_id, project_id=project.id).first_or_404()

    # amount prefill con virgola italiana
    amount_prefill = format_eur(tx.amount_cents).replace(".", ",")
    ctx = {
        "project": project,
        "tx": {
            "id": tx.id,
            "lender": tx.lender,
            "amount_prefill": amount_prefill,
            "note": tx.note or ""
        }
    }
    return render(f"Modifica transazione #{tx.id}", render_template_string(EDIT_TX, **ctx))


@app.route("/projects/<int:project_id>/tx/<int:tx_id>/edit", methods=["POST"])
@login_required
def edit_tx(project_id, tx_id):
    project = Project.query.get_or_404(project_id)
    tx = Transaction.query.filter_by(id=tx_id, project_id=project.id).first_or_404()

    lender = request.form.get("lender")
    amount = request.form.get("amount")
    note   = (request.form.get("note") or "").strip()

    if lender not in EMALUX:
        flash(("err","Scegli Ema o Lux"))
        return redirect(url_for("edit_tx_form", project_id=project.id, tx_id=tx.id))

    try:
        cents = parse_amount_to_cents(amount)
    except ValueError as e:
        flash(("err", str(e)))
        return redirect(url_for("edit_tx_form", project_id=project.id, tx_id=tx.id))

    tx.lender = lender
    tx.amount_cents = cents
    tx.note = note or None
    db.session.commit()

    flash(("ok","Transazione aggiornata"))
    return redirect(url_for("project_detail", project_id=project.id))

# -----------------------------------------------------------------------------
# Avvio
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=True)
