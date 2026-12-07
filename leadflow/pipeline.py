"""The lead workflow: what happens, in order, when a buyer submits an enquiry."""
import json
import re
import time

from . import ai, config
from .db import log_activity, now_iso
from .notify import send_email
from .scoring import cashback_estimate, score_lead

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class InvalidEnquiry(ValueError):
    pass


def clean_enquiry(form):
    """Step 1: tidy and check the raw form."""
    name = " ".join((form.get("full_name") or "").split())
    email = (form.get("email") or "").strip().lower()
    phone = re.sub(r"[^\d+]", "", form.get("phone") or "")
    if phone.startswith("04") and len(phone) == 10:  # Australian mobile to +61 format
        phone = "+61" + phone[1:]
    message = (form.get("message") or "").strip()[:3000]
    price_raw = re.sub(r"[^\d]", "", str(form.get("price") or ""))
    price = int(price_raw) if price_raw else None

    errors = []
    if len(name) < 2:
        errors.append("Please enter your name.")
    if not EMAIL_RE.match(email):
        errors.append("Please enter a valid email address.")
    if price is not None and not 50_000 <= price <= 50_000_000:
        errors.append("Please enter a property price between $50,000 and $50,000,000.")
    if errors:
        raise InvalidEnquiry(" ".join(errors))
    return {"full_name": name, "email": email, "phone": phone, "message": message,
            "price": price, "source": (form.get("source") or "website")[:40]}


def _next_salesperson(conn):
    count = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
    team = config.SALES_TEAM or ["Sales team"]
    return team[count % len(team)]


def process_enquiry(conn, form):
    started = time.monotonic()
    data = clean_enquiry(form)
    first_name = data["full_name"].split()[0]
    estimate = cashback_estimate(data["price"], config.COMMISSION_RATE, config.CASHBACK_SHARE)

    # Step 2: de-duplicate. A returning buyer updates their existing lead.
    existing = conn.execute("SELECT * FROM leads WHERE email = ?", (data["email"],)).fetchone()
    message_for_ai = data["message"]
    if existing:
        message_for_ai = ((existing["message"] or "") + "\n\nNew enquiry: " + data["message"]).strip()

    # Step 3: instant acknowledgement, before any AI work, so nobody waits.
    ack = (
        f"Hi {first_name},\n\nThanks for your enquiry, we've received it. "
        + (f"Based on the price you entered, your estimated cashback is ${estimate:,}. " if estimate else "")
        + "A property specialist will be in touch soon.\n\nKind regards,\nThe team"
    )
    send_email(conn, data["email"], "We've received your enquiry", ack, "acknowledgement")

    # Step 4: AI extraction (with validation, retry and rule-based fallback).
    ai_started = time.monotonic()
    fields, method, detail = ai.extract(first_name, message_for_ai, data["price"])
    log_activity(conn, "extraction", method == "ai", None,
                 int((time.monotonic() - ai_started) * 1000), detail)

    # Step 5: score with rules, not with the AI.
    score, points, reasons = score_lead(fields)
    status = "needs_review" if method != "ai" and config.ai_enabled() else "new"

    # Step 6: save.
    values = {
        "full_name": data["full_name"], "email": data["email"], "phone": data["phone"],
        "price_entered": data["price"], "cashback_estimate": estimate,
        "message": message_for_ai, "source": data["source"],
        "buyer_type": fields["buyer_type"], "budget_aud": fields["budget_aud"],
        "suburbs": json.dumps(fields["suburbs"]), "timeline_months": fields["timeline_months"],
        "finance_status": fields["finance_status"], "bedrooms": fields["bedrooms"],
        "summary": fields["summary"], "follow_up_draft": fields["follow_up_draft"],
        "score": score, "score_points": points, "score_reasons": json.dumps(reasons),
        "extracted_by": method,
    }
    if existing:
        lead_id = existing["id"]
        sets = ", ".join(f"{k} = ?" for k in values)
        conn.execute(f"UPDATE leads SET {sets}, status = ? WHERE id = ?",
                     (*values.values(), status, lead_id))
        log_activity(conn, "duplicate merged", True, lead_id, None,
                     f"Returning buyer {data['email']}: merged into lead #{lead_id}")
    else:
        values.update({"created_at": now_iso(), "status": status,
                       "assigned_to": _next_salesperson(conn)})
        cols = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        cur = conn.execute(f"INSERT INTO leads ({cols}) VALUES ({marks})", tuple(values.values()))
        lead_id = cur.lastrowid
    conn.commit()

    # Step 7: route. Hot leads alert sales immediately.
    lead = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    if score == "hot":
        seconds = round(time.monotonic() - started, 1)
        alert = (
            f"HOT LEAD: {lead['full_name']} ({lead['email']}, {lead['phone'] or 'no phone'})\n\n"
            f"{lead['summary']}\n\nWhy it's hot:\n- " + "\n- ".join(reasons)
            + f"\n\nAssigned to: {lead['assigned_to']}\n"
            f"Alerted {seconds} seconds after the enquiry arrived.\n\n"
            f"Their message:\n{data['message']}"
        )
        send_email(conn, config.SALES_EMAIL or "sales-team@example.com",
                   f"Hot lead: {lead['full_name']}", alert, "hot lead alert")
        conn.execute("UPDATE leads SET alerted_at = ?, seconds_to_alert = ? WHERE id = ?",
                     (now_iso(), seconds, lead_id))
        conn.commit()

    log_activity(conn, "enquiry processed", True, lead_id,
                 int((time.monotonic() - started) * 1000),
                 f"{data['full_name']}: scored {score} ({points} pts) via {method}")
    return lead_id, score, estimate
