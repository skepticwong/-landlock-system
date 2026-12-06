# backend/utils/offers.py
"""
Offers on land for sale (FR-6).

How an offer moves
  pending    the buyer offered; waiting on the owner
  countered  the owner answered with another price; waiting on the buyer
  accepted   both agreed on a price (agreed_amount). The owner then starts
             the sale, which runs through the usual buyer/witness/chief
             approvals; the offer keeps the transaction_id.
  sold       that sale completed
  declined / withdrawn / expired / cancelled   closed

  - One counter at a time: the owner counters, then the buyer accepts,
    declines or changes their offer (which goes back to pending).
  - A buyer has at most one live offer per listing, and can make at most
    `max_offers_per_day` new offers a day (system setting).
  - Open offers expire after `offer_expiry_days` without an answer.
  - While a listing has a live offer it shows "Under offer". Accepting one
    offer declines the other open offers on that listing.
  - Every step is kept in offer_events, so both sides see the full history.
"""
from datetime import datetime, timedelta

from db import sqlite_db
from utils import access as A
from utils import leads as L
from utils import settings

OPEN = ("pending", "countered")
LIVE = ("pending", "countered", "accepted")
CLOSED = ("declined", "withdrawn", "expired", "cancelled", "sold")
LABELS = {
    "pending": "Waiting for the owner",
    "countered": "Owner countered",
    "accepted": "Accepted",
    "sold": "Sold",
    "declined": "Declined",
    "withdrawn": "Withdrawn",
    "expired": "Expired",
    "cancelled": "Cancelled",
}
OFFERS_LINK = "/leads"


class Refused(Exception):
    def __init__(self, message, status=400, **extra):
        super().__init__(message)
        self.status = status
        self.extra = extra


def _rows(sql, params=()):
    conn = L.connect()
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def _write(sql, params=()):
    conn = sqlite_db.get_db_connection()
    try:
        cursor = conn.execute(sql, params)
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def _update(offer_id, **fields):
    fields["updated_at"] = L.now_iso()
    cols = ", ".join(f"{k} = ?" for k in fields)
    _write(f"UPDATE offers SET {cols} WHERE id = ?", (*fields.values(), offer_id))
    return get(offer_id)


def _event(offer_id, actor_id, action, amount=None, note=None):
    _write("INSERT INTO offer_events (offer_id, actor_id, action, amount, note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
           (offer_id, actor_id, action, amount, note, L.now_iso()))


def _expiry():
    return (datetime.now() + timedelta(days=settings.get("offer_expiry_days"))).isoformat(timespec="seconds")


def money(value):
    return f"MK {float(value or 0):,.0f}"


def get(offer_id):
    rows = _rows("SELECT * FROM offers WHERE id = ?", (offer_id,))
    return rows[0] if rows else None


def tick():
    """Expire open offers nobody answered in time."""
    now = L.now_iso()
    for offer in _rows("SELECT * FROM offers WHERE status IN ('pending', 'countered') AND expires_at < ?", (now,)):
        _update(offer["id"], status="expired")
        _event(offer["id"], None, "expired")
        title = _title(offer)
        for user_id in (offer["buyer_id"], offer["seller_id"]):
            _tell(offer, user_id, "offer", "Offer expired",
                     f"The offer of {money(offer['amount'])} on {title} expired without an answer.", OFFERS_LINK)


def _tell(offer, target, *args, **kwargs):
    """Notify one side of an offer. The selling side is the owner plus whoever
    answers for them (helpers, and on a company listing its agent and managers)."""
    if target == offer["seller_id"]:
        ids = A.responders(L.get_listing(offer["listing_id"]) or {"user_id": target}) or {target}
    else:
        ids = {target}
    for uid in ids:
        L.notify(uid, *args, **kwargs)


def _title(offer):
    listing = L.get_listing(offer["listing_id"]) or {}
    return listing.get("title") or f"Plot {offer.get('plot_id') or ''}".strip()


def _clean_amount(value, field="amount"):
    try:
        amount = float(value)
    except (TypeError, ValueError):
        raise Refused(f"Enter the {field} in MK")
    if amount <= 0:
        raise Refused(f"Enter the {field} in MK")
    if amount > 10_000_000_000:
        raise Refused("That amount is too large")
    return round(amount, 2)


def _clean_date(value):
    if not value:
        return None
    try:
        day = datetime.fromisoformat(str(value)[:10]).date()
    except ValueError:
        raise Refused("Pick a completion date")
    if day < datetime.now().date():
        raise Refused("The completion date cannot be in the past")
    return day.isoformat()


def live_offer_on_listing(listing_id):
    """The listing's accepted offer, else its newest open one, else None."""
    rows = _rows("SELECT * FROM offers WHERE listing_id = ? AND status IN ('pending', 'countered', 'accepted') "
                 "ORDER BY CASE status WHEN 'accepted' THEN 0 ELSE 1 END, created_at DESC", (listing_id,))
    return rows[0] if rows else None


def under_offer_ids(listing_ids):
    ids = [int(i) for i in listing_ids if i]
    if not ids:
        return set()
    marks = ",".join("?" * len(ids))
    rows = _rows(f"SELECT DISTINCT listing_id FROM offers WHERE status IN ('pending', 'countered', 'accepted') "
                 f"AND listing_id IN ({marks})", ids)
    return {r["listing_id"] for r in rows}


def _interest_for(listing, buyer, amount):
    """The buyer's lead on this listing, made now if they never sent the contact form."""
    rows = _rows("SELECT * FROM buyer_interests WHERE listing_id = ? AND buyer_id = ?", (listing["id"], buyer["id"]))
    if rows:
        return rows[0]
    now = L.now_iso()
    interest_id = _write(
        "INSERT INTO buyer_interests (listing_id, buyer_id, seller_id, message, status, lead_status, contact_name, "
        "contact_phone, contact_email, wants_visit, created_at, updated_at, last_activity_at) "
        "VALUES (?, ?, ?, ?, 'pending_consent', 'new', ?, ?, ?, 0, ?, ?, ?)",
        (listing["id"], buyer["id"], listing["user_id"], f"I would like to offer {money(amount)} for this plot.",
         buyer.get("full_name"), buyer.get("phone"), buyer.get("email"), now, now, now))
    return L.get_interest(interest_id)


def make_offer(listing_id, buyer_id, data):
    tick()
    listing = L.get_listing(listing_id)
    if not listing or listing.get("status") != "active":
        raise Refused("This listing is no longer on the market", 409)
    if (listing.get("listing_type") or "sale") != "sale":
        raise Refused("Offers are for land that is for sale. For a lease, message the owner.")
    if listing["user_id"] == buyer_id:
        raise Refused("You cannot make an offer on your own listing")
    mine = _rows("SELECT id FROM offers WHERE listing_id = ? AND buyer_id = ? AND status IN "
                 "('pending', 'countered', 'accepted')", (listing_id, buyer_id))
    if mine:
        raise Refused("You already have an offer on this plot. Change that offer instead.", 409, offer_id=mine[0]["id"])
    if _rows("SELECT id FROM offers WHERE listing_id = ? AND status = 'accepted'", (listing_id,)):
        raise Refused("The owner has already accepted another offer on this plot", 409)
    since = (datetime.now() - timedelta(days=1)).isoformat(timespec="seconds")
    today = _rows("SELECT COUNT(*) AS n FROM offers WHERE buyer_id = ? AND created_at >= ?", (buyer_id, since))[0]["n"]
    if today >= settings.get("max_offers_per_day"):
        raise Refused("You have made the most offers allowed in one day. Try again tomorrow.", 429)

    amount = _clean_amount(data.get("amount"))
    completion = _clean_date(data.get("completion_date"))
    conditions = " ".join(str(data.get("conditions") or "").split())[:500] or None
    buyer = L.get_user(buyer_id) or {"id": buyer_id}
    interest = _interest_for(listing, buyer, amount)
    now = L.now_iso()
    offer_id = _write(
        "INSERT INTO offers (listing_id, plot_id, interest_id, buyer_id, seller_id, amount, conditions, "
        "completion_date, status, expires_at, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
        (listing_id, listing.get("plot_id"), interest["id"], buyer_id, listing["user_id"], amount, conditions,
         completion, _expiry(), now, now))
    _event(offer_id, buyer_id, "offered", amount, conditions)
    L.set_lead_status(L.get_interest(interest["id"]), "offer")
    L.update_interest(interest["id"])
    title = listing.get("title") or "your plot"
    name = buyer.get("full_name") or "A buyer"
    for uid in A.responders(listing):
        L.notify(uid, "offer", "New offer on your plot" if uid == listing["user_id"] else f"New offer on {title}",
                 f"{name} offered {money(amount)} for {title}. Asking price: {money(listing.get('asking_price'))}.",
                 f"{OFFERS_LINK}?c={interest['id']}",
                 sms=f"LandLock: {name} offered {money(amount)} for {title}. Open LandLock to accept, counter or decline.")
    return get(offer_id)


def respond(offer_id, user_id, action, data):
    """accept / decline / counter (owner), accept / decline / revise / withdraw (buyer), cancel (owner, after accepting)."""
    tick()
    offer = get(offer_id)
    if not offer:
        raise Refused("Offer not found", 404)
    role = role_of(offer, user_id)
    if role is None:
        raise Refused("Offer not found", 404)
    status = offer["status"]

    note = " ".join(str(data.get("note") or "").split())[:500] or None
    title = _title(offer)
    other = offer["buyer_id"] if role == "seller" else offer["seller_id"]
    link = f"{OFFERS_LINK}?c={offer['interest_id']}" if offer.get("interest_id") else OFFERS_LINK
    who = (L.get_user(user_id) or {}).get("full_name") or ("The owner" if role == "seller" else "The buyer")
    if role == "seller" and user_id != offer["seller_id"]:
        face = A.listing_face(L.get_listing(offer["listing_id"]) or {})
        if face:
            who = f"{who} from {face['org']['name']}"

    if role == "seller" and status == "pending" and action in ("accept", "decline", "counter"):
        if action == "accept":
            return _accept(offer, user_id, offer["amount"], note, who, title, link)
        if action == "decline":
            offer = _update(offer_id, status="declined")
            _event(offer_id, user_id, "declined", None, note)
            _tell(offer, other, "offer", "Offer declined", f"{who} declined your offer of {money(offer['amount'])} for {title}.",
                     link, sms=f"LandLock: your offer for {title} was declined.")
            _lead_back(offer)
            return offer
        amount = _clean_amount(data.get("amount"), "counter price")
        if amount == offer["amount"]:
            raise Refused("That is the price they offered. Accept it instead.")
        offer = _update(offer_id, status="countered", counter_amount=amount, counter_note=note, expires_at=_expiry())
        _event(offer_id, user_id, "countered", amount, note)
        _tell(offer, other, "offer", "You got a counter-offer",
                 f"{who} answered your offer for {title} with {money(amount)}.", link,
                 sms=f"LandLock: counter-offer of {money(amount)} for {title}. Open LandLock to answer.")
        return offer

    if role == "buyer" and status == "countered" and action in ("accept", "decline"):
        if action == "accept":
            return _accept(offer, user_id, offer["counter_amount"], note, who, title, link)
        offer = _update(offer_id, status="declined")
        _event(offer_id, user_id, "declined_counter", offer["counter_amount"], note)
        _tell(offer, other, "offer", "Counter-offer declined",
                 f"{who} declined your counter-offer of {money(offer['counter_amount'])} for {title}.", link)
        _lead_back(offer)
        return offer

    if role == "buyer" and status in OPEN and action == "revise":
        amount = _clean_amount(data.get("amount"))
        conditions = data.get("conditions")
        fields = {"status": "pending", "amount": amount, "counter_amount": None, "counter_note": None,
                  "expires_at": _expiry()}
        if conditions is not None:
            fields["conditions"] = " ".join(str(conditions).split())[:500] or None
        if "completion_date" in data:
            fields["completion_date"] = _clean_date(data.get("completion_date"))
        offer = _update(offer_id, **fields)
        _event(offer_id, user_id, "revised", amount, note)
        _tell(offer, other, "offer", "Offer changed", f"{who} changed their offer for {title} to {money(amount)}.", link,
                 sms=f"LandLock: new offer of {money(amount)} for {title}. Open LandLock to answer.")
        return offer

    if role == "buyer" and action == "withdraw" and (status in OPEN or (status == "accepted" and not offer.get("transaction_id"))):
        offer = _update(offer_id, status="withdrawn")
        _event(offer_id, user_id, "withdrawn", None, note)
        _tell(offer, other, "offer", "Offer withdrawn", f"{who} withdrew their offer for {title}.", link)
        _lead_back(offer)
        return offer

    if role == "seller" and action == "cancel" and status == "accepted" and not offer.get("transaction_id"):
        offer = _update(offer_id, status="cancelled")
        _event(offer_id, user_id, "cancelled", None, note)
        _tell(offer, other, "offer", "Accepted offer cancelled",
                 f"{who} cancelled the accepted offer for {title}." + (f" Reason: {note}" if note else ""), link,
                 sms=f"LandLock: the owner cancelled the accepted offer for {title}.")
        _lead_back(offer)
        return offer

    raise Refused(f"This offer is {LABELS.get(status, status).lower()}; that step is not possible now", 409)


def _accept(offer, user_id, amount, note, who, title, link):
    if _rows("SELECT id FROM offers WHERE listing_id = ? AND status = 'accepted' AND id != ?",
             (offer["listing_id"], offer["id"])):
        raise Refused("Another offer on this plot is already accepted", 409)
    offer = _update(offer["id"], status="accepted", agreed_amount=amount, expires_at=None)
    _event(offer["id"], user_id, "accepted", amount, note)
    other = offer["buyer_id"] if user_id != offer["buyer_id"] else offer["seller_id"]
    if user_id != offer["buyer_id"]:
        _tell(offer, other, "offer", "Your offer was accepted",
                 f"{who} accepted {money(amount)} for {title}. They will now start the sale on LandLock.", link,
                 sms=f"LandLock: your offer of {money(amount)} for {title} was accepted.")
    else:
        _tell(offer, other, "offer", "Counter-offer accepted",
                 f"{who} accepted {money(amount)} for {title}. Start the sale when you are ready.", link,
                 sms=f"LandLock: {who} accepted {money(amount)} for {title}. Start the sale on LandLock.")
    # Everyone else waiting on this plot hears it is taken
    for rest in _rows("SELECT * FROM offers WHERE listing_id = ? AND id != ? AND status IN ('pending', 'countered')",
                      (offer["listing_id"], offer["id"])):
        _update(rest["id"], status="declined")
        _event(rest["id"], None, "declined", None, "The owner accepted another offer")
        L.notify(rest["buyer_id"], "offer", "Offer not taken",
                 f"The owner of {title} accepted another offer, so yours was closed.", OFFERS_LINK)
    if offer.get("interest_id"):
        interest = L.get_interest(offer["interest_id"])
        if interest:
            L.set_lead_status(interest, "offer")
    return offer


def _lead_back(offer):
    """A lead whose only offer closed goes back from Offer to Contacted."""
    interest = L.get_interest(offer["interest_id"]) if offer.get("interest_id") else None
    if not interest or L.lead_status_of(interest) != "offer" or interest.get("transaction_id"):
        return
    if _rows("SELECT id FROM offers WHERE interest_id = ? AND status IN ('pending', 'countered', 'accepted')",
             (interest["id"],)):
        return
    L.set_lead_status(interest, "contacted", force=True)


# ── Links with the sale (transactions) ────────────────────

def accepted_for_interest(interest_id):
    rows = _rows("SELECT * FROM offers WHERE interest_id = ? AND status = 'accepted' ORDER BY updated_at DESC",
                 (interest_id,)) if interest_id else []
    return rows[0] if rows else None


def on_sale_started(interest_id, transaction_id):
    offer = accepted_for_interest(interest_id)
    if offer:
        _update(offer["id"], transaction_id=transaction_id)
        _event(offer["id"], None, "sale_started")


def on_sale_completed(tx):
    rows = _rows("SELECT * FROM offers WHERE transaction_id = ?", (tx["id"],))
    for offer in rows:
        _update(offer["id"], status="sold")
        _event(offer["id"], None, "sold", offer.get("agreed_amount"))


def on_sale_rejected(tx):
    """The sale fell through: the offer stays accepted so the owner can start again or cancel it."""
    for offer in _rows("SELECT * FROM offers WHERE transaction_id = ?", (tx["id"],)):
        _update(offer["id"], transaction_id=None)
        _event(offer["id"], None, "sale_rejected")


# ── What each side sees ───────────────────────────────────

def events(offer_id):
    rows = _rows("SELECT e.*, u.full_name AS actor_name FROM offer_events e LEFT JOIN users u ON u.id = e.actor_id "
                 "WHERE e.offer_id = ? ORDER BY e.id", (offer_id,))
    return [{"action": r["action"], "amount": r["amount"], "note": r["note"], "at": r["created_at"],
             "by": "buyer" if r["actor_id"] and r["actor_id"] == _buyer_of(offer_id) else
                   "seller" if r["actor_id"] else "system", "by_name": r.get("actor_name")} for r in rows]


def _buyer_of(offer_id):
    offer = get(offer_id)
    return offer["buyer_id"] if offer else None


def waiting_on(offer):
    if offer["status"] == "pending":
        return "seller"
    if offer["status"] == "countered":
        return "buyer"
    if offer["status"] == "accepted" and not offer.get("transaction_id"):
        return "seller"
    return None


def role_of(offer, user_id):
    """seller (the owner, or someone allowed to answer offers for them), buyer, or None."""
    if user_id == offer["seller_id"]:
        return "seller"
    if user_id == offer["buyer_id"]:
        return "buyer"
    if A.can(user_id, "offers", listing=L.get_listing(offer["listing_id"]) or {}):
        return "seller"
    return None


def payload(offer, viewer_id, with_events=True):
    listing = L.get_listing(offer["listing_id"]) or {}
    role = role_of(offer, viewer_id) or "buyer"
    other = L.get_user(offer["buyer_id"] if role == "seller" else offer["seller_id"]) or {}
    other_name = other.get("full_name") if role == "seller" else \
        settings.display_name(offer["seller_id"], other.get("full_name"))
    out = {
        "id": offer["id"],
        "listing_id": offer["listing_id"],
        "plot_id": offer.get("plot_id"),
        "interest_id": offer.get("interest_id"),
        "listing_title": listing.get("title"),
        "asking_price": listing.get("asking_price"),
        "amount": offer["amount"],
        "conditions": offer.get("conditions"),
        "completion_date": offer.get("completion_date"),
        "status": offer["status"],
        "status_label": LABELS.get(offer["status"], offer["status"]),
        "counter_amount": offer.get("counter_amount"),
        "counter_note": offer.get("counter_note"),
        "agreed_amount": offer.get("agreed_amount"),
        "transaction_id": offer.get("transaction_id"),
        "expires_at": offer.get("expires_at") if offer["status"] in OPEN else None,
        "created_at": offer.get("created_at"),
        "updated_at": offer.get("updated_at"),
        "role": role,
        "other_name": other_name or "Unknown",
        "waiting_on": waiting_on(offer),
        "my_turn": waiting_on(offer) == role,
    }
    if with_events:
        out["events"] = events(offer["id"])
    return out


def for_user(user_id, role=None):
    tick()
    if role == "buyer":
        rows = _rows("SELECT * FROM offers WHERE buyer_id = ? ORDER BY updated_at DESC", (user_id,))
    elif role == "seller":
        rows = _rows("SELECT * FROM offers WHERE seller_id = ? ORDER BY updated_at DESC", (user_id,))
    else:
        rows = _rows("SELECT * FROM offers WHERE buyer_id = ? OR seller_id = ? ORDER BY updated_at DESC",
                     (user_id, user_id))
    managed = A.managed_listing_ids(user_id, "offers") if role != "buyer" else []
    if managed:
        marks = ",".join("?" * len(managed))
        seen = {r["id"] for r in rows}
        rows = sorted(list(rows) + [r for r in _rows(f"SELECT * FROM offers WHERE listing_id IN ({marks})", tuple(managed))
                                    if r["id"] not in seen], key=lambda r: r.get("updated_at") or "", reverse=True)
    return [payload(r, user_id, with_events=False) for r in rows]


def for_interest(interest_id, viewer_id):
    rows = _rows("SELECT * FROM offers WHERE interest_id = ? ORDER BY id DESC", (interest_id,))
    return [payload(r, viewer_id) for r in rows]


def for_listing_viewer(listing_id, viewer_id):
    """The viewer's newest offer on this listing (buyer side), with history."""
    if not viewer_id:
        return None
    rows = _rows("SELECT * FROM offers WHERE listing_id = ? AND buyer_id = ? ORDER BY id DESC LIMIT 1",
                 (listing_id, viewer_id))
    return payload(rows[0], viewer_id) if rows else None
