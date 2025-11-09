from flask import Blueprint, flash, redirect, render_template, request, url_for

from .db import db
from .models import Project, Transaction
from .utils import (EMALUX, LINE_RE, compute_balance, format_eur,
                    login_required, parse_amount_to_cents)

bp = Blueprint("projects", __name__)

@bp.route("/")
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

@bp.route("/projects/create", methods=["POST"])
@login_required
def create_project():
    name = (request.form.get("name") or "").strip()
    if not name:
        flash(("err","Inserisci un nome progetto")); return redirect(url_for("projects.index"))
    if Project.query.filter_by(name=name).first():
        flash(("err","Esiste già un progetto con questo nome")); return redirect(url_for("projects.index"))
    db.session.add(Project(name=name)); db.session.commit()
    flash(("ok", f"Progetto '{name}' creato")); return redirect(url_for("projects.index"))

@bp.route("/projects/<int:project_id>")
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

@bp.route("/projects/<int:project_id>/delete", methods=["POST"])
@login_required
def delete_project(project_id):
    project = Project.query.get_or_404(project_id)
    db.session.delete(project); db.session.commit()
    flash(("ok","Progetto eliminato")); return redirect(url_for("projects.index"))

@bp.route("/projects/<int:project_id>/add", methods=["POST"])
@login_required
def add_tx(project_id):
    project = Project.query.get_or_404(project_id)
    lender = request.form.get("lender"); amount = request.form.get("amount")
    note = (request.form.get("note") or "").strip()
    if lender not in EMALUX:
        flash(("err","Scegli Ema o Lux")); return redirect(url_for("projects.project_detail", project_id=project.id))
    try:
        cents = parse_amount_to_cents(amount)
    except ValueError as e:
        flash(("err", str(e))); return redirect(url_for("projects.project_detail", project_id=project.id))
    db.session.add(Transaction(project_id=project.id, lender=lender, amount_cents=cents, note=note or None))
    db.session.commit(); flash(("ok","Transazione aggiunta"))
    return redirect(url_for("projects.project_detail", project_id=project.id))

@bp.route("/projects/<int:project_id>/quick", methods=["POST"])
@login_required
def quick_add(project_id):
    project = Project.query.get_or_404(project_id)
    line = request.form.get("line","")
    m = LINE_RE.match(line)
    if not m:
        flash(("err","Formato riga non valido. Esempi: 'Ema + 500' • 'Lux 22,43'"))
        return redirect(url_for("projects.project_detail", project_id=project.id))
    lender = m.group(1).capitalize(); amount = m.group(2)
    try:
        cents = parse_amount_to_cents(amount)
    except ValueError as e:
        flash(("err", str(e))); return redirect(url_for("projects.project_detail", project_id=project.id))
    db.session.add(Transaction(project_id=project.id, lender=lender, amount_cents=cents))
    db.session.commit(); flash(("ok","Transazione aggiunta"))
    return redirect(url_for("projects.project_detail", project_id=project.id))

@bp.route("/projects/<int:project_id>/tx/<int:tx_id>/delete", methods=["POST"])
@login_required
def delete_tx(project_id, tx_id):
    project = Project.query.get_or_404(project_id)
    tx = Transaction.query.filter_by(id=tx_id, project_id=project.id).first_or_404()
    db.session.delete(tx); db.session.commit()
    flash(("ok","Transazione eliminata"))
    return redirect(url_for("projects.project_detail", project_id=project.id))

@bp.route("/projects/<int:project_id>/tx/<int:tx_id>/edit", methods=["GET"])
@login_required
def edit_tx_form(project_id, tx_id):
    project = Project.query.get_or_404(project_id)
    tx = Transaction.query.filter_by(id=tx_id, project_id=project.id).first_or_404()
    amount_prefill = format_eur(tx.amount_cents).replace(".", ",")
    ctx = {"project": project, "tx": {"id": tx.id, "lender": tx.lender, "amount_prefill": amount_prefill, "note": tx.note or ""}}
    return render_template("edit_tx.html", **ctx)

@bp.route("/projects/<int:project_id>/tx/<int:tx_id>/edit", methods=["POST"])
@login_required
def edit_tx(project_id, tx_id):
    project = Project.query.get_or_404(project_id)
    tx = Transaction.query.filter_by(id=tx_id, project_id=project.id).first_or_404()
    lender = request.form.get("lender"); amount = request.form.get("amount"); note = (request.form.get("note") or "").strip()
    if lender not in EMALUX:
        flash(("err","Scegli Ema o Lux")); return redirect(url_for("projects.edit_tx_form", project_id=project.id, tx_id=tx.id))
    try:
        cents = parse_amount_to_cents(amount)
    except ValueError as e:
        flash(("err", str(e))); return redirect(url_for("projects.edit_tx_form", project_id=project.id, tx_id=tx.id))
    tx.lender = lender; tx.amount_cents = cents; tx.note = note or None
    db.session.commit(); flash(("ok","Transazione aggiornata"))
    return redirect(url_for("projects.project_detail", project_id=project.id))
