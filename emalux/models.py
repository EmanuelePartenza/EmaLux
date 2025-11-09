from datetime import datetime

from .db import db


class Project(db.Model):
    id   = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    kind = db.Column(db.String(32), nullable=False, default="ledger")  # NEW: "ledger" | "blog"

class Transaction(db.Model):
    id          = db.Column(db.Integer, primary_key=True)
    project_id  = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    lender      = db.Column(db.String(10), nullable=False)     # "Ema" | "Lux"
    amount_cents= db.Column(db.Integer, nullable=False)
    note        = db.Column(db.String(250), nullable=True)
    project = db.relationship("Project",
        backref=db.backref("transactions", lazy="dynamic", cascade="all, delete-orphan"))

# NEW: post del blog
class BlogPost(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    title      = db.Column(db.String(200), nullable=False)
    slug       = db.Column(db.String(220), nullable=False, unique=True)
    content    = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    project = db.relationship("Project",
        backref=db.backref("posts", lazy="dynamic", cascade="all, delete-orphan"))
