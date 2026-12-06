# backend/routes/marketplace.py
"""
Public plot detail pages (FR-1) and favorites (FR-3.1 to FR-3.3).

Public endpoints never return an error page for a plot that exists but is not
on the market: they answer {"available": false, "reason": ...} so the
frontend can show a friendly "not available" state (FR-1.9). Nothing about an
unavailable plot (owner, boundary, price) is returned.
"""
import hashlib
import hmac
import json
from datetime import datetime

from flask import Blueprint, jsonify, request

from config import config
from db import sqlite_db
from db.sqlite_db import db
from utils.geo import centroid, distance_m, parse_points, plot_area_m2
from utils.plot_protection import is_plot_protected
from utils.valuation import estimate_plot, listing_stats, nearby_sales
from utils import offers as offers_util
from utils.security import decode_token, token_required

marketplace_bp = Blueprint("marketplace", __name__)

# A plot can be shown on the marketplace only in one of these registry states.
# "approve" is the legacy spelling older official approvals were stored with
# (security batch 2 migrates it to "approved"); accept both.
LISTABLE_PLOT_STATUSES = ("approved", "verified", "approve")


def _registry_status(plot):
    status = plot.get("status")
    return "approved" if status == "approve" else status
SIMILAR_LIMIT = 6
SIMILAR_AREA_BAND = (0.5, 2.0)  # "similar area" = half to double the size


# ──────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────

def _connect():
    conn = sqlite_db.get_db_connection()
    conn.row_factory = lambda cursor, row: {
        col[0]: row[idx] for idx, col in enumerate(cursor.description)
    }
    return conn


def _optional_user():
    """The signed-in user when a valid bearer token is sent, else None.
    Public pages use this to personalise (e.g. the heart state) without
    requiring a login."""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    payload = decode_token(header.split(" ", 1)[1])
    if not payload or payload.get("sub") is None:
        return None
    from models.user import User
    user = User.get_by_id(payload["sub"])
    if user is None or not getattr(user, "is_active", True):
        return None
    return user


def _is_listable(plot):
    return (
        plot is not None
        and plot.get("status") in LISTABLE_PLOT_STATUSES
        and not is_plot_protected(plot)
    )


def _active_listing(plot_id):
    rows = db.select(
        "land_listings", eq={"plot_id": plot_id, "status": "active"}, order="created_at DESC"
    )
    return rows[0] if rows else None


def _location_label(plot):
    parts = [plot.get("village"), plot.get("traditional_authority"), plot.get("district")]
    return ", ".join(p for p in parts if p) or None


def _cover_images(conn, listing_ids):
    """First uploaded image for each listing id."""
    if not listing_ids:
        return {}
    placeholders = ",".join("?" * len(listing_ids))
    rows = conn.execute(
        f"SELECT listing_id, image_path FROM listing_images "
        f"WHERE listing_id IN ({placeholders}) ORDER BY id ASC",
        tuple(listing_ids),
    ).fetchall()
    covers = {}
    for row in rows:
        covers.setdefault(row["listing_id"], row["image_path"])
    missing = [lid for lid in listing_ids if lid not in covers]
    if missing:
        # No uploads: fall back to the plot's registration photos.
        placeholders = ",".join("?" * len(missing))
        rows = conn.execute(
            f"SELECT l.id AS listing_id, m.file_path AS image_path FROM land_listings l "
            f"JOIN plot_media m ON m.plot_id = l.plot_id "
            f"WHERE l.id IN ({placeholders}) AND COALESCE(m.media_type, 'image') = 'image' "
            f"ORDER BY m.id ASC",
            tuple(missing),
        ).fetchall()
        for row in rows:
            covers.setdefault(row["listing_id"], row["image_path"])
    return covers


from utils import settings  # max_listing_photos is a system setting


def _gallery(listing, plot_id):
    """Photos for the plot page: the seller's listing photos first, then the
    photos taken when the plot was registered (plot_media), so a listing with
    no uploads still shows the land."""
    photos = [
        {"id": f"l{img['id']}", "image_path": img["image_path"], "source": "listing"}
        for img in db.select("listing_images", eq={"listing_id": listing["id"]}, order="id ASC")
    ]
    seen = {p["image_path"] for p in photos}
    for media in db.select("plot_media", eq={"plot_id": plot_id}, order="id ASC"):
        if (media.get("media_type") or "image") != "image" or media["file_path"] in seen:
            continue
        photos.append({"id": f"p{media['id']}", "image_path": media["file_path"], "source": "registration"})
    return photos


def _card(row, cover):
    """Compact listing summary used by cards (similar plots, saved plots)."""
    area = plot_area_m2(row)
    return {
        "listing_id": row["listing_id"],
        "plot_id": row["plot_id"],
        "title": row.get("title"),
        "asking_price": row.get("asking_price"),
        "listing_type": row.get("listing_type"),
        "listing_status": row.get("listing_status"),
        "district": row.get("district"),
        "traditional_authority": row.get("traditional_authority"),
        "village": row.get("village"),
        "location": _location_label(row),
        "area_m2": round(area, 1) if area else None,
        "cover_image": cover,
        "listed_at": row.get("listing_created_at"),
    }


_CARD_SELECT = """
    SELECT l.id AS listing_id, l.plot_id, l.title, l.asking_price, l.listing_type,
           l.status AS listing_status, l.created_at AS listing_created_at,
           l.updated_at AS listing_updated_at,
           p.district, p.traditional_authority, p.village, p.points, p.area,
           p.estimated_size, p.size_unit, p.status AS plot_status,
           p.plot_type, p.is_protected
    FROM land_listings l
    JOIN plots p ON p.id = l.plot_id
"""


def verification_code(plot):
    """Code that proves a verification link was issued for this plot while it
    had its current owner and registry status. Any change of owner or status
    makes old links report "changed"."""
    message = "plot-verify:{id}:{owner}:{status}:{approved}".format(
        id=plot["id"],
        owner=plot.get("user_id"),
        status=plot.get("status"),
        approved=plot.get("approved_at") or "",
    )
    digest = hmac.new(
        config.JWT_SECRET_KEY.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return digest[:20]


def _verification_panel(plot, owner):
    approver_role = None
    if plot.get("approved_by"):
        approver = db.select("users", columns="role", eq={"id": plot["approved_by"]})
        if approver:
            approver_role = approver[0].get("role")
    authority = (plot.get("land_authority") or "chief").lower()
    has_doc = bool(plot.get("authority_doc") or plot.get("authority_doc_name"))
    doc_verified = bool(plot.get("authority_verified"))
    if authority == "chief":
        # Chiefs do not sign claims in the system yet; their consent is the
        # chief consent letter, which a land official checks.
        chief_approval = "approved" if doc_verified else ("submitted" if has_doc else "missing")
    else:
        chief_approval = "not_applicable"
    return {
        "registry_status": _registry_status(plot),
        "registry_verified": plot.get("status") == "verified",
        "approved_at": plot.get("approved_at"),
        "approved_by_role": approver_role,
        "land_authority": authority,
        "chief_approval": chief_approval,
        "authority_document": {
            "on_file": has_doc,
            "verified": doc_verified,
            "verified_at": plot.get("authority_verified_at"),
        },
        "owner_identity_verified": (owner or {}).get("identity_status") == "verified",
    }


def _price_history(conn, plot):
    """Listing events, price changes and transfers for one plot, newest first."""
    events = []
    if plot.get("created_at"):
        events.append({"type": "registered", "date": plot["created_at"]})
    if plot.get("approved_at") and plot.get("status") in LISTABLE_PLOT_STATUSES:
        events.append({"type": "approved", "date": plot["approved_at"]})

    listings = conn.execute(
        "SELECT id, asking_price, listing_type, status, created_at, updated_at "
        "FROM land_listings WHERE plot_id = ? ORDER BY created_at ASC",
        (plot["id"],),
    ).fetchall()
    previous_price = None
    for listing in listings:
        price = listing.get("asking_price")
        events.append({
            "type": "listed",
            "date": listing.get("created_at"),
            "price": price,
            "listing_type": listing.get("listing_type"),
            "price_change": (price - previous_price) if (price is not None and previous_price) else None,
        })
        if price is not None:
            previous_price = price
        for change in conn.execute(
            "SELECT old_price, new_price, created_at FROM listing_price_changes WHERE listing_id = ? ORDER BY created_at",
            (listing["id"],),
        ).fetchall():
            events.append({"type": "price_changed", "date": change.get("created_at"), "price": change.get("new_price"),
                           "price_change": (change.get("new_price") or 0) - (change.get("old_price") or 0)})
            if change.get("new_price") is not None:
                previous_price = change["new_price"]
        if listing.get("status") == "cancelled":
            events.append({"type": "delisted", "date": listing.get("updated_at")})
        # A "sold" listing is covered by the transfer event below.

    transfers = conn.execute(
        "SELECT amount, transaction_type, updated_at, created_at FROM transactions "
        "WHERE plot_id = ? AND status = 'completed'",
        (plot["id"],),
    ).fetchall()
    for tx in transfers:
        events.append({
            "type": "leased" if (tx.get("transaction_type") or "").lower() == "lease" else "sold",
            "date": tx.get("updated_at") or tx.get("created_at"),
            "price": tx.get("amount"),
        })

    events = [e for e in events if e.get("date")]
    events.sort(key=lambda e: e["date"], reverse=True)
    return events


def _similar_plots(conn, plot, limit=SIMILAR_LIMIT):
    """Other active listings in the same district, preferring the same TA,
    with an area between half and double this plot's area."""
    if not plot.get("district"):
        return []
    rows = conn.execute(
        _CARD_SELECT + """
        WHERE l.status = 'active' AND l.plot_id != ?
          AND lower(p.district) = lower(?)
          AND p.status IN ('approved', 'verified', 'approve')
        """,
        (plot["id"], plot["district"]),
    ).fetchall()
    rows = [r for r in rows if not is_plot_protected(r)]

    my_area = plot_area_m2(plot)
    my_center = centroid(plot.get("points"))
    my_ta = (plot.get("traditional_authority") or "").lower()
    low, high = SIMILAR_AREA_BAND

    ranked = []
    for row in rows:
        area = plot_area_m2(row)
        if my_area and area and not (low * my_area <= area <= high * my_area):
            continue
        same_ta = bool(my_ta) and (row.get("traditional_authority") or "").lower() == my_ta
        area_gap = abs(area / my_area - 1) if (my_area and area) else 1.0
        center = centroid(row.get("points"))
        dist = distance_m(my_center, center) if (my_center and center) else None
        ranked.append((0 if same_ta else 1, area_gap, dist if dist is not None else float("inf"), row, dist))
    ranked.sort(key=lambda item: item[:3])
    ranked = ranked[:limit]

    covers = _cover_images(conn, [item[3]["listing_id"] for item in ranked])
    result = []
    for _, _, _, row, dist in ranked:
        card = _card(row, covers.get(row["listing_id"]))
        card["distance_m"] = round(dist) if dist is not None else None
        result.append(card)
    return result


def _context_areas(plot):
    """Mapped district/TA/village boundaries that this plot sits in, by name."""
    names = {
        (plot.get(field) or "").strip().lower()
        for field in ("district", "traditional_authority", "village")
    }
    names.discard("")
    if not names:
        return []
    result = []
    for area in db.select("chief_areas"):
        if (area.get("area_name") or "").strip().lower() not in names:
            continue
        boundary = parse_points(area.get("boundary"))
        if len(boundary) < 3:
            continue
        result.append({
            "area_type": area.get("area_type"),
            "area_name": area.get("area_name"),
            "boundary": [{"lat": lat, "lng": lng} for lat, lng in boundary],
        })
    return result


_STRUCTURE_FIELDS = (
    "structure_type", "label", "description", "bedrooms", "bathrooms",
    "floor_area", "floor_area_unit", "amenities",
)
_RENTAL_FIELDS = (
    "property_category", "rent_period", "deposit", "min_lease_months",
    "available_from", "utilities_included",
)


def _decode_json(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return value
    return value


def _listing_extras(listing):
    """Building and rental details, for listings of a house/shop/office on
    the plot. Older databases without the structures table just get none."""
    extras = {field: _decode_json(listing.get(field)) for field in _RENTAL_FIELDS if field in listing}
    structure = None
    if listing.get("structure_id"):
        try:
            rows = db.select("structures", eq={"id": listing["structure_id"]})
        except Exception:
            rows = []
        if rows:
            structure = {field: _decode_json(rows[0].get(field)) for field in _STRUCTURE_FIELDS}
    extras["structure"] = structure
    return extras


def _not_available(reason, status=200):
    return jsonify({"available": False, "reason": reason}), status


def _is_favorited(user, listing_id):
    if not user or not listing_id:
        return False
    return bool(db.select("favorites", columns="id", eq={"user_id": user.id, "listing_id": listing_id}))


# ──────────────────────────────────────────────────────
# FR-1: Public plot detail page
# ──────────────────────────────────────────────────────

def _face(listing):
    """The company and agent a buyer deals with on a company listing (no phone or email here)."""
    from utils.access import listing_face
    try:
        face = listing_face(listing)
    except Exception:  # older database without the companies table
        return None
    return {k: face[k] for k in ("org", "agent_name", "label")} if face else None


def _org_brief(org_id):
    from utils.access import org_brief
    try:
        return org_brief(org_id)
    except Exception:  # older database without the companies table
        return None


def _seller_rating(seller_id):
    from routes.trust import rating_for
    try:
        return rating_for(seller_id) if seller_id else None
    except Exception:  # older database without the reviews table
        return None


@marketplace_bp.route("/api/public/plots/<int:plot_id>", methods=["GET"])
def get_public_plot(plot_id):
    rows = db.select("plots", eq={"id": plot_id})
    if not rows:
        return _not_available("not_found", 404)
    plot = rows[0]

    if is_plot_protected(plot):
        return _not_available("state_land")
    if plot.get("status") not in LISTABLE_PLOT_STATUSES:
        return _not_available("not_verified")
    listing = _active_listing(plot_id)
    if not listing:
        return _not_available("not_listed")

    owner_rows = db.select("users", eq={"id": plot["user_id"]})
    owner = owner_rows[0] if owner_rows else {}
    images = _gallery(listing, plot_id)
    points = [{"lat": lat, "lng": lng} for lat, lng in parse_points(plot.get("points"))]
    area = plot_area_m2(plot)
    viewer = _optional_user()

    conn = _connect()
    try:
        history = _price_history(conn, plot)
        similar = _similar_plots(conn, plot)
        estimate = estimate_plot(conn, plot)
        sales_nearby = nearby_sales(conn, plot)
        stats = listing_stats(conn, listing)
    finally:
        conn.close()

    return jsonify({
        "available": True,
        "plot": {
            "id": plot["id"],
            "plot_name": plot.get("plot_name"),
            "district": plot.get("district"),
            "traditional_authority": plot.get("traditional_authority"),
            "village": plot.get("village"),
            "location": _location_label(plot),
            "landmark_description": plot.get("landmark_description"),
            "land_use": plot.get("land_use"),
            "land_authority": plot.get("land_authority") or "chief",
            "estimated_size": plot.get("estimated_size"),
            "size_unit": plot.get("size_unit"),
            "area_m2": round(area, 1) if area else None,
            "boundary": points,
            "center": centroid(plot.get("points")),
        },
        "listing": {
            "id": listing["id"],
            "title": listing.get("title"),
            "description": listing.get("description"),
            "asking_price": listing.get("asking_price"),
            "listing_type": listing.get("listing_type"),
            "size_description": listing.get("size_description"),
            "created_at": listing.get("created_at"),
            "images": images,
            "max_listing_photos": settings.get("max_listing_photos"),
            "under_offer": bool(offers_util.under_offer_ids([listing["id"]])),
            "org": _org_brief(listing.get("org_id")),
            "face": _face(listing),
            **_listing_extras(listing),
        },
        "seller": {
            "id": owner.get("id"),
            "name": owner.get("full_name") or "Verified owner",
            "identity_verified": owner.get("identity_status") == "verified",
            "member_since": owner.get("created_at"),
            "rating": _seller_rating(owner.get("id")),
        },
        "verification": _verification_panel(plot, owner),
        "context_areas": _context_areas(plot),
        "price_history": history,
        "estimate": estimate,
        "nearby_sales": sales_nearby,
        "listing_stats": stats,
        "similar": similar,
        "verification_code": verification_code(plot),
        "viewer": {
            "signed_in": viewer is not None,
            "is_owner": bool(viewer and viewer.id == plot["user_id"]),
            "is_favorited": _is_favorited(viewer, listing["id"]),
            "offer": offers_util.for_listing_viewer(listing["id"], viewer.id if viewer else None),
        },
    })


@marketplace_bp.route("/api/public/plots/<int:plot_id>/verify", methods=["GET"])
def verify_plot_link(plot_id):
    """Check a shared verification link (FR-1.7). A valid code means the plot
    still has the owner and registry status it had when the link was made."""
    code = (request.args.get("code") or "").strip().lower()
    rows = db.select("plots", eq={"id": plot_id})
    checked_at = datetime.now().isoformat()
    if not rows or not code or is_plot_protected(rows[0]):
        return jsonify({"valid": False, "reason": "unknown", "checked_at": checked_at})
    plot = rows[0]
    if not hmac.compare_digest(code, verification_code(plot)):
        return jsonify({"valid": False, "reason": "changed", "checked_at": checked_at})
    owner_rows = db.select("users", eq={"id": plot["user_id"]})
    owner = owner_rows[0] if owner_rows else {}
    return jsonify({
        "valid": True,
        "checked_at": checked_at,
        "plot": {
            "id": plot["id"],
            "plot_name": plot.get("plot_name"),
            "location": _location_label(plot),
        },
        "verification": _verification_panel(plot, owner),
        "listed": _active_listing(plot_id) is not None,
    })


@marketplace_bp.route("/api/plots/<int:plot_id>/contact", methods=["GET"])
@token_required
def get_plot_contact(current_user, plot_id):
    """Contact state between the signed-in user and the seller (FR-1.5).
    The seller's phone number is returned only after the seller agreed to
    share it (interest status contact_shared), as in the existing chat flow."""
    rows = db.select("plots", eq={"id": plot_id})
    listing = _active_listing(plot_id) if rows and _is_listable(rows[0]) else None
    if not listing:
        return jsonify({"state": "not_available"})
    if listing["user_id"] == current_user.id:
        return jsonify({"state": "own_listing", "listing_id": listing["id"]})
    from utils import access as A
    if A.can(current_user.id, "inquiries", listing=listing):
        return jsonify({"state": "own_listing", "listing_id": listing["id"], "managing": True})
    interests = db.select(
        "buyer_interests", eq={"listing_id": listing["id"], "buyer_id": current_user.id}
    )
    if not interests:
        return jsonify({"state": "none", "listing_id": listing["id"]})
    interest = interests[0]
    state = interest.get("status") or "pending_consent"
    from utils.leads import LEAD_LABELS, lead_status_of, visits_for
    lead_status = lead_status_of(interest)
    visits = visits_for(interest["id"])
    body = {
        "state": state, "listing_id": listing["id"], "interest_id": interest["id"],
        "lead_status": lead_status, "lead_label": LEAD_LABELS[lead_status],
        "wants_visit": bool(interest.get("wants_visit")),
        "visits": visits,
        "open_visit": next((v for v in visits if v["status"] in ("requested", "confirmed")), None),
        "last_visit": visits[0] if visits else None,
        "message": interest.get("message") or "",
        "requested_at": interest.get("created_at"),
    }
    if state == "contact_shared":
        face = A.listing_face(listing)
        if face:
            body["seller_phone"] = face["phone"]
        else:
            seller = db.select("users", columns="phone", eq={"id": listing["user_id"]})
            body["seller_phone"] = seller[0].get("phone") if seller else None
    return jsonify(body)


# ──────────────────────────────────────────────────────
# FR-3.1 to FR-3.3: Favorites
# ──────────────────────────────────────────────────────

def _favorite_changes(row):
    """What changed on a favorited listing since the user last looked."""
    changes = []
    status = row.get("listing_status")
    if row.get("seen_status") and status != row["seen_status"]:
        changes.append({"type": "status", "from": row["seen_status"], "to": status})
    elif status == "active" and row.get("plot_status") not in LISTABLE_PLOT_STATUSES:
        changes.append({"type": "status", "from": "active", "to": "unavailable"})
    price, seen_price = row.get("asking_price"), row.get("seen_price")
    if price is not None and seen_price is not None and float(price) != float(seen_price):
        changes.append({"type": "price", "from": seen_price, "to": price})
    return changes


@marketplace_bp.route("/api/favorites", methods=["GET"])
@token_required
def list_favorites(current_user):
    conn = _connect()
    try:
        rows = conn.execute(
            _CARD_SELECT.replace("SELECT ", "SELECT f.created_at AS favorited_at, f.seen_status, f.seen_price, ", 1)
            + " JOIN favorites f ON f.listing_id = l.id WHERE f.user_id = ? ORDER BY f.created_at DESC",
            (current_user.id,),
        ).fetchall()
        covers = _cover_images(conn, [r["listing_id"] for r in rows])
        # If a withdrawn/sold plot came back on the market under a new listing,
        # point the user at it.
        relisted = {}
        for row in rows:
            if row["listing_status"] != "active":
                current = conn.execute(
                    "SELECT id FROM land_listings WHERE plot_id = ? AND status = 'active' LIMIT 1",
                    (row["plot_id"],),
                ).fetchone()
                if current:
                    relisted[row["listing_id"]] = current["id"]
    finally:
        conn.close()

    result = []
    for row in rows:
        if is_plot_protected(row):
            continue
        card = _card(row, covers.get(row["listing_id"]))
        card["favorited_at"] = row["favorited_at"]
        card["available"] = row["listing_status"] == "active" and row["plot_status"] in LISTABLE_PLOT_STATUSES
        card["changes"] = _favorite_changes(row)
        card["relisted_listing_id"] = relisted.get(row["listing_id"])
        result.append(card)
    return jsonify(result)


@marketplace_bp.route("/api/favorites/ids", methods=["GET"])
@token_required
def list_favorite_ids(current_user):
    rows = db.select("favorites", columns="listing_id", eq={"user_id": current_user.id})
    return jsonify([row["listing_id"] for row in rows])


@marketplace_bp.route("/api/favorites/<int:listing_id>", methods=["PUT"])
@token_required
def add_favorite(current_user, listing_id):
    listings = db.select("land_listings", eq={"id": listing_id})
    if not listings:
        return jsonify({"error": "Listing not found"}), 404
    listing = listings[0]
    plots = db.select("plots", eq={"id": listing.get("plot_id")}) if listing.get("plot_id") else []
    if listing.get("status") != "active" or not plots or not _is_listable(plots[0]):
        return jsonify({"error": "This listing is no longer on the market"}), 409

    conn = sqlite_db.get_db_connection()
    try:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO favorites (user_id, listing_id, seen_status, seen_price, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (current_user.id, listing_id, listing.get("status"), listing.get("asking_price"),
             datetime.now().isoformat()),
        )
        conn.commit()
        created = cursor.rowcount == 1
    finally:
        conn.close()
    return jsonify({"listing_id": listing_id, "favorited": True}), (201 if created else 200)


@marketplace_bp.route("/api/favorites/<int:listing_id>", methods=["DELETE"])
@token_required
def remove_favorite(current_user, listing_id):
    db.delete("favorites", eq={"user_id": current_user.id, "listing_id": listing_id})
    return jsonify({"listing_id": listing_id, "favorited": False})


@marketplace_bp.route("/api/favorites/seen", methods=["POST"])
@token_required
def mark_favorites_seen(current_user):
    """Clear the "changed" highlights: remember each listing's current
    status and price as what the user has now seen."""
    conn = sqlite_db.get_db_connection()
    try:
        conn.execute(
            """
            UPDATE favorites
            SET seen_status = (SELECT status FROM land_listings WHERE id = favorites.listing_id),
                seen_price = (SELECT asking_price FROM land_listings WHERE id = favorites.listing_id)
            WHERE user_id = ?
            """,
            (current_user.id,),
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify({"message": "Marked as seen"})
