import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import wraps

from flask import abort, redirect, session, url_for

EMALUX = ("Ema", "Lux")
LINE_RE = re.compile(r"^\s*(Ema|Lux)\s*[+ ]\s*([0-9]+(?:[.,][0-9]{1,2})?)\s*$", re.IGNORECASE)

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("auth.login"))
        return fn(*args, **kwargs)
    return wrapper

def parse_amount_to_cents(text: str) -> int:
    s = (text or "").strip()
    if s.startswith("+"): s = s[1:].strip()
    s = s.replace(",", ".")
    try:
        val = Decimal(s)
    except InvalidOperation:
        raise ValueError("Importo non valido")
    if val <= 0:
        raise ValueError("L'importo deve essere positivo")
    return int((val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100))

def format_eur(cents: int) -> str:
    val = Decimal(cents) / Decimal(100)
    return f"{val:.2f}".replace(".", ",")

def compute_balance(project) -> dict:
    q = project.transactions
    ema = sum(t.amount_cents for t in q.filter_by(lender="Ema").all())
    lux = sum(t.amount_cents for t in q.filter_by(lender="Lux").all())
    return {"ema": ema, "lux": lux, "saldo": ema - lux}

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("auth.login"))
        return fn(*args, **kwargs)
    return wrapper

def roles_required(*roles):
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            role = session.get("role")
            if role is None:
                return redirect(url_for("auth.login"))
            if role not in roles:
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return deco

def current_user():
    from .models import User
    uid = session.get("user_id")
    return User.query.get(uid) if uid else None
