# backend/routes/trust.py
"""
Trust (FR-7): public seller profiles, ratings after a completed sale, and
reporting a listing to the admins.

  GET  /api/sellers/<id>                      public profile: listings, ID check, response rate, sales, ratings
  POST /api/transactions/<id>/review          buyer rates the seller once per completed sale {rating 1-5, text}
  GET  /api/transactions/reviewable           my completed purchases and whether I rated them
  POST /api/listings/<id>/report              anyone signed in flags a listing {reason, details}
  GET  /api/admin/reports?status=open         admin queue
  POST /api/admin/reports/<id>                admin: {action: dismiss | remove_listing, note}
"""
from datetime import datetime

from flask import Blueprint, jsonify, request

from db import sqlite_db
from db.sqlite_db import db
from utils import settings
from utils.geo import plot_area_m2
from utils.notifications import create_notification
from utils.security import admin_required, token_required

trust_bp = Blueprint("trust", __name__)

REPORT_REASONS = {
    "not_owner": "The seller does not own this land",
    "wrong_details": "Wrong price, size or place",
    "already_sold": "Already sold or not available",
    "scam": "Looks like a scam or asks for money first",
    "duplicate": "Listed more than once",
    "offensive": "Offensive photos or words",
    "other": "Something else",
}


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _body():
    return request.get_json(silent=True) or {}


def _rows(sql, params=()):
    conn = sqlite_db.get_db_connection()
    conn.row_factory = lambda cursor, row: {c[0]: row[i] for i, c in enumerate(cursor.description)}
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def rating_for(seller_id):
    row = _rows("SELECT COUNT(*) AS n, AVG(rating) AS avg FROM seller_reviews WHERE seller_id = ?", (seller_id,))[0]
    return {"count": row["n"], "average": round(row["avg"], 1) if row["avg"] else None}


def ratings_for(seller_ids):
    ids = [int(i) for i in set(seller_ids) if i]
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    rows = _rows(f"SELECT seller_id, COUNT(*) AS n, AVG(rating) AS avg FROM seller_reviews "
                 f"WHERE seller_id IN ({marks}) GROUP BY seller_id", ids)
    return {r["seller_id"]: {"count": r["n"], "average": round(r["avg"], 1)} for r in rows}


def response_rate(seller_id):
    """Share of enquiries the owner answered (accepted, declined or replied in chat)."""
    leads = _rows("SELECT id, status FROM buyer_interests WHERE seller_id = ?", (seller_id,))
    if len(leads) < 3:
        return None
    answered = 0
    for lead in leads:
        if lead["status"] in ("contact_shared", "rejected"):
            answered += 1
            continue
        replied = _rows("SELECT 1 FROM messages WHERE interest_id = ? AND sender_id = ? LIMIT 1", (lead["id"], seller_id))
        if replied:
            answered += 1
    return round(100 * answered / len(leads))


# ── Seller profile ──────────────────────────────────────

@trust_bp.route("/api/sellers/<int:seller_id>", methods=["GET"])
def seller_profile(seller_id):
    users = db.select("users", eq={"id": seller_id})
    if not users:
        return jsonify({"error": "Not found"}), 404
    user = users[0]
    listings = _rows(
        "SELECT l.id, l.plot_id, l.title, l.asking_price, l.listing_type, l.created_at, "
        "p.district, p.traditional_authority, p.village, p.points, p.area, p.estimated_size, p.size_unit, "
        "(SELECT image_path FROM listing_images i WHERE i.listing_id = l.id ORDER BY i.id LIMIT 1) AS cover "
        "FROM land_listings l JOIN plots p ON p.id = l.plot_id "
        "WHERE l.user_id = ? AND l.status = 'active' AND p.status IN ('approved', 'verified', 'approve') "
        "ORDER BY l.created_at DESC", (seller_id,))
    sold = _rows("SELECT COUNT(*) AS n FROM transactions WHERE seller_id = ? AND status = 'completed'", (seller_id,))[0]["n"]
    reviews = _rows(
        "SELECT r.rating, r.text, r.created_at, u.full_name AS buyer_name FROM seller_reviews r "
        "LEFT JOIN users u ON u.id = r.buyer_id WHERE r.seller_id = ? ORDER BY r.created_at DESC LIMIT 20", (seller_id,))
    if not listings and not sold and not reviews:
        return jsonify({"error": "This person has nothing on LandLock yet"}), 404
    return jsonify({
        "id": seller_id,
        "name": settings.display_name(seller_id, user.get("full_name")) or "LandLock member",
        "identity_verified": user.get("identity_status") == "verified",
        "member_since": user.get("created_at"),
        "response_rate": response_rate(seller_id),
        "sales_completed": sold,
        "rating": rating_for(seller_id),
        "reviews": [{
            "rating": r["rating"], "text": r["text"], "created_at": r["created_at"],
            # Reviewers show by first name only
            "buyer": ((r.get("buyer_name") or "Buyer").split() or ["Buyer"])[0],
        } for r in reviews],
        "listings": [{
            "listing_id": l["id"], "plot_id": l["plot_id"], "title": l["title"], "asking_price": l["asking_price"],
            "listing_type": l["listing_type"], "listed_at": l["created_at"], "cover": l["cover"],
            "location": ", ".join(x for x in (l.get("village"), l.get("district")) if x),
            "area_m2": round(plot_area_m2(l)) if plot_area_m2(l) else None,
        } for l in listings],
    })


# ── Reviews ─────────────────────────────────────────────

@trust_bp.route("/api/transactions/reviewable", methods=["GET"])
@token_required
def reviewable(current_user):
    rows = _rows(
        "SELECT t.id, t.seller_id, t.plot_id, t.amount, t.updated_at, p.plot_name, u.full_name AS seller_name, "
        "r.rating, r.text FROM transactions t LEFT JOIN plots p ON p.id = t.plot_id "
        "LEFT JOIN users u ON u.id = t.seller_id LEFT JOIN seller_reviews r ON r.transaction_id = t.id "
        "WHERE t.buyer_id = ? AND t.status = 'completed' ORDER BY t.updated_at DESC", (current_user.id,))
    return jsonify([{
        "transaction_id": r["id"], "seller_id": r["seller_id"], "seller_name": r["seller_name"],
        "plot_name": r["plot_name"] or f"Plot MLW-{r['plot_id']}", "amount": r["amount"],
        "completed_at": r["updated_at"], "my_rating": r["rating"], "my_text": r["text"],
    } for r in rows])


@trust_bp.route("/api/transactions/<int:transaction_id>/review", methods=["POST"])
@token_required
def review_seller(current_user, transaction_id):
    rows = db.select("transactions", eq={"id": transaction_id})
    if not rows or rows[0].get("buyer_id") != current_user.id:
        return jsonify({"error": "Only the buyer can rate this sale"}), 403
    tx = rows[0]
    if tx.get("status") != "completed":
        return jsonify({"error": "You can rate the seller once the sale is completed"}), 400
    if db.select("seller_reviews", eq={"transaction_id": transaction_id}):
        return jsonify({"error": "You already rated this sale"}), 409
    data = _body()
    try:
        rating = int(data.get("rating"))
    except (TypeError, ValueError):
        rating = 0
    if not 1 <= rating <= 5:
        return jsonify({"error": "Pick 1 to 5 stars"}), 400
    text = " ".join(str(data.get("text") or "").split())[:1000] or None
    db.insert("seller_reviews", {
        "transaction_id": transaction_id, "seller_id": tx["seller_id"], "buyer_id": current_user.id,
        "rating": rating, "text": text, "created_at": _now(),
    })
    create_notification(tx["seller_id"], "review", "New rating",
                        f"{(current_user.full_name or 'Your buyer').split()[0]} gave you {rating} star"
                        f"{'s' if rating != 1 else ''}.", f"/sellers/{tx['seller_id']}")
    return jsonify({"transaction_id": transaction_id, "rating": rating, "text": text,
                    "seller_rating": rating_for(tx["seller_id"])}), 201


# ── Reports ─────────────────────────────────────────────

@trust_bp.route("/api/report-reasons", methods=["GET"])
def report_reasons():
    return jsonify([{"value": k, "label": v} for k, v in REPORT_REASONS.items()])


@trust_bp.route("/api/listings/<int:listing_id>/report", methods=["POST"])
@token_required
def report_listing(current_user, listing_id):
    listing = db.select("land_listings", eq={"id": listing_id})
    if not listing:
        return jsonify({"error": "Listing not found"}), 404
    if listing[0]["user_id"] == current_user.id:
        return jsonify({"error": "You cannot report your own listing"}), 400
    data = _body()
    reason = data.get("reason")
    if reason not in REPORT_REASONS:
        return jsonify({"error": "Pick a reason"}), 400
    details = " ".join(str(data.get("details") or "").split())[:1000] or None
    if reason == "other" and not details:
        return jsonify({"error": "Tell us what is wrong"}), 400
    if _rows("SELECT id FROM listing_reports WHERE listing_id = ? AND reporter_id = ? AND status = 'open'",
             (listing_id, current_user.id)):
        return jsonify({"error": "You already reported this listing. An admin will look at it."}), 409
    report = db.insert("listing_reports", {
        "listing_id": listing_id, "reporter_id": current_user.id, "reason": reason, "details": details,
        "status": "open", "created_at": _now(),
    })
    for admin in _rows("SELECT id FROM users WHERE COALESCE(admin_access, is_superuser) = 1 AND COALESCE(role, '') != 'official'"):
        create_notification(admin["id"], "report", "Listing reported",
                            f"“{listing[0].get('title') or 'A listing'}”: {REPORT_REASONS[reason]}.",
                            "/dashboard/admin/reports")
    return jsonify({"id": report["id"] if report else None, "status": "open"}), 201


@trust_bp.route("/api/admin/reports", methods=["GET"])
@admin_required
def admin_reports(current_user):
    status = request.args.get("status") or "open"
    where = "" if status == "all" else "WHERE r.status = ?"
    params = () if status == "all" else (status,)
    rows = _rows(
        "SELECT r.*, l.title, l.plot_id, l.status AS listing_status, l.asking_price, l.user_id AS owner_id, "
        "o.full_name AS owner_name, rp.full_name AS reporter_name, "
        "(SELECT COUNT(*) FROM listing_reports x WHERE x.listing_id = r.listing_id) AS reports_on_listing "
        "FROM listing_reports r LEFT JOIN land_listings l ON l.id = r.listing_id "
        "LEFT JOIN users o ON o.id = l.user_id LEFT JOIN users rp ON rp.id = r.reporter_id "
        f"{where} ORDER BY r.created_at DESC", params)
    counts = {r["status"]: r["n"] for r in _rows("SELECT status, COUNT(*) AS n FROM listing_reports GROUP BY status")}
    return jsonify({
        "reports": [{**r, "reason_label": REPORT_REASONS.get(r["reason"], r["reason"])} for r in rows],
        "counts": {"open": counts.get("open", 0), "dismissed": counts.get("dismissed", 0),
                   "actioned": counts.get("actioned", 0)},
    })


@trust_bp.route("/api/admin/reports/<int:report_id>", methods=["POST"])
@admin_required
def decide_report(current_user, report_id):
    rows = db.select("listing_reports", eq={"id": report_id})
    if not rows:
        return jsonify({"error": "Report not found"}), 404
    report = rows[0]
    if report["status"] != "open":
        return jsonify({"error": "This report was already handled"}), 409
    data = _body()
    action = data.get("action")
    note = " ".join(str(data.get("note") or "").split())[:500] or None
    if action not in ("dismiss", "remove_listing"):
        return jsonify({"error": "Choose dismiss or remove_listing"}), 400
    now = _now()
    listing = (db.select("land_listings", eq={"id": report["listing_id"]}) or [None])[0]
    if action == "remove_listing":
        if listing and listing.get("status") == "active":
            db.update("land_listings", {"status": "removed", "updated_at": now}, eq={"id": listing["id"]})
            create_notification(listing["user_id"], "report", "Listing taken down",
                                f"“{listing.get('title') or 'Your listing'}” was taken off the marketplace after a report"
                                + (f": {note}" if note else ".") + " Contact LandLock support if this is a mistake.",
                                "/my-plots")
        # every open report on the same listing is settled together
        db_ids = _rows("SELECT id FROM listing_reports WHERE listing_id = ? AND status = 'open'", (report["listing_id"],))
        for r in db_ids:
            db.update("listing_reports", {"status": "actioned", "reviewed_by": current_user.id, "reviewed_at": now,
                                          "admin_note": note}, eq={"id": r["id"]})
    else:
        db.update("listing_reports", {"status": "dismissed", "reviewed_by": current_user.id, "reviewed_at": now,
                                      "admin_note": note}, eq={"id": report_id})
    create_notification(report["reporter_id"], "report", "Thanks for your report",
                        "An admin looked at the listing you reported"
                        + (" and took it down." if action == "remove_listing" else " and kept it up for now."), None)
    return jsonify({"id": report_id, "status": "actioned" if action == "remove_listing" else "dismissed"})
