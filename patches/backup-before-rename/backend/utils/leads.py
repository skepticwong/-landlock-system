# backend/utils/leads.py
"""
Buyer leads, site visits and saved-search alerts (the "Zillow-style" flow).

A lead is a row in buyer_interests. Two fields matter:

  status       the privacy gate the original code used. The owner's phone
               number is shared only once it is 'contact_shared', which only
               the owner can set (by accepting the lead or confirming a visit).
  lead_status  the seller's pipeline: new, contacted, visit_booked, offer,
               sold, closed.

Notifications are in-app; SMS goes through utils.sms_service, which is a mock
(prints to the backend console) unless SMS_MODE says otherwise.
"""
import json
import threading
import time
from datetime import datetime, timedelta

from db import sqlite_db
from db.sqlite_db import db
from utils.notifications import create_notification
from utils.sms_service import send_sms
from utils import settings

LEAD_STATUSES = ("new", "contacted", "visit_booked", "offer", "sold", "closed")
LEAD_LABELS = {
    "new": "New",
    "contacted": "Contacted",
    "visit_booked": "Visit booked",
    "offer": "Offer",
    "sold": "Sold",
    "closed": "Closed",
}
# Statuses a lead can no longer leave automatically.
FINAL_STATUSES = ("sold", "closed")
MAX_VISIT_SLOTS = 3
REMINDER_WINDOW_HOURS = 24
LEADS_LINK = "/leads"


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def connect():
    conn = sqlite_db.get_db_connection()
    conn.row_factory = lambda cursor, row: {
        col[0]: row[idx] for idx, col in enumerate(cursor.description)
    }
    return conn


def get_user(user_id):
    rows = db.select("users", eq={"id": user_id}) if user_id else []
    return rows[0] if rows else None


def get_interest(interest_id):
    rows = db.select("buyer_interests", eq={"id": interest_id})
    return rows[0] if rows else None


def get_listing(listing_id):
    rows = db.select("land_listings", eq={"id": listing_id}) if listing_id else []
    return rows[0] if rows else None


def lead_status_of(interest):
    status = interest.get("lead_status")
    if status in LEAD_STATUSES:
        return status
    return {"contact_shared": "contacted", "rejected": "closed"}.get(interest.get("status"), "new")


def notify(user_id, type_, title, message, link=LEADS_LINK, sms=None):
    """In-app notification, plus an SMS (mock by default) when sms text is given."""
    if not user_id:
        return
    create_notification(user_id=user_id, type_=type_, title=title, message=message, link=link)
    if sms and settings.wants_sms(user_id, "leads"):
        user = get_user(user_id)
        if user and user.get("phone"):
            try:
                send_sms(user["phone"], sms)
            except Exception as exc:  # SMS must never break the request
                print(f"[SMS ERROR] {exc}")


def update_interest(interest_id, **fields):
    fields["updated_at"] = now_iso()
    fields["last_activity_at"] = fields["updated_at"]
    db.update("buyer_interests", fields, eq={"id": interest_id})
    return get_interest(interest_id)


def set_lead_status(interest, new_status, force=False):
    """Move a lead along the pipeline. Automatic moves (force=False) never
    leave sold/closed and never move a lead backwards."""
    current = lead_status_of(interest)
    if current == new_status:
        return interest
    if not force:
        if current in FINAL_STATUSES:
            return interest
        if LEAD_STATUSES.index(new_status) < LEAD_STATUSES.index(current) and new_status != "closed":
            return interest
    return update_interest(interest["id"], lead_status=new_status)


# ──────────────────────────────────────────────────────
# Site visits
# ──────────────────────────────────────────────────────

def parse_slot(value):
    """Accept '2026-12-05T10:00', '2026-12-05 10:00' or a full ISO string.
    Returns a normalised 'YYYY-MM-DDTHH:MM' string or None."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip().replace(" ", "T")
    if text.endswith("Z"):
        text = text[:-1]
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed.strftime("%Y-%m-%dT%H:%M")


def clean_slots(values, now=None):
    """Validate proposed visit times: 1 to 3 distinct times in the future.
    Returns (slots, error)."""
    if not isinstance(values, list):
        return None, "Propose between 1 and 3 visit times."
    now = now or datetime.now()
    slots = []
    for value in values:
        slot = parse_slot(value)
        if not slot:
            return None, f"'{value}' is not a valid date and time."
        if datetime.fromisoformat(slot) <= now:
            return None, "Visit times must be in the future."
        if slot not in slots:
            slots.append(slot)
    if not 1 <= len(slots) <= MAX_VISIT_SLOTS:
        return None, "Propose between 1 and 3 visit times."
    return sorted(slots), None


def visit_dict(row):
    try:
        slots = json.loads(row.get("proposed_slots") or "[]")
    except (TypeError, ValueError):
        slots = []
    return {
        "id": row["id"],
        "interest_id": row["interest_id"],
        "proposed_slots": slots,
        "confirmed_slot": row.get("confirmed_slot"),
        "status": row.get("status"),
        "buyer_note": row.get("buyer_note"),
        "seller_note": row.get("seller_note"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def visits_for(interest_id):
    rows = db.select("visit_requests", eq={"interest_id": interest_id}, order="created_at DESC")
    return [visit_dict(row) for row in rows]


def open_visit(interest_id):
    """The newest visit request that is still requested or confirmed."""
    for visit in visits_for(interest_id):
        if visit["status"] in ("requested", "confirmed"):
            return visit
    return None


def format_slot(slot):
    try:
        return datetime.fromisoformat(slot).strftime("%a %d %b, %H:%M")
    except (TypeError, ValueError):
        return slot or ""


def create_visit(interest, slots, note, created_by):
    """Replace any open request with a new one and tell the owner."""
    now = now_iso()
    conn = sqlite_db.get_db_connection()
    try:
        conn.execute(
            "UPDATE visit_requests SET status = 'cancelled', updated_at = ? "
            "WHERE interest_id = ? AND status IN ('requested', 'confirmed')",
            (now, interest["id"]),
        )
        conn.commit()
    finally:
        conn.close()
    visit = db.insert("visit_requests", {
        "interest_id": interest["id"],
        "proposed_slots": json.dumps(slots),
        "status": "requested",
        "buyer_note": (note or "").strip()[:500] or None,
        "created_by": created_by,
        "created_at": now,
        "updated_at": now,
    })
    update_interest(interest["id"], wants_visit=1)
    listing = get_listing(interest["listing_id"]) or {}
    buyer = get_user(interest["buyer_id"]) or {}
    title = listing.get("title") or "your listing"
    options = ", ".join(format_slot(s) for s in slots)
    notify(
        interest["seller_id"], "visit", "Site visit requested",
        f"{interest.get('contact_name') or buyer.get('full_name') or 'A buyer'} would like to visit "
        f"{title}. Suggested times: {options}.",
        sms=f"LandLock: a buyer wants to visit {title}. Open LandLock to pick a time.",
    )
    return visit_dict(visit)


def send_due_visit_reminders(now=None, window_hours=REMINDER_WINDOW_HOURS):
    """Remind buyer and owner about confirmed visits starting within the next
    window_hours. Each visit is reminded once. Returns how many were sent."""
    now = now or datetime.now()
    horizon = (now + timedelta(hours=window_hours)).strftime("%Y-%m-%dT%H:%M")
    start = now.strftime("%Y-%m-%dT%H:%M")
    conn = connect()
    try:
        due = conn.execute(
            """
            SELECT v.id, v.confirmed_slot, i.id AS interest_id, i.buyer_id, i.seller_id,
                   l.title, l.plot_id
            FROM visit_requests v
            JOIN buyer_interests i ON i.id = v.interest_id
            LEFT JOIN land_listings l ON l.id = i.listing_id
            WHERE v.status = 'confirmed' AND v.reminder_sent_at IS NULL
              AND v.confirmed_slot > ? AND v.confirmed_slot <= ?
            """,
            (start, horizon),
        ).fetchall()
        for row in due:
            conn.execute(
                "UPDATE visit_requests SET reminder_sent_at = ? WHERE id = ?",
                (now.isoformat(timespec="seconds"), row["id"]),
            )
        conn.commit()
    finally:
        conn.close()
    for row in due:
        when = format_slot(row["confirmed_slot"])
        title = row.get("title") or "the plot"
        for user_id, link in ((row["buyer_id"], f"/plots/{row.get('plot_id')}"), (row["seller_id"], LEADS_LINK)):
            notify(
                user_id, "visit", "Site visit reminder",
                f"Reminder: site visit for {title} on {when}.",
                link=link,
                sms=f"LandLock reminder: site visit for {title} on {when}.",
            )
    return len(due)


_jobs_lock = threading.Lock()
_jobs_last_run = 0.0
JOBS_INTERVAL_SECONDS = 60


def run_periodic_jobs(force=False):
    """There is no scheduler, so cheap housekeeping runs at most once a
    minute when someone loads notifications or the leads inbox."""
    global _jobs_last_run
    if not force and time.monotonic() - _jobs_last_run < JOBS_INTERVAL_SECONDS:
        return 0
    if not _jobs_lock.acquire(blocking=False):
        return 0
    try:
        _jobs_last_run = time.monotonic()
        return send_due_visit_reminders()
    except Exception as exc:
        print(f"[LEADS JOBS ERROR] {exc}")
        return 0
    finally:
        _jobs_lock.release()


# ──────────────────────────────────────────────────────
# Sales linked to leads
# ──────────────────────────────────────────────────────

def on_sale_started(interest_id, transaction_id):
    interest = get_interest(interest_id)
    if not interest:
        return
    update_interest(interest_id, transaction_id=transaction_id)
    set_lead_status(get_interest(interest_id), "offer")


def on_sale_completed(tx):
    """The linked lead becomes Sold. Every other open lead on the same plot is
    closed and those buyers are told the plot is no longer available."""
    interest_id = tx.get("interest_id")
    if interest_id:
        interest = get_interest(interest_id)
        if interest:
            set_lead_status(interest, "sold", force=True)
    conn = connect()
    try:
        others = conn.execute(
            """
            SELECT i.* FROM buyer_interests i
            JOIN land_listings l ON l.id = i.listing_id
            WHERE l.plot_id = ? AND i.id != ? AND COALESCE(i.lead_status, 'new') NOT IN ('sold', 'closed')
            """,
            (tx.get("plot_id"), interest_id or -1),
        ).fetchall()
    finally:
        conn.close()
    for other in others:
        set_lead_status(other, "closed", force=True)
        listing = get_listing(other["listing_id"]) or {}
        notify(
            other["buyer_id"], "interest", "Plot no longer available",
            f"{listing.get('title') or 'A plot you enquired about'} has been sold.",
            link="/saved",
        )


def on_sale_rejected(tx):
    """A rejected sale sends its lead back from Offer to Contacted."""
    interest_id = tx.get("interest_id")
    interest = get_interest(interest_id) if interest_id else None
    if interest and lead_status_of(interest) == "offer":
        set_lead_status(interest, "contacted", force=True)


# ──────────────────────────────────────────────────────
# Saved searches
# ──────────────────────────────────────────────────────

FILTER_KEYS = ("query", "listing_type", "district", "min_price", "max_price", "min_area_m2", "max_area_m2")


def _num(value):
    if value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"'{value}' is not a number")
    if number < 0:
        raise ValueError("Numbers in a search can't be negative")
    return number


def normalize_filters(raw):
    """Clean a filters dict from the client. Raises ValueError."""
    raw = raw or {}
    if not isinstance(raw, dict):
        raise ValueError("filters must be an object")
    listing_type = (raw.get("listing_type") or "all").strip().lower()
    if listing_type not in ("all", "sale", "lease"):
        raise ValueError("listing_type must be all, sale or lease")
    filters = {
        "query": (raw.get("query") or "").strip()[:100],
        "listing_type": listing_type,
        "district": (raw.get("district") or "").strip()[:80],
        "min_price": _num(raw.get("min_price")),
        "max_price": _num(raw.get("max_price")),
        "min_area_m2": _num(raw.get("min_area_m2")),
        "max_area_m2": _num(raw.get("max_area_m2")),
    }
    if filters["min_price"] is not None and filters["max_price"] is not None \
            and filters["min_price"] > filters["max_price"]:
        raise ValueError("Minimum price is higher than maximum price")
    return filters


def describe_filters(filters):
    parts = []
    if filters.get("listing_type") == "sale":
        parts.append("For sale")
    elif filters.get("listing_type") == "lease":
        parts.append("For lease")
    if filters.get("district"):
        parts.append(filters["district"])
    if filters.get("query"):
        parts.append(f"“{filters['query']}”")
    lo, hi = filters.get("min_price"), filters.get("max_price")
    if lo is not None and hi is not None:
        parts.append(f"MK {lo:,.0f} to {hi:,.0f}")
    elif lo is not None:
        parts.append(f"from MK {lo:,.0f}")
    elif hi is not None:
        parts.append(f"up to MK {hi:,.0f}")
    return " · ".join(parts) or "All listings"


_LISTING_SELECT = """
    SELECT l.id AS listing_id, l.plot_id, l.title, l.asking_price, l.listing_type, l.location,
           l.status AS listing_status, l.created_at AS listing_created_at, l.user_id AS owner_id,
           p.district, p.traditional_authority, p.village, p.points, p.area,
           p.estimated_size, p.size_unit, p.status AS plot_status, p.plot_type, p.is_protected
    FROM land_listings l
    JOIN plots p ON p.id = l.plot_id
"""


def _is_on_market(row):
    from routes.marketplace import LISTABLE_PLOT_STATUSES
    from utils.plot_protection import is_plot_protected
    return (
        row.get("listing_status") == "active"
        and row.get("plot_status") in LISTABLE_PLOT_STATUSES
        and not is_plot_protected(row)
    )


def listing_matches(filters, row):
    from utils.geo import plot_area_m2
    if not _is_on_market(row):
        return False
    listing_type = filters.get("listing_type") or "all"
    row_type = row.get("listing_type")
    if listing_type == "sale" and row_type != "sale":
        return False
    if listing_type == "lease" and row_type not in ("lease", "rent"):
        return False
    district = (filters.get("district") or "").lower()
    if district and district != (row.get("district") or "").lower():
        return False
    query = (filters.get("query") or "").lower()
    if query:
        haystack = " ".join(str(row.get(k) or "") for k in
                            ("title", "location", "district", "village", "traditional_authority")).lower()
        if query not in haystack:
            return False
    price = row.get("asking_price")
    if filters.get("min_price") is not None and (price is None or price < filters["min_price"]):
        return False
    if filters.get("max_price") is not None and (price is None or price > filters["max_price"]):
        return False
    if filters.get("min_area_m2") is not None or filters.get("max_area_m2") is not None:
        area = plot_area_m2(row)
        if not area:
            return False
        if filters.get("min_area_m2") is not None and area < filters["min_area_m2"]:
            return False
        if filters.get("max_area_m2") is not None and area > filters["max_area_m2"]:
            return False
    return True


def load_filters(search):
    try:
        return normalize_filters(json.loads(search.get("filters") or "{}"))
    except (TypeError, ValueError):
        return normalize_filters({})


def matching_listings(filters, user_id=None):
    conn = connect()
    try:
        rows = conn.execute(
            _LISTING_SELECT + " WHERE l.status = 'active' ORDER BY l.created_at DESC"
        ).fetchall()
    finally:
        conn.close()
    return [r for r in rows if listing_matches(filters, r) and r.get("owner_id") != user_id]


def _listing_row(listing_id):
    conn = connect()
    try:
        return conn.execute(_LISTING_SELECT + " WHERE l.id = ?", (listing_id,)).fetchone()
    finally:
        conn.close()


def _record_alert(search_id, listing_id, kind, price):
    """True when this alert has not been sent before."""
    conn = sqlite_db.get_db_connection()
    try:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO saved_search_alerts (search_id, listing_id, kind, price, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (search_id, listing_id, kind, price if price is not None else 0, now_iso()),
        )
        conn.commit()
        return cursor.rowcount == 1
    finally:
        conn.close()


def _alert_searches(row, kind, old_price=None):
    """Send alerts for one listing to every saved search it matches.
    One message per user even if several of their searches match."""
    if not row:
        return 0
    searches = db.select("saved_searches", order="id ASC")
    notified_users = set()
    sent = 0
    price_text = f"MK {row['asking_price']:,.0f}" if row.get("asking_price") is not None else "Price on request"
    link = f"/plots/{row['plot_id']}"
    for search in searches:
        if search["user_id"] == row.get("owner_id"):
            continue
        if not (search.get("alert_in_app") or search.get("alert_sms")):
            continue
        if not listing_matches(load_filters(search), row):
            continue
        if not _record_alert(search["id"], row["listing_id"], kind, row.get("asking_price")):
            continue
        sent += 1
        if search["user_id"] in notified_users:
            continue
        notified_users.add(search["user_id"])
        if kind == "price_drop":
            title = "Price drop on a saved search"
            message = (f"{row.get('title') or 'A plot'} dropped from MK {old_price:,.0f} to {price_text} "
                       f"(matches “{search['name']}”).")
            sms = f"LandLock: price drop on {row.get('title') or 'a plot'}, now {price_text}."
        else:
            title = "New listing for your saved search"
            message = f"{row.get('title') or 'A new plot'}, {price_text}, matches “{search['name']}”."
            sms = f"LandLock: new listing matches '{search['name']}': {row.get('title') or 'a plot'}, {price_text}."
        if search.get("alert_in_app"):
            create_notification(user_id=search["user_id"], type_="search_alert",
                                title=title, message=message, link=link)
        if search.get("alert_sms") and settings.wants_sms(search["user_id"], "price_alerts"):
            user = get_user(search["user_id"])
            if user and user.get("phone"):
                try:
                    send_sms(user["phone"], sms)
                except Exception as exc:
                    print(f"[SMS ERROR] {exc}")
    return sent


def alert_new_listing(listing_id):
    try:
        return _alert_searches(_listing_row(listing_id), "new")
    except Exception as exc:  # alerts must never break listing creation
        print(f"[SEARCH ALERT ERROR] {exc}")
        return 0


def alert_price_drop(listing_id, old_price):
    try:
        return _alert_searches(_listing_row(listing_id), "price_drop", old_price=old_price)
    except Exception as exc:
        print(f"[SEARCH ALERT ERROR] {exc}")
        return 0
