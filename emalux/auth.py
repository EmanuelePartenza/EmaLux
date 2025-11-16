# emalux/auth.py
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from .db import db
from .models import User, UserRequest
from .utils import login_required, roles_required

bp = Blueprint("auth", __name__)

def init_auth(app):
    pass

# --- LOGIN ---
@bp.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        if not username or not password:
            return render_template("login.html", error="Inserisci utente e password"), 400

        u = User.query.filter_by(username=username, is_active=True).first()
        if not u or not check_password_hash(u.password_hash, password):
            return render_template("login.html", error="Credenziali non valide"), 401

        session["user_id"] = u.id
        session["user"] = u.username
        session["role"] = u.role
        session.permanent = True
        return redirect(url_for("projects.index"))

    return render_template("login.html", error=None)

# --- LOGOUT ---
@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))

# --- REGISTRAZIONE: crea richiesta ---
@bp.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        email    = (request.form.get("email") or "").strip() or None
        pwd      = request.form.get("password") or ""
        pwd2     = request.form.get("password2") or ""

        if not username or not pwd or not pwd2:
            return render_template("register.html", error="Compila tutti i campi obbligatori"), 400
        if pwd != pwd2:
            return render_template("register.html", error="Le password non coincidono"), 400
        if User.query.filter_by(username=username).first():
            return render_template("register.html", error="Username già registrato"), 400
        if UserRequest.query.filter_by(username=username, status="pending").first():
            return render_template("register.html", error="Esiste già una richiesta in attesa per questo username"), 400

        req = UserRequest(
            username=username,
            email=email,
            password_hash=generate_password_hash(pwd),
            status="pending"
        )
        db.session.add(req); db.session.commit()
        flash(("ok", "Richiesta inviata. Un admin la valuterà."))
        return redirect(url_for("auth.login"))

    return render_template("register.html", error=None)

# --- ADMIN: richieste pendenti ---
@bp.route("/admin/requests")
@roles_required("admin")
def admin_requests():
    pending = UserRequest.query.filter_by(status="pending").order_by(UserRequest.created_at.asc()).all()
    return render_template("admin/requests.html", pending=pending)

# --- ADMIN: approva ---
@bp.route("/admin/requests/<int:req_id>/approve", methods=["POST"])
@roles_required("admin")
def admin_request_approve(req_id):
    req = UserRequest.query.get_or_404(req_id)
    if req.status != "pending":
        abort(400)
    if User.query.filter_by(username=req.username).first():
        flash(("err", "Username già in uso"))
        return redirect(url_for("auth.admin_requests"))
    u = User(username=req.username, email=req.email, role="reader",  # default: reader
             password_hash=req.password_hash, is_active=True)
    db.session.add(u)
    req.status = "approved"
    db.session.commit()
    flash(("ok", f"Utente '{u.username}' approvato"))
    return redirect(url_for("auth.admin_requests"))

# --- ADMIN: rifiuta ---
@bp.route("/admin/requests/<int:req_id>/reject", methods=["POST"])
@roles_required("admin")
def admin_request_reject(req_id):
    req = UserRequest.query.get_or_404(req_id)
    if req.status != "pending":
        abort(400)
    req.status = "rejected"
    db.session.commit()
    flash(("ok", "Richiesta rifiutata"))
    return redirect(url_for("auth.admin_requests"))

# --- ACCOUNT: cambio password ---
@bp.route("/account/password", methods=["GET","POST"])
@login_required
def account_password():
    u = User.query.get(session["user_id"])
    if request.method == "POST":
        cur = request.form.get("current_password") or ""
        new = request.form.get("new_password") or ""
        rep = request.form.get("repeat_password") or ""
        if not check_password_hash(u.password_hash, cur):
            return render_template("account_password.html", error="Password attuale errata"), 400
        if not new or new != rep:
            return render_template("account_password.html", error="Le nuove password non coincidono"), 400
        u.password_hash = generate_password_hash(new)
        db.session.commit()
        flash(("ok", "Password aggiornata"))
        return redirect(url_for("projects.index"))
    return render_template("account_password.html", error=None)
