# emalux/models.py
from datetime import datetime

from .db import db


class Project(db.Model):
    __tablename__ = "project"
    id   = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    kind = db.Column(db.String(32), nullable=False, default="ledger")  # "ledger" | "blog" | future

class Transaction(db.Model):
    __tablename__ = "transaction"
    id          = db.Column(db.Integer, primary_key=True)
    project_id  = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    lender      = db.Column(db.String(10), nullable=False)     # "Ema" | "Lux"
    amount_cents= db.Column(db.Integer, nullable=False)
    note        = db.Column(db.String(250), nullable=True)

    project = db.relationship(
        "Project",
        backref=db.backref("transactions", lazy="dynamic", cascade="all, delete-orphan")
    )

class BlogPost(db.Model):
    __tablename__ = "blog_post"
    id         = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    title      = db.Column(db.String(200), nullable=False)
    slug       = db.Column(db.String(220), nullable=False, unique=True)
    content    = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    project = db.relationship(
        "Project",
        backref=db.backref("posts", lazy="dynamic", cascade="all, delete-orphan")
    )

# --- NUOVI MODELLI PER UTENTI E REGISTRAZIONI ---

class User(db.Model):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(200), unique=True, nullable=True)
    role = db.Column(db.String(16), nullable=False, default="reader")  # admin|writer|reader
    password_hash = db.Column(db.String(256), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

class UserRequest(db.Model):
    __tablename__ = "user_request"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(200), nullable=True)
    password_hash = db.Column(db.String(256), nullable=False)
    status = db.Column(db.String(16), nullable=False, default="pending")  # pending|approved|rejected
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
