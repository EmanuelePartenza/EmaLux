from .db import db


class Project(db.Model):
    id   = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)

class Transaction(db.Model):
    id          = db.Column(db.Integer, primary_key=True)
    project_id  = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    lender      = db.Column(db.String(10), nullable=False)     # "Ema" o "Lux"
    amount_cents= db.Column(db.Integer, nullable=False)        # importo in centesimi
    note        = db.Column(db.String(250), nullable=True)

    project = db.relationship("Project",
        backref=db.backref("transactions", lazy="dynamic", cascade="all, delete-orphan"))
