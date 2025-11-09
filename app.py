import json
import os
import re
import traceback
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from flask import (Flask, flash, redirect, render_template, request, session,
                   url_for)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash

# -----------------------------------------------------------------------------
# Configurazione app
# -----------------------------------------------------------------------------
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "chiave-provvisoria")
app.permanent_session_lifetime = timedelta(days=7)

SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() in ("1", "true", "yes")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=SESSION_COOKIE_SECURE,
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)

# DB: SQLite di default, Postgres se presente DATABASE_URL
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///data.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

# -----------------------------------------------------------------------------
# Autenticazione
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
                with open(path, "r", encoding="utf-8") as f:
                    data = json.loads(f.read())
                if isinstance(data, dict):
                    print(f"[USERS] File {name} → {list(data.keys())}")
                    return data
            except Exception:
                print(f"[USERS][ERR] File {name} non parseabile:")
                traceback.print_exc()
    print("[USERS][WARN] Nessun utente caricato")
    return {}

USERS = load_users()
EMALUX = ("Ema", "Lux")

# -----------------------------------------------------------------------------
# Modelli
# -----------------------------------------------------------------------------
class Project(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    lender = db.Column(db.String(10), nullable=False)        # "Ema" o "Lux"
    amount_cents = db.Column(db.Integer, nullable=False)     # in centesimi
    note = db.Column(db.String(250), nullable=True)

    project = db.relationship("Project",
        backref=db.backref("transactions", lazy="dynamic", cascade="all, delete-orphan"))

with app.app_context():
    db.create_all()

# -----------------------------------------------------------------------------
# Utilità
# -----------------------------------------------------------------------------
def parse_amount_to_cents(text: str) -> int:
    s = (text or "").strip()
    if s.startswith("+"): s = s[1:].strip()
    s = s.replace(",", ".")
    from decimal import Decimal, InvalidOperation
    try:
        val = Decimal(s)
    except InvalidOperation:
        raise ValueError("Importo non valido")
    if val <= 0:
        raise ValueError("L'importo deve essere positivo")
    return int((val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100))

def format_eur(cents: int) -> str:
    from decimal import Decimal
    val = Decimal(cents) / Decimal(100)
    return f"{val:.2f}".replace(".", ",")

def compute_balance(project: Project) -> dict:
    q = project.transactions
    ema = sum(t.amount_cents for t in q.filter_by(lender="Ema").all())
    lux = sum(t.amount_cents for t in q.filter_by(lender="Lux").all())
    return {"ema": ema, "lux": lux, "saldo": ema - lux}

def login_required(fn):
    from functools import wraps
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

# -----------------------------------------------------------------------------
# Login / Logout
# -----------------------------------------------------------------------------
def validate_login_form(username: str, password: str):
    u = (username or "").strip(); p = password or ""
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
        if not ok: return render_template("login.html", error=err), 400
        ok, err = authenticate(u.strip(), p)
        if not ok: return render_template("login.html", error=err), 401
        session["user"] = u.strip()
        session.permanent = True
        return redirect(url_for("index"))
    return render_template("login.html", error=None)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# -----------------------------------------------------------------------------
# Pagine / Progetti
# -----------------------------------------------------------------------------
@app.route("/")
@login_required
def index():
    projects = Project.query.order_by(Project.name.asc()).all()
    balances = {}
    for p in projects:
        b = compute_balance(p)
        balances[p.id] = {
            "ema_fmt":  format_eur(b["ema"]),
            "lux_fmt":  format_eur(b["lux"]),
            "saldo":    b["saldo"],
            "saldo_fmt":format_eur(abs(b["saldo"]))
        }
    return render_template("index.html", projects=projects, balances=balances)

@app.route("/projects/create", methods=["POST"])
@login_required
def create_project():
    name = (request.form.get("name") or "").strip()
    if not name:
        flash(("err", "Inserisci un nome progetto")); return redirect(url_for("index"))
    if Project.query.filter_by(name=name).first():
        flash(("err", "Esiste già un progetto con questo nome")); return redirect(url_for("index"))
    db.session.add(Project(name=name)); db.session.commit()
    flash(("ok", f"Progetto '{name}' creato")); return redirect(url_for("index"))

@app.route("/projects/<int:project_id>")
@login_required
def project_detail(project_id):
    project = Project.query.get_or_404(project_id)
    b = compute_balance(project)
    txs = (Transaction.query.filter_by(project_id=project.id)
           .order_by(Transaction.id.desc()).all())
    txs_view = [{"id":t.id, "lender":t.lender, "amount_fmt":format_eur(t.amount_cents), "note":t.note} for t in txs]
    ctx = {
        "project": project,
        "balance": {"ema_fmt":format_eur(b["ema"]),
                    "lux_fmt":format_eur(b["lux"]),
                    "saldo": b["saldo"],
                    "saldo_fmt": format_eur(abs(b["saldo"]))},
        "txs": txs_view
    }
    return render_template("project_detail.html", **ctx)

@app.route("/projects/<int:project_id>/delete", methods=["POST"])
@login_required
def delete_project(project_id):
    project = Project.query.get_or_404(project_id)
    db.session.delete(project); db.session.commit()
    flash(("ok", "Progetto eliminato")); return redirect(url_for("index"))

# -----------------------------------------------------------------------------
# Transazioni
# -----------------------------------------------------------------------------
@app.route("/projects/<int:project_id>/add", methods=["POST"])
@login_required
def add_tx(project_id):
    project = Project.query.get_or_404(project_id)
    lender = request.form.get("lender"); amount = request.form.get("amount")
    note = (request.form.get("note") or "").strip()
    if lender not in EMALUX:
        flash(("err","Scegli Ema o Lux")); return redirect(url_for("project_detail", project_id=project.id))
    try:
        cents = parse_amount_to_cents(amount)
    except ValueError as e:
        flash(("err", str(e))); return redirect(url_for("project_detail", project_id=project.id))
    db.session.add(Transaction(project_id=project.id, lender=lender, amount_cents=cents, note=note or None))
    db.session.commit(); flash(("ok","Transazione aggiunta"))
    return redirect(url_for("project_detail", project_id=project.id))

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
    lender = m.group(1).capitalize(); amount = m.group(2)
    try:
        cents = parse_amount_to_cents(amount)
    except ValueError as e:
        flash(("err", str(e))); return redirect(url_for("project_detail", project_id=project.id))
    db.session.add(Transaction(project_id=project.id, lender=lender, amount_cents=cents))
    db.session.commit(); flash(("ok","Transazione aggiunta"))
    return redirect(url_for("project_detail", project_id=project.id))

@app.route("/projects/<int:project_id>/tx/<int:tx_id>/delete", methods=["POST"])
@login_required
def delete_tx(project_id, tx_id):
    project = Project.query.get_or_404(project_id)
    tx = Transaction.query.filter_by(id=tx_id, project_id=project.id).first_or_404()
    db.session.delete(tx); db.session.commit()
    flash(("ok","Transazione eliminata"))
    return redirect(url_for("project_detail", project_id=project.id))

@app.route("/projects/<int:project_id>/tx/<int:tx_id>/edit", methods=["GET"])
@login_required
def edit_tx_form(project_id, tx_id):
    project = Project.query.get_or_404(project_id)
    tx = Transaction.query.filter_by(id=tx_id, project_id=project.id).first_or_404()
    amount_prefill = format_eur(tx.amount_cents).replace(".", ",")
    ctx = {"project": project, "tx": {"id": tx.id, "lender": tx.lender, "amount_prefill": amount_prefill, "note": tx.note or ""}}
    return render_template("edit_tx.html", **ctx)

@app.route("/projects/<int:project_id>/tx/<int:tx_id>/edit", methods=["POST"])
@login_required
def edit_tx(project_id, tx_id):
    project = Project.query.get_or_404(project_id)
    tx = Transaction.query.filter_by(id=tx_id, project_id=project.id).first_or_404()
    lender = request.form.get("lender"); amount = request.form.get("amount"); note = (request.form.get("note") or "").strip()
    if lender not in EMALUX:
        flash(("err","Scegli Ema o Lux")); return redirect(url_for("edit_tx_form", project_id=project.id, tx_id=tx.id))
    try:
        cents = parse_amount_to_cents(amount)
    except ValueError as e:
        flash(("err", str(e))); return redirect(url_for("edit_tx_form", project_id=project.id, tx_id=tx.id))
    tx.lender = lender; tx.amount_cents = cents; tx.note = note or None
    db.session.commit(); flash(("ok","Transazione aggiornata"))
    return redirect(url_for("project_detail", project_id=project.id))

# -----------------------------------------------------------------------------
# Avvio locale
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=True)
