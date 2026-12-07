"""Fictional demo data. No real people, projects or companies."""
import json
from datetime import datetime, timedelta, timezone

from . import config
from .ai import extract_with_rules
from .scoring import cashback_estimate, score_lead

PROJECTS = [
    ("Harbourview Residences", "Southport", "Example Developments (fictional)", "Frame up", "mid 2027"),
    ("Parkline Townhomes", "Coomera", "Sample Homes Group (fictional)", "Slab poured", "late 2027"),
]

ENQUIRIES = [
    ("Sarah Mitchell", "sarah.mitchell@example.com", "0412345678", 650000,
     "Hi, we're first home buyers looking for a 2 bedroom apartment in Southport, budget "
     "around $650k. We're pre-approved with our bank and want to buy within the next 2 months.",
     "facebook", 2),
    ("James Wong", "james.wong@example.com", "0423456789", 550000,
     "Looking for an investment property with good rental yield, Coomera or Helensvale, "
     "around $550k. Talking to my broker about finance. Probably in 9 months.",
     "website", 5),
    ("Margaret O'Brien", "margaret.obrien@example.com", "", None,
     "We're downsizing from our family home and like the idea of something new near Brisbane. "
     "Just looking for now, no rush.", "referral", 26),
    ("Daniel Kumar", "daniel.kumar@example.com", "0434567890", 900000,
     "Cash buyer. Need a 3 bed townhouse in Robina ASAP, up to $900k.", "google", 1),
    ("Emily Chen", "emily.chen@example.com", "", 700000,
     "What cashback would I get on a new apartment?", "website", 50),
]

# Buyers who already reserved in a project: (name, email, finance message, project index)
RESERVED = [
    ("Liam Turner", "liam.turner@example.com", "We are pre-approved.", 0),
    ("Aisha Rahman", "aisha.rahman@example.com", "Talking to my broker about the loan.", 0),
    ("Chloe Martin", "chloe.martin@example.com", "First home for us.", 1),
    ("Ben Foster", "ben.foster@example.com", "Cash buyer.", 1),
]


def _insert_lead(conn, created, name, email, phone, price, message, source, extra=None, owner_index=0):
    first = name.split()[0]
    fields = extract_with_rules(first, message, price)
    score, points, reasons = score_lead(fields)
    values = {
        "created_at": created.isoformat(timespec="seconds"),
        "full_name": name, "email": email, "phone": "+61" + phone[1:] if phone else "",
        "price_entered": price,
        "cashback_estimate": cashback_estimate(price, config.COMMISSION_RATE, config.CASHBACK_SHARE),
        "message": message, "source": source,
        "buyer_type": fields["buyer_type"], "budget_aud": fields["budget_aud"],
        "suburbs": json.dumps(fields["suburbs"]), "timeline_months": fields["timeline_months"],
        "finance_status": fields["finance_status"], "bedrooms": fields["bedrooms"],
        "summary": fields["summary"], "follow_up_draft": fields["follow_up_draft"],
        "score": score, "score_points": points, "score_reasons": json.dumps(reasons),
        "extracted_by": "demo seed", "status": "new",
        "assigned_to": config.SALES_TEAM[owner_index % len(config.SALES_TEAM)] if config.SALES_TEAM else "Sales team",
    }
    if score == "hot":
        values["alerted_at"] = (created + timedelta(seconds=3)).isoformat(timespec="seconds")
        values["seconds_to_alert"] = 2.8
    if extra:
        values.update(extra)
    cols = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    conn.execute(f"INSERT INTO leads ({cols}) VALUES ({marks})", tuple(values.values()))


def seed(conn):
    if conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]:
        return False
    for p in PROJECTS:
        conn.execute(
            "INSERT INTO projects (name, suburb, developer, stage, expected_completion) VALUES (?, ?, ?, ?, ?)", p)
    project_ids = [r[0] for r in conn.execute("SELECT id FROM projects ORDER BY id")]
    now = datetime.now(timezone.utc)

    for name, email, msg, idx in RESERVED:
        _insert_lead(conn, now - timedelta(days=200), name, email, "", None, msg, "website",
                     {"status": "reserved", "project_id": project_ids[idx]})
    for i, (name, email, phone, price, msg, source, hours_ago) in enumerate(ENQUIRIES):
        _insert_lead(conn, now - timedelta(hours=hours_ago), name, email, phone, price, msg, source,
                     owner_index=i)
    conn.commit()
    return True


def reset(conn):
    for table in ("update_messages", "project_updates", "outbox", "activity_log", "leads", "projects"):
        conn.execute(f"DELETE FROM {table}")
    conn.execute("DELETE FROM sqlite_sequence")
    conn.commit()
    seed(conn)
