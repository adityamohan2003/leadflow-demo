"""LeadFlow demo: AI lead qualification and construction updates for an off-the-plan agency."""
import secrets
from datetime import datetime, timezone
from functools import wraps

from flask import (Flask, abort, flash, redirect, render_template, request, session,
                   url_for)

from . import ai, config
from .db import close_db, connect, get_db, init_db, lead_to_dict, log_activity, now_iso
from .notify import send_email
from .pipeline import InvalidEnquiry, process_enquiry
from .seed import reset, seed

STAGES = ["Site preparation", "Slab poured", "Frame up", "Lock-up", "Fit-out", "Practical completion"]


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=config.SECRET_KEY)
    if test_config:
        app.config.update(test_config)

    with app.app_context():
        conn = connect()
        init_db(conn)
        seed(conn)
        conn.close()
    app.teardown_appcontext(close_db)

    # ------------------------------------------------------------------ helpers
    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("logged_in"):
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)
        return wrapped

    @app.before_request
    def csrf_protect():
        if request.method == "POST" and request.endpoint not in ("enquire", "login"):
            token = session.get("csrf")
            if not token or token != request.form.get("csrf"):
                abort(400, "Form expired, please go back and try again.")

    @app.context_processor
    def inject_globals():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return {
            "csrf": session["csrf"],
            "ai_on": config.ai_enabled(),
            "smtp_on": config.smtp_enabled(),
            "model": config.GEMINI_MODEL,
            "commission_rate": config.COMMISSION_RATE,
            "cashback_share": config.CASHBACK_SHARE,
        }

    @app.template_filter("money")
    def money(value):
        return f"${value:,.0f}" if value else "—"

    @app.template_filter("ago")
    def ago(value):
        try:
            then = datetime.fromisoformat(value)
        except (TypeError, ValueError):
            return value or ""
        secs = int((datetime.now(timezone.utc) - then).total_seconds())
        if secs < 60:
            return "just now"
        if secs < 3600:
            return f"{secs // 60} min ago"
        if secs < 86400:
            return f"{secs // 3600} h ago"
        days = secs // 86400
        return "1 day ago" if days == 1 else f"{days} days ago"

    @app.template_filter("label")
    def label(value):
        return (value or "unknown").replace("_", " ")

    # ------------------------------------------------------------------ public
    @app.get("/")
    def index():
        return render_template("enquiry.html", form={})

    @app.post("/enquire")
    def enquire():
        conn = get_db()
        try:
            lead_id, score, estimate = process_enquiry(conn, request.form)
        except InvalidEnquiry as exc:
            return render_template("enquiry.html", form=request.form, error=str(exc)), 400
        first = (request.form.get("full_name") or "").split()[0]
        return render_template("thanks.html", first_name=first, estimate=estimate)

    @app.get("/health")
    def health():
        return {"ok": True, "ai": config.ai_enabled(), "email": config.smtp_enabled()}

    # ------------------------------------------------------------------ auth
    @app.route("/login", methods=["GET", "POST"])
    def login():
        error = None
        if request.method == "POST":
            if secrets.compare_digest(request.form.get("password", ""), config.DASHBOARD_PASSWORD):
                session["logged_in"] = True
                nxt = request.args.get("next") or url_for("dashboard")
                return redirect(nxt if nxt.startswith("/") else url_for("dashboard"))
            error = "Wrong password."
        return render_template("login.html", error=error)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    # ------------------------------------------------------------------ sales dashboard
    @app.get("/dashboard")
    @login_required
    def dashboard():
        conn = get_db()
        score_filter = request.args.get("score")
        query = "SELECT * FROM leads WHERE status != 'reserved'"
        params = []
        if score_filter in ("hot", "warm", "cold"):
            query += " AND score = ?"
            params.append(score_filter)
        query += (" ORDER BY CASE score WHEN 'hot' THEN 0 WHEN 'warm' THEN 1 ELSE 2 END,"
                  " created_at DESC")
        leads = [lead_to_dict(r) for r in conn.execute(query, params)]
        stats = conn.execute(
            "SELECT COUNT(*) AS total,"
            " SUM(score = 'hot') AS hot, SUM(score = 'warm') AS warm, SUM(score = 'cold') AS cold,"
            " SUM(status = 'needs_review') AS review,"
            " ROUND(AVG(seconds_to_alert), 1) AS avg_alert"
            " FROM leads WHERE status != 'reserved'").fetchone()
        return render_template("dashboard.html", leads=leads, stats=stats, score_filter=score_filter)

    @app.get("/leads/<int:lead_id>")
    @login_required
    def lead_detail(lead_id):
        conn = get_db()
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        if not row:
            abort(404)
        projects = conn.execute("SELECT * FROM projects ORDER BY name").fetchall()
        sent = conn.execute(
            "SELECT * FROM outbox WHERE to_email = ? ORDER BY id DESC", (row["email"],)).fetchall()
        return render_template("lead.html", lead=lead_to_dict(row), projects=projects, sent=sent)

    @app.post("/leads/<int:lead_id>/approve")
    @login_required
    def approve_follow_up(lead_id):
        conn = get_db()
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        if not row:
            abort(404)
        body = (request.form.get("body") or "").strip()
        if not body:
            flash("The message is empty.", "error")
            return redirect(url_for("lead_detail", lead_id=lead_id))
        status, detail = send_email(conn, row["email"], "Following up on your property enquiry",
                                    body, "approved follow-up")
        conn.execute("UPDATE leads SET follow_up_draft = ?, status = 'follow_up_sent' WHERE id = ?",
                     (body, lead_id))
        conn.commit()
        log_activity(conn, "follow-up approved", status != "failed", lead_id, None,
                     f"Approved by a person and {status}: {detail}")
        flash(f"Follow-up approved ({status}). {detail}", "ok" if status != "failed" else "error")
        return redirect(url_for("lead_detail", lead_id=lead_id))

    @app.post("/leads/<int:lead_id>/reserve")
    @login_required
    def reserve(lead_id):
        conn = get_db()
        project_id = request.form.get("project_id", type=int)
        if not conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():
            abort(400)
        conn.execute("UPDATE leads SET status = 'reserved', project_id = ? WHERE id = ?",
                     (project_id, lead_id))
        conn.commit()
        log_activity(conn, "reserved", True, lead_id, None, f"Buyer reserved in project #{project_id}")
        flash("Marked as reserved. This buyer will now get construction updates for that project.", "ok")
        return redirect(url_for("project_detail", project_id=project_id))

    # ------------------------------------------------------------------ construction updates
    @app.get("/projects")
    @login_required
    def projects():
        conn = get_db()
        rows = conn.execute(
            "SELECT p.*, COUNT(l.id) AS buyers FROM projects p "
            "LEFT JOIN leads l ON l.project_id = p.id AND l.status = 'reserved' "
            "GROUP BY p.id ORDER BY p.name").fetchall()
        return render_template("projects.html", projects=rows)

    @app.get("/projects/<int:project_id>")
    @login_required
    def project_detail(project_id):
        conn = get_db()
        project = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not project:
            abort(404)
        buyers = conn.execute(
            "SELECT * FROM leads WHERE project_id = ? AND status = 'reserved' ORDER BY full_name",
            (project_id,)).fetchall()
        updates = conn.execute(
            "SELECT u.*, SUM(m.status = 'sent') AS sent, COUNT(m.id) AS total "
            "FROM project_updates u LEFT JOIN update_messages m ON m.update_id = u.id "
            "WHERE u.project_id = ? GROUP BY u.id ORDER BY u.id DESC", (project_id,)).fetchall()
        return render_template("project.html", project=project, buyers=buyers,
                               updates=updates, stages=STAGES)

    @app.post("/projects/<int:project_id>/updates")
    @login_required
    def create_update(project_id):
        conn = get_db()
        project = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not project:
            abort(404)
        stage = request.form.get("stage")
        notes = (request.form.get("notes") or "").strip()[:2000]
        if stage not in STAGES or not notes:
            flash("Choose a stage and add a short site note.", "error")
            return redirect(url_for("project_detail", project_id=project_id))
        buyers = conn.execute(
            "SELECT * FROM leads WHERE project_id = ? AND status = 'reserved'", (project_id,)).fetchall()
        cur = conn.execute(
            "INSERT INTO project_updates (project_id, created_at, stage, notes) VALUES (?, ?, ?, ?)",
            (project_id, now_iso(), stage, notes))
        update_id = cur.lastrowid
        for buyer in buyers:
            body, method = ai.draft_project_update(project, stage, notes, buyer)
            conn.execute(
                "INSERT INTO update_messages (update_id, lead_id, subject, body) VALUES (?, ?, ?, ?)",
                (update_id, buyer["id"], f"{project['name']}: construction update ({stage})", body))
            log_activity(conn, "update drafted", method == "ai", buyer["id"], None,
                         f"{project['name']} / {stage} via {method}")
        conn.execute("UPDATE projects SET stage = ? WHERE id = ?", (stage, project_id))
        conn.commit()
        return redirect(url_for("review_update", update_id=update_id))

    @app.get("/updates/<int:update_id>")
    @login_required
    def review_update(update_id):
        conn = get_db()
        update = conn.execute(
            "SELECT u.*, p.name AS project_name, p.suburb FROM project_updates u "
            "JOIN projects p ON p.id = u.project_id WHERE u.id = ?", (update_id,)).fetchone()
        if not update:
            abort(404)
        messages = conn.execute(
            "SELECT m.*, l.full_name, l.email, l.finance_status FROM update_messages m "
            "JOIN leads l ON l.id = m.lead_id WHERE m.update_id = ? ORDER BY l.full_name",
            (update_id,)).fetchall()
        return render_template("update_review.html", update=update, messages=messages)

    @app.post("/updates/<int:update_id>/send")
    @login_required
    def send_update(update_id):
        conn = get_db()
        messages = conn.execute(
            "SELECT m.*, l.email FROM update_messages m JOIN leads l ON l.id = m.lead_id "
            "WHERE m.update_id = ? AND m.status = 'draft'", (update_id,)).fetchall()
        counts = {"sent": 0, "preview": 0, "failed": 0}
        for m in messages:
            if request.form.get(f"include_{m['id']}") != "on":
                continue
            body = (request.form.get(f"body_{m['id']}") or m["body"]).strip()
            status, _ = send_email(conn, m["email"], m["subject"], body, "construction update")
            counts[status] += 1
            conn.execute("UPDATE update_messages SET body = ?, status = 'sent' WHERE id = ?",
                         (body, m["id"]))
        conn.commit()
        log_activity(conn, "updates approved", counts["failed"] == 0, None, None,
                     f"Update #{update_id}: {counts}")
        flash(f"Approved {sum(counts.values())} update(s): {counts['sent']} sent, "
              f"{counts['preview']} preview only, {counts['failed']} failed.", "ok")
        return redirect(url_for("review_update", update_id=update_id))

    # ------------------------------------------------------------------ transparency
    @app.get("/outbox")
    @login_required
    def outbox():
        rows = get_db().execute("SELECT * FROM outbox ORDER BY id DESC LIMIT 100").fetchall()
        return render_template("outbox.html", emails=rows)

    @app.get("/activity")
    @login_required
    def activity():
        rows = get_db().execute("SELECT * FROM activity_log ORDER BY id DESC LIMIT 200").fetchall()
        return render_template("activity.html", rows=rows)

    @app.post("/reset-demo")
    @login_required
    def reset_demo():
        reset(get_db())
        flash("Demo data reset.", "ok")
        return redirect(url_for("dashboard"))

    return app
