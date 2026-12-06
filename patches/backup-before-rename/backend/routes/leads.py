# backend/routes/leads.py
"""
Buyer leads ("Zillow-style" contact flow), site visits, buyer-seller chat,
saved searches with alerts, and owner price changes.

Lead endpoints
  POST /api/listings/<id>/interest        buyer sends the contact form
  GET  /api/leads                         seller inbox (+ counts per status)
  GET  /api/interests                     seller inbox, old list shape
  GET  /api/interests/my                  buyer's own enquiries
  GET  /api/leads/<id>                    one lead (buyer or seller)
  PUT  /api/leads/<id>/status             seller moves the lead
  POST /api/interests/<id>/approve        seller accepts, shares contact
  POST /api/interests/<id>/reject         seller declines
  GET  /api/leads/<id>/sale-prefill       data for "Start sale"
Visits
  POST /api/interests/<id>/visits         buyer proposes 1-3 times
  POST /api/visits/<id>/confirm           seller picks one time
  POST /api/visits/<id>/decline           seller asks for other times
  POST /api/visits/<id>/cancel            either side cancels
Chat
  GET/POST /api/interests/<id>/messages
Saved searches
  GET/POST /api/saved-searches, PUT/DELETE /api/saved-searches/<id>,
  GET /api/saved-searches/<id>/matches
Price changes
  PUT /api/listings/<id>/price
"""
import json
import re
from datetime import datetime

from flask import Blueprint, jsonify, request

from db.sqlite_db import db
from utils import leads as L
from utils import settings
from utils import offers as O
from utils import access as A
from utils.notifications import create_notification
from utils.security import token_required

leads_bp = Blueprint("leads", __name__)

MAX_SAVED_SEARCHES = 20
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _body():
    return request.get_json(silent=True) or {}


def _normalize_phone(phone):
    if not phone:
        return ""
    cleaned = "".join(c for c in str(phone) if c.isdigit() or c == "+").strip()
    if cleaned.startswith("+265"):
        return "0" + cleaned[4:]
    if cleaned.startswith("265"):
        return "0" + cleaned[3:]
    return cleaned


def _load_lead(interest_id, user, roles=("buyer", "seller")):
    """(interest, role, error_response)."""
    interest = L.get_interest(interest_id)
    if not interest:
        return None, None, (jsonify({"error": "Interest not found"}), 404)
    role = None
    if interest["seller_id"] == user.id and "seller" in roles:
        role = "seller"
    elif interest["buyer_id"] == user.id and "buyer" in roles:
        role = "buyer"
    elif "seller" in roles and A.can(user.id, "inquiries", listing=L.get_listing(interest["listing_id"]) or {}):
        role = "seller"  # a helper or company colleague answering for the owner
    if role is None:
        return None, None, (jsonify({"error": "Unauthorized"}), 403)
    return interest, role, None


def _seller_side(listing):
    """How the buyer should refer to the selling side: 'Kumwamba Estates' on a
    company listing, otherwise 'The owner'."""
    face = A.listing_face(listing)
    return face["org"]["name"] if face else "The owner"


def _unread(interest_id, user_id):
    rows = db.select("messages", columns="COUNT(*) AS n",
                     eq={"interest_id": interest_id, "receiver_id": user_id, "is_read": 0})
    return rows[0]["n"] if rows else 0


def _last_message(interest_id, viewer_id):
    """Newest chat message, for the conversation list preview."""
    rows = db.select("messages", columns="message, sender_id, created_at",
                     eq={"interest_id": interest_id}, order="created_at DESC, id DESC LIMIT 1")
    if not rows:
        return None
    row = rows[0]
    return {"text": row.get("message") or "", "created_at": row.get("created_at"),
            "is_mine": row["sender_id"] == viewer_id}


def _lead_payload(interest, viewer_id, role):
    """One lead as either side sees it. The owner's phone and email are only
    included for the buyer once the owner has accepted (contact_shared)."""
    listing = L.get_listing(interest["listing_id"]) or {}
    buyer = L.get_user(interest["buyer_id"]) or {}
    seller = L.get_user(interest["seller_id"]) or {}
    lead_status = L.lead_status_of(interest)
    visits = L.visits_for(interest["id"])
    open_visit = next((v for v in visits if v["status"] in ("requested", "confirmed")), None)
    tx = None
    if interest.get("transaction_id"):
        rows = db.select("transactions", eq={"id": interest["transaction_id"]})
        tx = rows[0] if rows else None
    shared = interest.get("status") == "contact_shared"
    payload = {
        "id": interest["id"],
        "listing_id": interest["listing_id"],
        "plot_id": listing.get("plot_id"),
        "listing_title": listing.get("title") or "Unknown",
        "listing_price": listing.get("asking_price"),
        "listing_type": listing.get("listing_type"),
        "listing_location": listing.get("location"),
        "listing_status": listing.get("status"),
        "org_id": listing.get("org_id"),
        "parcelId": f"MLW-{listing.get('plot_id', '')}" if listing else "Unknown",
        "buyer_id": interest["buyer_id"],
        "seller_id": interest["seller_id"],
        "message": interest.get("message") or "",
        "status": interest.get("status") or "pending_consent",
        "contact_shared": shared,
        "lead_status": lead_status,
        "lead_label": L.LEAD_LABELS[lead_status],
        "wants_visit": bool(interest.get("wants_visit")),
        "visits": visits,
        "open_visit": open_visit,
        "transaction_id": interest.get("transaction_id"),
        "transaction_status": tx.get("status") if tx else None,
        # a helper reads the owner's inbox for this enquiry
        "unread_messages": _unread(interest["id"], viewer_id if role == "buyer" else interest["seller_id"]),
        "last_message": _last_message(interest["id"], viewer_id),
        "requestedAt": interest.get("created_at") or "",
        "last_activity_at": interest.get("last_activity_at") or interest.get("updated_at") or interest.get("created_at"),
        "role": role,
        "offers": O.for_interest(interest["id"], viewer_id),
    }
    if role == "seller" and viewer_id != interest["seller_id"]:
        # Someone answering for the owner sees whose plot it is
        payload["acting_for"] = {"owner_id": interest["seller_id"], "owner_name": seller.get("full_name") or "The owner",
                                 "org": A.org_brief(listing.get("org_id"))}
    if role == "seller":
        payload.update({
            "buyerName": interest.get("contact_name") or buyer.get("full_name") or "Unknown",
            "buyerPhone": interest.get("contact_phone") or buyer.get("phone") or "",
            "buyerEmail": interest.get("contact_email") or buyer.get("email") or "",
            "buyerAccountName": buyer.get("full_name"),
            "buyerIdentityVerified": buyer.get("identity_status") == "verified",
            "seller_note": interest.get("seller_note") or "",
        })
    else:
        face = A.listing_face(listing)
        if face:
            # A company listing: the buyer deals with the company and its agent, not the land owner
            payload.update({
                "sellerName": face["label"],
                "sellerIdentityVerified": True,
                "sellerPhone": (face["phone"] or "") if shared else "",
                "sellerEmail": (face["email"] or "") if shared else "",
                "seller_org": face["org"],
                "seller_agent": face["agent_name"],
            })
        else:
            payload.update({
                "sellerName": settings.display_name(interest["seller_id"], seller.get("full_name")) or "Unknown",
                "sellerIdentityVerified": seller.get("identity_status") == "verified",
                "sellerPhone": seller.get("phone", "") if shared else "",
                "sellerEmail": seller.get("email", "") if shared else "",
            })
    return payload


def _seller_leads(user_id):
    rows = db.select("buyer_interests", eq={"seller_id": user_id}, order="created_at DESC")
    managed = A.managed_listing_ids(user_id, "inquiries")
    if managed:
        marks = ",".join("?" * len(managed))
        conn = L.connect()
        try:
            extra = conn.execute(f"SELECT * FROM buyer_interests WHERE listing_id IN ({marks}) AND seller_id != ?",
                                 (*managed, user_id)).fetchall()
        finally:
            conn.close()
        rows = sorted(list(rows) + [dict(r) for r in extra], key=lambda r: r.get("created_at") or "", reverse=True)
    return [_lead_payload(row, user_id, "seller") for row in rows]


# ──────────────────────────────────────────────────────
# Contact form
# ──────────────────────────────────────────────────────

@leads_bp.route("/api/listings/<int:listing_id>/interest", methods=["POST"])
@token_required
def register_interest(current_user, listing_id):
    """Buyer contact form: name, phone, email, message, optional site visit."""
    listing = L.get_listing(listing_id)
    if not listing:
        return jsonify({"error": "Listing not found"}), 404
    if listing.get("status") != "active":
        return jsonify({"error": "This listing is no longer on the market"}), 409
    if listing["user_id"] == current_user.id:
        return jsonify({"error": "Cannot express interest in your own listing"}), 400

    existing = db.select("buyer_interests", eq={"listing_id": listing_id, "buyer_id": current_user.id})
    if existing:
        return jsonify({
            "error": "You have already contacted the owner about this listing",
            "interest_id": existing[0]["id"],
        }), 400

    data = _body()
    user = L.get_user(current_user.id) or {}
    name = (data.get("contact_name") or user.get("full_name") or "").strip()[:120]
    phone = _normalize_phone(data.get("contact_phone") or user.get("phone"))
    email = (data.get("contact_email") or user.get("email") or "").strip()[:200]
    message = (data.get("message") or "").strip()[:1000]
    if not name:
        return jsonify({"error": "Please enter your name"}), 400
    if len(re.sub(r"\D", "", phone)) < 7:
        return jsonify({"error": "Please enter a valid phone number"}), 400
    if email and not EMAIL_RE.match(email):
        return jsonify({"error": "Please enter a valid email address"}), 400
    if not message:
        message = "Hello, I am interested in this plot. Is it still available?"

    wants_visit = bool(data.get("wants_visit"))
    slots = None
    if wants_visit and data.get("visit_slots"):
        slots, error = L.clean_slots(data.get("visit_slots"))
        if error:
            return jsonify({"error": error}), 400

    now = L.now_iso()
    interest = db.insert("buyer_interests", {
        "listing_id": listing_id,
        "buyer_id": current_user.id,
        "seller_id": listing["user_id"],
        "message": message,
        "status": "pending_consent",
        "lead_status": "new",
        "contact_name": name,
        "contact_phone": phone,
        "contact_email": email or None,
        "wants_visit": 1 if wants_visit else 0,
        "created_at": now,
        "updated_at": now,
        "last_activity_at": now,
    })
    if not interest:
        return jsonify({"error": "Failed to register interest"}), 500

    title = listing.get("title") or "your listing"
    visit_text = " They would like to visit." if wants_visit else ""
    for uid in A.responders(listing):
        L.notify(
            uid, "interest", "New enquiry about your listing" if uid == listing["user_id"] else f"New enquiry about {title}",
            f"{name} is interested in {title}.{visit_text}",
            link=f"{L.LEADS_LINK}?c={interest['id']}",
            sms=f"LandLock: new enquiry about {title} from {name}. Open LandLock to reply.",
        )
    if slots:
        L.create_visit(interest, slots, data.get("visit_note"), current_user.id)

    return jsonify(_lead_payload(L.get_interest(interest["id"]), current_user.id, "buyer")), 201


# ──────────────────────────────────────────────────────
# Inbox
# ──────────────────────────────────────────────────────

@leads_bp.route("/api/leads", methods=["GET"])
@token_required
def list_leads(current_user):
    L.run_periodic_jobs()
    leads = _seller_leads(current_user.id)
    counts = {status: 0 for status in L.LEAD_STATUSES}
    for lead in leads:
        counts[lead["lead_status"]] += 1
    wanted = request.args.get("status")
    if wanted in L.LEAD_STATUSES:
        leads = [lead for lead in leads if lead["lead_status"] == wanted]
    return jsonify({
        "leads": leads,
        "counts": counts,
        "statuses": [{"value": s, "label": L.LEAD_LABELS[s]} for s in L.LEAD_STATUSES],
    })


@leads_bp.route("/api/interests", methods=["GET"])
@token_required
def get_buyer_interests(current_user):
    """Seller view, kept for the Transactions page (list shape)."""
    return jsonify(_seller_leads(current_user.id))


@leads_bp.route("/api/interests/my", methods=["GET"])
@token_required
def get_my_interests(current_user):
    rows = db.select("buyer_interests", eq={"buyer_id": current_user.id}, order="created_at DESC")
    return jsonify([_lead_payload(row, current_user.id, "buyer") for row in rows])


@leads_bp.route("/api/leads/<int:interest_id>", methods=["GET"])
@token_required
def get_lead(current_user, interest_id):
    interest, role, error = _load_lead(interest_id, current_user)
    if error:
        return error
    return jsonify(_lead_payload(interest, current_user.id, role))


@leads_bp.route("/api/leads/<int:interest_id>/status", methods=["PUT"])
@token_required
def update_lead_status(current_user, interest_id):
    interest, _, error = _load_lead(interest_id, current_user, roles=("seller",))
    if error:
        return error
    data = _body()
    new_status = data.get("lead_status")
    if new_status not in L.LEAD_STATUSES:
        return jsonify({"error": f"lead_status must be one of: {', '.join(L.LEAD_STATUSES)}"}), 400
    fields = {"lead_status": new_status}
    if "seller_note" in data:
        fields["seller_note"] = (data.get("seller_note") or "").strip()[:1000] or None
    L.update_interest(interest_id, **fields)
    return jsonify(_lead_payload(L.get_interest(interest_id), current_user.id, "seller"))


def _seed_chat(interest):
    """Put the buyer's first message at the top of the chat."""
    if db.select("messages", columns="id", eq={"interest_id": interest["id"]}):
        return
    if not interest.get("message"):
        return
    db.insert("messages", {
        "interest_id": interest["id"],
        "sender_id": interest["buyer_id"],
        "receiver_id": interest["seller_id"],
        "message": interest["message"],
        "message_type": "text",
        "is_read": 1,
        "created_at": interest.get("created_at") or L.now_iso(),
    })


def _share_contact(interest):
    """Owner accepted: share contact details, open the chat, tell the buyer."""
    if interest.get("status") == "contact_shared":
        return interest
    interest = L.update_interest(interest["id"], status="contact_shared")
    interest = L.set_lead_status(interest, "contacted")
    _seed_chat(interest)
    listing = L.get_listing(interest["listing_id"]) or {}
    title = listing.get("title") or "the plot"
    if A.listing_face(listing):
        side = _seller_side(listing)
        title_, text = f"{side} replied", f"{side} shared their contact details about {title}. You can now chat or call."
        sms = f"LandLock: {side} accepted your enquiry about {title}. Open LandLock to chat."
    else:
        title_, text = "The owner replied", f"The owner of {title} shared their contact details. You can now chat or call."
        sms = f"LandLock: the owner of {title} accepted your enquiry. Open LandLock to chat."
    L.notify(interest["buyer_id"], "interest", title_, text, link=f"/chat/{interest['id']}", sms=sms)
    return interest


@leads_bp.route("/api/interests/<int:interest_id>/approve", methods=["POST"])
@token_required
def approve_interest(current_user, interest_id):
    interest, _, error = _load_lead(interest_id, current_user, roles=("seller",))
    if error:
        return error
    _share_contact(interest)
    return jsonify({"message": "Contact information shared successfully"})


@leads_bp.route("/api/interests/<int:interest_id>/reject", methods=["POST"])
@token_required
def reject_interest(current_user, interest_id):
    interest, _, error = _load_lead(interest_id, current_user, roles=("seller",))
    if error:
        return error
    L.update_interest(interest_id, status="rejected", lead_status="closed")
    for visit in L.visits_for(interest_id):
        if visit["status"] in ("requested", "confirmed"):
            db.update("visit_requests", {"status": "cancelled", "updated_at": L.now_iso()}, eq={"id": visit["id"]})
    listing = L.get_listing(interest["listing_id"]) or {}
    L.notify(
        interest["buyer_id"], "interest", "Enquiry declined",
        (f"{_seller_side(listing)} is not taking your enquiry about {listing.get('title') or 'the plot'} further."
         if A.listing_face(listing) else
         f"The owner of {listing.get('title') or 'the plot'} is not taking this enquiry further."),
        link="/marketplace",
    )
    return jsonify({"message": "Interest rejected successfully"})


@leads_bp.route("/api/leads/<int:interest_id>/sale-prefill", methods=["GET"])
@token_required
def sale_prefill(current_user, interest_id):
    interest, _, error = _load_lead(interest_id, current_user, roles=("seller",))
    if error:
        return error
    if interest["seller_id"] != current_user.id:
        return jsonify({"error": "Only the owner can start the sale"}), 403
    listing = L.get_listing(interest["listing_id"]) or {}
    if listing.get("listing_type") != "sale":
        return jsonify({"error": "Start sale is only for listings that are for sale"}), 400
    if L.lead_status_of(interest) in L.FINAL_STATUSES:
        return jsonify({"error": "This lead is already sold or closed"}), 400
    buyer = L.get_user(interest["buyer_id"]) or {}
    return jsonify({
        "interest_id": interest["id"],
        "plot_id": listing.get("plot_id"),
        "parcel_id": f"MLW-{listing.get('plot_id')}",
        "listing_title": listing.get("title"),
        # An accepted offer sets the price; otherwise start from the asking price
        "amount": (O.accepted_for_interest(interest["id"]) or {}).get("agreed_amount") or listing.get("asking_price"),
        "buyer_id": buyer.get("id"),
        "buyer_name": buyer.get("full_name") or interest.get("contact_name"),
        # The sale is registered against the buyer's LandLock account,
        # so this is the account phone, not the one typed in the form.
        "buyer_phone": buyer.get("phone") or "",
        "transaction_id": interest.get("transaction_id"),
    })


# ──────────────────────────────────────────────────────
# Site visits
# ──────────────────────────────────────────────────────

@leads_bp.route("/api/interests/<int:interest_id>/visits", methods=["POST"])
@token_required
def request_visit(current_user, interest_id):
    interest, _, error = _load_lead(interest_id, current_user, roles=("buyer",))
    if error:
        return error
    if interest.get("status") == "rejected" or L.lead_status_of(interest) in L.FINAL_STATUSES:
        return jsonify({"error": "This enquiry is closed"}), 400
    data = _body()
    slots, slot_error = L.clean_slots(data.get("slots"))
    if slot_error:
        return jsonify({"error": slot_error}), 400
    visit = L.create_visit(interest, slots, data.get("note"), current_user.id)
    return jsonify(visit), 201


def _load_visit(visit_id, user, roles):
    rows = db.select("visit_requests", eq={"id": visit_id})
    if not rows:
        return None, None, None, (jsonify({"error": "Visit request not found"}), 404)
    interest, role, error = _load_lead(rows[0]["interest_id"], user, roles=roles)
    if error:
        return None, None, None, error
    return L.visit_dict(rows[0]), interest, role, None


@leads_bp.route("/api/visits/<int:visit_id>/confirm", methods=["POST"])
@token_required
def confirm_visit(current_user, visit_id):
    visit, interest, _, error = _load_visit(visit_id, current_user, ("seller",))
    if error:
        return error
    if visit["status"] != "requested":
        return jsonify({"error": "This visit request is no longer open"}), 400
    slot = L.parse_slot(_body().get("slot"))
    if slot not in visit["proposed_slots"]:
        return jsonify({"error": "Pick one of the times the buyer proposed"}), 400
    if datetime.fromisoformat(slot) <= datetime.now():
        return jsonify({"error": "That time has already passed. Ask the buyer for new times."}), 400
    db.update("visit_requests", {
        "status": "confirmed", "confirmed_slot": slot,
        "seller_note": (_body().get("note") or "").strip()[:500] or None,
        "updated_at": L.now_iso(),
    }, eq={"id": visit_id})
    # Agreeing to meet means agreeing to be contacted.
    interest = _share_contact(interest)
    L.set_lead_status(L.get_interest(interest["id"]), "visit_booked")
    listing = L.get_listing(interest["listing_id"]) or {}
    when = L.format_slot(slot)
    L.notify(
        interest["buyer_id"], "visit", "Site visit confirmed",
        f"Your visit to {listing.get('title') or 'the plot'} is confirmed for {when}.",
        link=f"/plots/{listing.get('plot_id')}",
        sms=f"LandLock: your visit to {listing.get('title') or 'the plot'} is confirmed for {when}.",
    )
    L.run_periodic_jobs(force=True)  # a visit within 24h gets its reminder now
    return jsonify(L.visit_dict(db.select("visit_requests", eq={"id": visit_id})[0]))


@leads_bp.route("/api/visits/<int:visit_id>/decline", methods=["POST"])
@token_required
def decline_visit(current_user, visit_id):
    visit, interest, _, error = _load_visit(visit_id, current_user, ("seller",))
    if error:
        return error
    if visit["status"] != "requested":
        return jsonify({"error": "This visit request is no longer open"}), 400
    note = (_body().get("note") or "").strip()[:500]
    db.update("visit_requests", {"status": "declined", "seller_note": note or None,
                                 "updated_at": L.now_iso()}, eq={"id": visit_id})
    L.update_interest(interest["id"])
    listing = L.get_listing(interest["listing_id"]) or {}
    L.notify(
        interest["buyer_id"], "visit", "Please suggest other visit times",
        (f"{_seller_side(listing)} can't make those times for {listing.get('title') or 'the plot'}."
         if A.listing_face(listing) else f"The owner of {listing.get('title') or 'the plot'} can't make those times.")
        + (f" Note: {note}" if note else "") + " You can propose new ones on the plot page.",
        link=f"/plots/{listing.get('plot_id')}",
    )
    return jsonify(L.visit_dict(db.select("visit_requests", eq={"id": visit_id})[0]))


@leads_bp.route("/api/visits/<int:visit_id>/cancel", methods=["POST"])
@token_required
def cancel_visit(current_user, visit_id):
    visit, interest, role, error = _load_visit(visit_id, current_user, ("buyer", "seller"))
    if error:
        return error
    if visit["status"] not in ("requested", "confirmed"):
        return jsonify({"error": "This visit is not open"}), 400
    db.update("visit_requests", {"status": "cancelled", "updated_at": L.now_iso()}, eq={"id": visit_id})
    if L.lead_status_of(interest) == "visit_booked":
        L.set_lead_status(interest, "contacted", force=True)
    else:
        L.update_interest(interest["id"])
    listing = L.get_listing(interest["listing_id"]) or {}
    others = A.responders(listing) if role == "buyer" else {interest["buyer_id"]}
    who = "The buyer" if role == "buyer" else _seller_side(listing)
    for other in others - {current_user.id}:
        L.notify(
            other, "visit", "Site visit cancelled",
            f"{who} cancelled the site visit for {listing.get('title') or 'the plot'}.",
            link=L.LEADS_LINK if role == "buyer" else f"/plots/{listing.get('plot_id')}",
        )
    return jsonify(L.visit_dict(db.select("visit_requests", eq={"id": visit_id})[0]))


# ──────────────────────────────────────────────────────
# Chat (moved from app.py, same rules: only after the owner accepted)
# ──────────────────────────────────────────────────────

@leads_bp.route("/api/interests/<int:interest_id>/messages", methods=["GET"])
@token_required
def get_messages(current_user, interest_id):
    interest, role, error = _load_lead(interest_id, current_user)
    if error:
        return error
    if interest["status"] != "contact_shared":
        return jsonify({"error": "Interest must be approved before accessing messages"}), 403
    inbox = current_user.id if role == "buyer" else interest["seller_id"]

    messages = db.select("messages", eq={"interest_id": interest_id}, order="created_at ASC")
    face = A.listing_face(L.get_listing(interest["listing_id"]) or {})
    names = {}
    result = []
    for msg in messages:
        if msg["sender_id"] not in names:
            sender = L.get_user(msg["sender_id"])
            names[msg["sender_id"]] = sender.get("full_name", "Unknown") if sender else "Unknown"
            if face and msg["sender_id"] != interest["buyer_id"]:
                names[msg["sender_id"]] += f" · {face['org']['name']}"
        result.append({
            "id": msg["id"],
            "interest_id": msg["interest_id"],
            "sender_id": msg["sender_id"],
            "senderName": names[msg["sender_id"]],
            "receiver_id": msg["receiver_id"],
            "message": msg.get("message", ""),
            "message_type": msg.get("message_type", "text"),
            "is_read": msg.get("is_read", 0),
            "created_at": msg.get("created_at", ""),
            "isMine": msg["sender_id"] == current_user.id,
        })
    db.update("messages", {"is_read": 1},
              eq={"interest_id": interest_id, "receiver_id": inbox, "is_read": 0})
    return jsonify(result)


@leads_bp.route("/api/interests/<int:interest_id>/messages", methods=["POST"])
@token_required
def send_message(current_user, interest_id):
    interest, role, error = _load_lead(interest_id, current_user)
    if error:
        return error
    if interest["status"] != "contact_shared":
        return jsonify({"error": "Interest must be approved before sending messages"}), 400
    data = _body()
    text = (data.get("message") or "").strip()
    if not text:
        return jsonify({"error": "Message cannot be empty"}), 400
    receiver_id = interest["seller_id"] if role == "buyer" else interest["buyer_id"]
    message = db.insert("messages", {
        "interest_id": interest_id,
        "sender_id": current_user.id,
        "receiver_id": receiver_id,
        "message": text[:2000],
        "message_type": data.get("message_type", "text"),
        "is_read": 0,
        "created_at": datetime.now().isoformat(),
    })
    if not message:
        return jsonify({"error": "Failed to send message"}), 500
    L.update_interest(interest_id)
    if role == "seller":
        L.set_lead_status(L.get_interest(interest_id), "contacted")
    else:
        # The selling side hears about it in the app (not by SMS: chats can be busy)
        listing = L.get_listing(interest["listing_id"]) or {}
        for uid in A.responders(listing) - {current_user.id}:
            create_notification(user_id=uid, type_="interest",
                                title=f"New message about {listing.get('title') or 'your listing'}",
                                message=f"{current_user.full_name or 'The buyer'}: {text[:140]}",
                                link=f"{L.LEADS_LINK}?c={interest_id}")
    return jsonify(message), 201


# ──────────────────────────────────────────────────────
# Saved searches
# ──────────────────────────────────────────────────────

def _search_payload(row, user_id, with_count=True):
    filters = L.load_filters(row)
    payload = {
        "id": row["id"],
        "name": row["name"],
        "filters": filters,
        "description": L.describe_filters(filters),
        "alert_in_app": bool(row.get("alert_in_app")),
        "alert_sms": bool(row.get("alert_sms")),
        "created_at": row.get("created_at"),
    }
    if with_count:
        payload["match_count"] = len(L.matching_listings(filters, user_id))
    return payload


def _own_search(search_id, user):
    rows = db.select("saved_searches", eq={"id": search_id, "user_id": user.id})
    return rows[0] if rows else None


@leads_bp.route("/api/saved-searches", methods=["GET"])
@token_required
def list_saved_searches(current_user):
    rows = db.select("saved_searches", eq={"user_id": current_user.id}, order="created_at DESC")
    return jsonify([_search_payload(row, current_user.id) for row in rows])


@leads_bp.route("/api/saved-searches", methods=["POST"])
@token_required
def create_saved_search(current_user):
    data = _body()
    try:
        filters = L.normalize_filters(data.get("filters"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    existing = db.select("saved_searches", eq={"user_id": current_user.id})
    if len(existing) >= MAX_SAVED_SEARCHES:
        return jsonify({"error": f"You can keep up to {MAX_SAVED_SEARCHES} saved searches"}), 400
    for row in existing:
        if L.load_filters(row) == filters:
            return jsonify({"error": "You already saved this search", "id": row["id"]}), 409
    name = (data.get("name") or "").strip()[:80] or L.describe_filters(filters)
    now = L.now_iso()
    row = db.insert("saved_searches", {
        "user_id": current_user.id,
        "name": name,
        "filters": json.dumps(filters),
        "alert_in_app": 0 if data.get("alert_in_app") is False else 1,
        "alert_sms": 1 if data.get("alert_sms") else 0,
        "created_at": now,
        "updated_at": now,
    })
    return jsonify(_search_payload(row, current_user.id)), 201


@leads_bp.route("/api/saved-searches/<int:search_id>", methods=["PUT"])
@token_required
def update_saved_search(current_user, search_id):
    row = _own_search(search_id, current_user)
    if not row:
        return jsonify({"error": "Saved search not found"}), 404
    data = _body()
    fields = {"updated_at": L.now_iso()}
    if "name" in data:
        name = (data.get("name") or "").strip()[:80]
        if not name:
            return jsonify({"error": "Name cannot be empty"}), 400
        fields["name"] = name
    if "filters" in data:
        try:
            fields["filters"] = json.dumps(L.normalize_filters(data.get("filters")))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
    for key in ("alert_in_app", "alert_sms"):
        if key in data:
            fields[key] = 1 if data.get(key) else 0
    db.update("saved_searches", fields, eq={"id": search_id})
    return jsonify(_search_payload(db.select("saved_searches", eq={"id": search_id})[0], current_user.id))


@leads_bp.route("/api/saved-searches/<int:search_id>", methods=["DELETE"])
@token_required
def delete_saved_search(current_user, search_id):
    if not _own_search(search_id, current_user):
        return jsonify({"error": "Saved search not found"}), 404
    db.delete("saved_search_alerts", eq={"search_id": search_id})
    db.delete("saved_searches", eq={"id": search_id})
    return jsonify({"message": "Saved search deleted"})


@leads_bp.route("/api/saved-searches/<int:search_id>/matches", methods=["GET"])
@token_required
def saved_search_matches(current_user, search_id):
    from routes.marketplace import _card, _connect, _cover_images
    row = _own_search(search_id, current_user)
    if not row:
        return jsonify({"error": "Saved search not found"}), 404
    matches = L.matching_listings(L.load_filters(row), current_user.id)
    conn = _connect()
    try:
        covers = _cover_images(conn, [m["listing_id"] for m in matches])
    finally:
        conn.close()
    return jsonify({
        "search": _search_payload(row, current_user.id, with_count=False),
        "results": [_card(m, covers.get(m["listing_id"])) for m in matches],
    })


# ──────────────────────────────────────────────────────
# Owner price change (drives price-drop alerts)
# ──────────────────────────────────────────────────────

@leads_bp.route("/api/listings/<int:listing_id>/price", methods=["PUT"])
@token_required
def change_listing_price(current_user, listing_id):
    listing = L.get_listing(listing_id)
    if not listing:
        return jsonify({"error": "Listing not found"}), 404
    acting = A.can(current_user.id, "edit", listing=listing)
    if not acting:
        return jsonify({"error": "You can only change the price of your own listing"}), 403
    if listing.get("status") != "active":
        return jsonify({"error": "Only active listings can be repriced"}), 400
    try:
        new_price = float(_body().get("asking_price"))
    except (TypeError, ValueError):
        return jsonify({"error": "asking_price must be a number"}), 400
    if new_price <= 0:
        return jsonify({"error": "asking_price must be more than zero"}), 400
    old_price = listing.get("asking_price")
    if old_price is not None and float(old_price) == new_price:
        return jsonify({**listing, "price_drop": False})

    now = L.now_iso()
    db.update("land_listings", {"asking_price": new_price, "updated_at": now}, eq={"id": listing_id})
    db.insert("listing_price_changes", {
        "listing_id": listing_id, "old_price": old_price, "new_price": new_price,
        "changed_by": current_user.id, "created_at": now,
    })
    dropped = old_price is not None and new_price < float(old_price)
    A.audit(current_user.id, "price_changed", "listing", listing_id, acting, plot_id=listing.get("plot_id"),
            detail=f"MK {float(old_price or 0):,.0f} to MK {new_price:,.0f}")
    if dropped:
        L.alert_price_drop(listing_id, float(old_price))
        # People who saved this plot hear about it too.
        for fav in db.select("favorites", eq={"listing_id": listing_id}):
            if fav["user_id"] == current_user.id:
                continue
            create_notification(
                user_id=fav["user_id"], type_="search_alert", title="Price drop on a saved plot",
                message=f"{listing.get('title') or 'A plot you saved'} is now MK {new_price:,.0f} "
                        f"(was MK {float(old_price):,.0f}).",
                link=f"/plots/{listing.get('plot_id')}",
            )
    updated = L.get_listing(listing_id)
    return jsonify({**updated, "price_drop": dropped})
