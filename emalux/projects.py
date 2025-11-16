# emalux/projects.py
from flask import Blueprint, flash, redirect, render_template, request, url_for
from slugify import slugify

from .db import db
from .models import BlogPost, Project, Transaction
from .utils import (EMALUX, LINE_RE, compute_balance, format_eur,
                    login_required, parse_amount_to_cents, roles_required)

bp = Blueprint("projects", __name__)


# -----------------------------------------------------------------------------
# Home: elenco progetti (Conti / Blog separati)
# -----------------------------------------------------------------------------
@bp.route("/")
@login_required
def index():
    # Progetti Conti
    ledger_projects = (
        Project.query.filter_by(kind="ledger")
        .order_by(Project.name.asc())
        .all()
    )
    # Progetti Blog
    blog_projects = (
        Project.query.filter_by(kind="blog")
        .order_by(Project.name.asc())
        .all()
    )

    # Saldi solo per i progetti Conti
    balances = {}
    for p in ledger_projects:
        b = compute_balance(p)
        balances[p.id] = {
            "ema_fmt": format_eur(b["ema"]),
            "lux_fmt": format_eur(b["lux"]),
            "saldo": b["saldo"],
            "saldo_fmt": format_eur(abs(b["saldo"])),
        }

    return render_template(
        "index.html",
        ledger_projects=ledger_projects,
        blog_projects=blog_projects,
        balances=balances,
    )


# -----------------------------------------------------------------------------
# Creazione / eliminazione progetti
# -----------------------------------------------------------------------------
@bp.route("/projects/create", methods=["POST"])
@login_required
@roles_required("admin", "writer")
def create_project():
    name = (request.form.get("name") or "").strip()
    kind = (request.form.get("kind") or "ledger").strip()

    if not name:
        flash(("err", "Inserisci un nome progetto"))
        return redirect(url_for("projects.index"))

    if kind not in ("ledger", "blog"):
        flash(("err", "Tipo progetto non valido"))
        return redirect(url_for("projects.index"))

    if Project.query.filter_by(name=name).first():
        flash(("err", "Esiste già un progetto con questo nome"))
        return redirect(url_for("projects.index"))

    db.session.add(Project(name=name, kind=kind))
    db.session.commit()
    flash(("ok", f"Progetto '{name}' ({kind}) creato"))
    return redirect(url_for("projects.index"))


@bp.route("/projects/<int:project_id>/delete", methods=["POST"])
@login_required
@roles_required("admin", "writer")
def delete_project(project_id):
    project = Project.query.get_or_404(project_id)
    db.session.delete(project)
    db.session.commit()
    flash(("ok", "Progetto eliminato"))
    return redirect(url_for("projects.index"))


# -----------------------------------------------------------------------------
# Dettaglio progetto (Conti | Blog)
# -----------------------------------------------------------------------------
@bp.route("/projects/<int:project_id>")
@login_required
def project_detail(project_id):
    project = Project.query.get_or_404(project_id)

    # Progetto di tipo Blog → lista post
    if project.kind == "blog":
        posts = (
            BlogPost.query.filter_by(project_id=project.id)
            .order_by(BlogPost.created_at.desc())
            .all()
        )
        return render_template("blog_list.html", project=project, posts=posts)

    # Default: progetto Conti (ledger)
    b = compute_balance(project)
    txs = (
        Transaction.query.filter_by(project_id=project.id)
        .order_by(Transaction.id.desc())
        .all()
    )
    txs_view = [
        {
            "id": t.id,
            "lender": t.lender,
            "amount_fmt": format_eur(t.amount_cents),
            "note": t.note,
        }
        for t in txs
    ]
    ctx = {
        "project": project,
        "balance": {
            "ema_fmt": format_eur(b["ema"]),
            "lux_fmt": format_eur(b["lux"]),
            "saldo": b["saldo"],
            "saldo_fmt": format_eur(abs(b["saldo"])),
        },
        "txs": txs_view,
    }
    return render_template("project_detail.html", **ctx)


# -----------------------------------------------------------------------------
# Transazioni (Conti)
# -----------------------------------------------------------------------------
@bp.route("/projects/<int:project_id>/add", methods=["POST"])
@login_required
@roles_required("admin", "writer")
def add_tx(project_id):
    project = Project.query.get_or_404(project_id)
    lender = request.form.get("lender")
    amount = request.form.get("amount")
    note = (request.form.get("note") or "").strip()

    if lender not in EMALUX:
        flash(("err", "Scegli Ema o Lux"))
        return redirect(url_for("projects.project_detail", project_id=project.id))

    try:
        cents = parse_amount_to_cents(amount)
    except ValueError as e:
        flash(("err", str(e)))
        return redirect(url_for("projects.project_detail", project_id=project.id))

    db.session.add(
        Transaction(
            project_id=project.id,
            lender=lender,
            amount_cents=cents,
            note=note or None,
        )
    )
    db.session.commit()
    flash(("ok", "Transazione aggiunta"))
    return redirect(url_for("projects.project_detail", project_id=project.id))


# Aggiunta rapida: "Ema + 500" oppure "Lux 22,43"
@bp.route("/projects/<int:project_id>/quick", methods=["POST"])
@login_required
@roles_required("admin", "writer")
def quick_add(project_id):
    project = Project.query.get_or_404(project_id)
    line = request.form.get("line", "")

    m = LINE_RE.match(line)
    if not m:
        flash(
            (
                "err",
                "Formato riga non valido. Esempi: 'Ema + 500' • 'Lux 22,43'",
            )
        )
        return redirect(url_for("projects.project_detail", project_id=project.id))

    lender = m.group(1).capitalize()
    amount = m.group(2)

    try:
        cents = parse_amount_to_cents(amount)
    except ValueError as e:
        flash(("err", str(e)))
        return redirect(url_for("projects.project_detail", project_id=project.id))

    db.session.add(
        Transaction(project_id=project.id, lender=lender, amount_cents=cents)
    )
    db.session.commit()
    flash(("ok", "Transazione aggiunta"))
    return redirect(url_for("projects.project_detail", project_id=project.id))


@bp.route("/projects/<int:project_id>/tx/<int:tx_id>/delete", methods=["POST"])
@login_required
@roles_required("admin", "writer")
def delete_tx(project_id, tx_id):
    project = Project.query.get_or_404(project_id)
    tx = Transaction.query.filter_by(
        id=tx_id, project_id=project.id
    ).first_or_404()
    db.session.delete(tx)
    db.session.commit()
    flash(("ok", "Transazione eliminata"))
    return redirect(url_for("projects.project_detail", project_id=project.id))


@bp.route("/projects/<int:project_id>/tx/<int:tx_id>/edit", methods=["GET"])
@login_required
@roles_required("admin", "writer")
def edit_tx_form(project_id, tx_id):
    project = Project.query.get_or_404(project_id)
    tx = Transaction.query.filter_by(
        id=tx_id, project_id=project.id
    ).first_or_404()
    amount_prefill = format_eur(tx.amount_cents).replace(".", ",")
    ctx = {
        "project": project,
        "tx": {
            "id": tx.id,
            "lender": tx.lender,
            "amount_prefill": amount_prefill,
            "note": tx.note or "",
        },
    }
    return render_template("edit_tx.html", **ctx)


@bp.route("/projects/<int:project_id>/tx/<int:tx_id>/edit", methods=["POST"])
@login_required
@roles_required("admin", "writer")
def edit_tx(project_id, tx_id):
    project = Project.query.get_or_404(project_id)
    tx = Transaction.query.filter_by(
        id=tx_id, project_id=project.id
    ).first_or_404()

    lender = request.form.get("lender")
    amount = request.form.get("amount")
    note = (request.form.get("note") or "").strip()

    if lender not in EMALUX:
        flash(("err", "Scegli Ema o Lux"))
        return redirect(
            url_for(
                "projects.edit_tx_form",
                project_id=project.id,
                tx_id=tx.id,
            )
        )

    try:
        cents = parse_amount_to_cents(amount)
    except ValueError as e:
        flash(("err", str(e)))
        return redirect(
            url_for(
                "projects.edit_tx_form",
                project_id=project.id,
                tx_id=tx.id,
            )
        )

    tx.lender = lender
    tx.amount_cents = cents
    tx.note = note or None
    db.session.commit()
    flash(("ok", "Transazione aggiornata"))
    return redirect(url_for("projects.project_detail", project_id=project.id))


# -----------------------------------------------------------------------------
# BLOG
# -----------------------------------------------------------------------------
@bp.route("/projects/<int:project_id>/blog/new", methods=["GET", "POST"])
@login_required
@roles_required("admin", "writer")
def blog_new(project_id):
    project = Project.query.get_or_404(project_id)
    if project.kind != "blog":
        return redirect(url_for("projects.project_detail", project_id=project.id))

    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        content = (request.form.get("content") or "").strip()

        if not title or not content:
            flash(("err", "Titolo e contenuto sono obbligatori"))
            return redirect(url_for("projects.blog_new", project_id=project.id))

        base_slug = slugify(title)[:200] or "post"
        slug = base_slug
        n = 1
        # mantieni lo slug unico
        while BlogPost.query.filter_by(slug=slug).first():
            n += 1
            slug = f"{base_slug}-{n}"

        db.session.add(
            BlogPost(
                project_id=project.id,
                title=title,
                slug=slug,
                content=content,
            )
        )
        db.session.commit()
        flash(("ok", "Post creato"))
        return redirect(url_for("projects.project_detail", project_id=project.id))

    return render_template("blog_edit.html", project=project, post=None)


@bp.route(
    "/projects/<int:project_id>/blog/<int:post_id>/edit",
    methods=["GET", "POST"],
)
@login_required
@roles_required("admin", "writer")
def blog_edit(project_id, post_id):
    project = Project.query.get_or_404(project_id)
    post = BlogPost.query.filter_by(
        id=post_id, project_id=project.id
    ).first_or_404()

    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        content = (request.form.get("content") or "").strip()

        if not title or not content:
            flash(("err", "Titolo e contenuto sono obbligatori"))
            return redirect(
                url_for(
                    "projects.blog_edit",
                    project_id=project.id,
                    post_id=post.id,
                )
            )

        # se il titolo cambia, rigenera slug
        if title != post.title:
            base_slug = slugify(title)[:200] or "post"
            slug = base_slug
            n = 1
            while BlogPost.query.filter(
                BlogPost.slug == slug, BlogPost.id != post.id
            ).first():
                n += 1
                slug = f"{base_slug}-{n}"
            post.slug = slug

        post.title = title
        post.content = content
        db.session.commit()
        flash(("ok", "Post aggiornato"))
        return redirect(url_for("projects.project_detail", project_id=project.id))

    return render_template("blog_edit.html", project=project, post=post)


@bp.route(
    "/projects/<int:project_id>/blog/<int:post_id>/delete",
    methods=["POST"],
)
@login_required
@roles_required("admin", "writer")
def blog_delete(project_id, post_id):
    project = Project.query.get_or_404(project_id)
    post = BlogPost.query.filter_by(
        id=post_id, project_id=project.id
    ).first_or_404()
    db.session.delete(post)
    db.session.commit()
    flash(("ok", "Post eliminato"))
    return redirect(url_for("projects.project_detail", project_id=project.id))
