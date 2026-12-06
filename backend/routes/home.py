# backend/routes/home.py
"""
Home dashboard for everyday users: one call that says what needs them,
what changed lately, and how their plots, listings and rentals are doing.

  GET /api/home
    {
      "me": {...},
      "needs_you": [{kind, title, text, href, cta, at}],   newest first, most urgent kinds first
      "updates":   [{id, type, title, message, link, is_read, created_at}],  recent notifications
      "counts":    {plots, plots_pending, listings_live, enquiries_open, offers_open, saved, rentals, helping},
      "listings":  [{id, plot_id, title, asking_price, listing_type, enquiries, new_enquiries, offers, under_offer, saved_by}],
      "plots":     [{id, name, status, district}],
      "rentals":   [{lease_id, label, building, status, monthly_rent, hold_until}],
      "searches":  [{id, name, new_matches}],
      "fresh":     [{id, plot_id, title, asking_price, listing_type, location, cover}],  newest on the marketplace
      "work":      {helping, orgs}
    }
"""
from datetime import datetime, timedelta

from flask import Blueprint, jsonify

from db import sqlite_db
from utils import access as A
from utils import offers as O
from utils.security import token_required

home_bp = Blueprint("home", __name__)

APPROVED = ("approve", "approved", "verified")
URGENCY = {"repair_urgent": -1, "sale": 0, "offer": 1, "lease": 2, "enquiry": 3, "visit": 4, "application": 5, "invite": 6,
           "rating": 7, "identity": 8}


def _rows(sql, params=()):
    conn = sqlite_db.get_db_connection()
    conn.row_factory = lambda cursor, row: {c[0]: row[i] for i, c in enumerate(cursor.description)}
    try:
        return conn.execute(sql, params).fetchall()
    except Exception:  # an older database without one of the newer tables
        return []
    finally:
        conn.close()


def _one(sql, params=()):
    found = _rows(sql, params)
    return found[0] if found else {}


def _money(v):
    return f"MK {float(v):,.0f}" if v else "Price on request"


def _plot_name(row):
    return row.get("plot_name") or f"Plot MLW-{row.get('plot_id') or row.get('id')}"


def _needs_you(user):
    uid = user.id
    items = []

    # Sales waiting on my approval (buyer, witness or chief)
    for t in _rows("SELECT t.*, p.plot_name FROM transactions t LEFT JOIN plots p ON p.id = t.plot_id "
                   "WHERE t.status NOT IN ('completed', 'cancelled', 'rejected') AND "
                   "((t.buyer_id = ? AND t.buyer_approval_status = 'pending') OR "
                   "(t.witness_id = ? AND t.witness_approval_status = 'pending'))", (uid, uid)):
        as_buyer = t["buyer_id"] == uid
        items.append({"kind": "sale", "title": f"Approve the sale of {_plot_name(t)}",
                      "text": f"{'You are the buyer' if as_buyer else 'You are the witness'} · {_money(t.get('amount'))}",
                      "href": "/transactions", "cta": "Approve", "at": t.get("updated_at") or t.get("created_at")})

    # Offers where it is my turn
    for o in O.for_user(uid):
        if o.get("my_turn"):
            seller = o["role"] == "seller"
            text = (f"{o['other_name']} offered {_money(o['counter_amount'] if o['status'] == 'countered' and not seller else o['amount'])}"
                    if seller else f"The owner countered with {_money(o.get('counter_amount'))}")
            if seller and o["status"] == "accepted":
                text = f"You accepted {_money(o.get('agreed_amount'))}. Start the sale when ready"
            items.append({"kind": "offer", "title": f"Offer on {o.get('listing_title') or 'your plot'}", "text": text,
                          "href": f"/leads?c={o['interest_id']}" if o.get("interest_id") else "/leads",
                          "cta": "Start sale" if o["status"] == "accepted" else "Answer", "at": o.get("updated_at")})

    # New enquiries waiting for the owner (or someone helping them)
    managed = A.managed_listing_ids(uid, "inquiries")
    marks = ",".join("?" * len(managed))
    extra = f" OR i.listing_id IN ({marks})" if managed else ""
    for i in _rows("SELECT i.*, l.title FROM buyer_interests i LEFT JOIN land_listings l ON l.id = i.listing_id "
                   f"WHERE i.status = 'pending_consent' AND (i.seller_id = ?{extra}) ORDER BY i.created_at DESC",
                   (uid, *managed)):
        items.append({"kind": "enquiry", "title": f"{i.get('contact_name') or 'A buyer'} asked about {i.get('title') or 'your plot'}",
                      "text": (i.get("message") or "")[:90], "href": f"/leads?c={i['id']}", "cta": "Reply",
                      "at": i.get("created_at")})

    # Visit requests waiting for the owner
    for v in _rows("SELECT v.*, l.title, i.contact_name, i.id AS interest_id FROM visit_requests v "
                   "JOIN buyer_interests i ON i.id = v.interest_id LEFT JOIN land_listings l ON l.id = i.listing_id "
                   "WHERE v.status = 'requested' AND i.seller_id = ?", (uid,)):
        items.append({"kind": "visit", "title": f"{v.get('contact_name') or 'A buyer'} wants to visit {v.get('title') or 'your plot'}",
                      "text": "Pick one of the times they suggested", "href": f"/leads?c={v['interest_id']}",
                      "cta": "Choose a time", "at": v.get("created_at")})

    # Rentals: a unit held for me that I must confirm
    for l in _rows("SELECT l.*, u.label, s.label AS building FROM leases l LEFT JOIN units u ON u.id = l.unit_id "
                   "LEFT JOIN structures s ON s.id = l.structure_id WHERE l.tenant_id = ? AND l.status = 'reserved' "
                   "AND l.tenant_confirmed_at IS NULL", (uid,)):
        items.append({"kind": "lease", "title": f"{l.get('label') or 'A unit'} at {l.get('building') or 'a building'} is held for you",
                      "text": f"{_money(l.get('monthly_rent'))} a month · confirm before it is released",
                      "href": "/my-rentals", "cta": "Confirm", "at": l.get("created_at")})

    # Rentals: applications on buildings I own or manage
    for a in _rows("SELECT a.*, u.label, s.label AS building, s.id AS sid, us.full_name FROM rental_applications a "
                   "JOIN units u ON u.id = a.unit_id JOIN structures s ON s.id = u.structure_id "
                   "LEFT JOIN users us ON us.id = a.applicant_id WHERE a.status = 'pending' AND (s.user_id = ? OR "
                   "s.id IN (SELECT structure_id FROM building_managers WHERE user_id = ? AND status = 'active'))",
                   (uid, uid)):
        items.append({"kind": "application", "title": f"{a.get('full_name') or 'Someone'} wants to rent {a.get('label') or 'a unit'}",
                      "text": a.get("building") or "", "href": f"/buildings/{a['sid']}", "cta": "Review",
                      "at": a.get("created_at")})

    # Sellers to rate after a completed purchase
    for r in _rows("SELECT t.id, t.updated_at, t.plot_id, p.plot_name, u.full_name FROM transactions t "
                   "LEFT JOIN plots p ON p.id = t.plot_id LEFT JOIN users u ON u.id = t.seller_id "
                   "LEFT JOIN seller_reviews r ON r.transaction_id = t.id "
                   "WHERE t.buyer_id = ? AND t.status = 'completed' AND r.id IS NULL", (uid,)):
        items.append({"kind": "rating", "title": f"How was buying from {r.get('full_name') or 'the seller'}?",
                      "text": _plot_name(r), "href": "/transactions?tab=buying#rate", "cta": "Rate",
                      "at": r.get("updated_at")})

    # Repairs: new reports for landlords and caretakers, fixed ones for tenants to confirm
    try:
        from routes.repairs import needs_you as repair_needs
        items.extend(repair_needs(uid))
    except Exception:  # older database without the repairs tables
        pass

    if not user.is_superuser and getattr(user, "identity_status", "verified") != "verified":
        items.append({"kind": "identity", "title": "Verify your National ID",
                      "text": "You need it to list land, start a company or rent out a building",
                      "href": "/profile", "cta": "Verify", "at": None})

    items.sort(key=lambda x: x.get("at") or "", reverse=True)
    items.sort(key=lambda x: URGENCY.get("repair_urgent" if x.get("urgent") else x["kind"], 2.5 if x["kind"] == "repair" else 9))
    return items


@home_bp.route("/api/home", methods=["GET"])
@token_required
def home(current_user):
    uid = current_user.id
    plots = _rows("SELECT id, plot_name, status, district FROM plots WHERE user_id = ? ORDER BY id DESC", (uid,))
    listings = _rows(
        "SELECT l.id, l.plot_id, l.title, l.asking_price, l.listing_type, l.created_at, "
        "(SELECT COUNT(*) FROM buyer_interests i WHERE i.listing_id = l.id) AS enquiries, "
        "(SELECT COUNT(*) FROM buyer_interests i WHERE i.listing_id = l.id AND i.status = 'pending_consent') AS new_enquiries, "
        "(SELECT COUNT(*) FROM offers o WHERE o.listing_id = l.id AND o.status IN ('pending', 'countered', 'accepted')) AS offers, "
        "(SELECT COUNT(*) FROM favorites f WHERE f.listing_id = l.id) AS saved_by "
        "FROM land_listings l WHERE l.user_id = ? AND l.status = 'active' AND l.plot_id IS NOT NULL ORDER BY l.created_at DESC", (uid,))
    for l in listings:
        l["under_offer"] = l["offers"] > 0
    rentals = _rows(
        "SELECT l.id AS lease_id, l.status, l.monthly_rent, l.hold_until, u.label, s.label AS building "
        "FROM leases l LEFT JOIN units u ON u.id = l.unit_id LEFT JOIN structures s ON s.id = l.structure_id "
        "WHERE l.tenant_id = ? AND l.status IN ('reserved', 'active', 'notice') ORDER BY l.created_at DESC", (uid,))
    week_ago = (datetime.now() - timedelta(days=7)).isoformat()
    searches = _rows(
        "SELECT s.id, s.name, (SELECT COUNT(*) FROM saved_search_alerts a WHERE a.search_id = s.id AND a.created_at > ?) "
        "AS new_matches FROM saved_searches s WHERE s.user_id = ? ORDER BY s.updated_at DESC LIMIT 4", (week_ago, uid))
    fresh = _rows(
        "SELECT l.id, l.plot_id, l.title, l.asking_price, l.listing_type, l.location, "
        "(SELECT image_path FROM listing_images i WHERE i.listing_id = l.id ORDER BY i.id LIMIT 1) AS cover "
        "FROM land_listings l WHERE l.status = 'active' AND l.plot_id IS NOT NULL AND l.user_id != ? "
        "ORDER BY l.created_at DESC LIMIT 4", (uid,))
    updates = _rows("SELECT id, type, title, message, link, is_read, created_at FROM notifications "
                    "WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT 12", (uid,))
    needs = _needs_you(current_user)
    work = A.work_summary(uid)
    return jsonify({
        "me": {"id": uid, "full_name": current_user.full_name,
               "identity_status": getattr(current_user, "identity_status", None)},
        "needs_you": needs,
        "updates": updates,
        "counts": {
            "plots": len(plots),
            "plots_pending": sum(1 for p in plots if p["status"] == "pending"),
            "plots_approved": sum(1 for p in plots if p["status"] in APPROVED),
            "listings_live": len(listings),
            "enquiries_open": _one("SELECT COUNT(*) AS n FROM buyer_interests WHERE (seller_id = ? OR buyer_id = ?) "
                                   "AND COALESCE(lead_status, 'new') NOT IN ('sold', 'closed') AND status != 'rejected'",
                                   (uid, uid)).get("n", 0),
            "offers_open": _one("SELECT COUNT(*) AS n FROM offers WHERE (seller_id = ? OR buyer_id = ?) "
                                "AND status IN ('pending', 'countered', 'accepted')", (uid, uid)).get("n", 0),
            "saved": _one("SELECT COUNT(*) AS n FROM favorites WHERE user_id = ?", (uid,)).get("n", 0),
            "rentals": len(rentals),
            "unread": sum(1 for u in updates if not u["is_read"]),
        },
        "listings": listings[:5],
        "plots": [{"id": p["id"], "name": p["plot_name"] or f"Plot MLW-{p['id']}", "status": p["status"],
                   "district": p["district"]} for p in plots[:6]],
        "rentals": rentals,
        "searches": searches,
        "fresh": fresh,
        "work": work,
    })
