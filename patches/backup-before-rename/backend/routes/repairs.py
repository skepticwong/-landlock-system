# backend/routes/repairs.py
"""
Repair requests: a tenant tells the landlord something in their unit is
broken, and both sides follow it to the end.

Who
  - Only a tenant with a live lease (active, or under notice) can report,
    and only about their own unit.
  - The landlord and the building's caretakers see and answer every report
    for the building (admins too, and officials on state buildings).

Steps
  reported   the tenant sent it (or reopened it)
  seen       a landlord or caretaker opened it
  scheduled  a visit is booked (visit_at)
  fixed      the landlord says it is fixed; waiting for the tenant
  closed     the tenant confirmed it, withdrew it, or did not answer for
             CONFIRM_DAYS after "fixed" (closed_how says which)
  The tenant can reopen a "fixed" report, which sends it back to reported.

Each report keeps a timeline (repair_events) with status changes and short
messages, and up to MAX_PHOTOS photos. Emergencies also go out by SMS to
the landlord and caretakers whatever their SMS settings say.

  GET  /api/repairs/options
  POST /api/leases/<lease_id>/repairs          tenant (multipart: category, urgency, title, description,
                                               may_enter, photos[])
  GET  /api/repairs/mine                       tenant: my reports
  GET  /api/buildings/<id>/repairs?status=open|closed|all   landlord/caretaker
  GET  /api/repairs/<id>                       either side, with photos and timeline
  POST /api/repairs/<id>/schedule              landlord {visit_at, note?}
  POST /api/repairs/<id>/fixed                 landlord {note?}
  POST /api/repairs/<id>/confirm               tenant: it really is fixed
  POST /api/repairs/<id>/reopen                tenant {note}
  POST /api/repairs/<id>/withdraw              tenant, before it is fixed
  POST /api/repairs/<id>/messages              either side {text}
  POST /api/repairs/<id>/photos                either side (multipart photos[])
"""
from datetime import datetime, timedelta

from flask import Blueprint, jsonify, request

from db.sqlite_db import db
from routes.units import _role, _rows, _structure, read_photos, _write_photos
from utils import settings
from utils.notifications import create_notification
from utils.security import token_required

repairs_bp = Blueprint("repairs", __name__)

CATEGORIES = {
    "water": "Water",
    "electricity": "Electricity",
    "plumbing": "Plumbing or toilet",
    "leak": "Leak or roof",
    "doors": "Doors, windows or locks",
    "security": "Security",
    "pests": "Pests",
    "other": "Something else",
}
URGENCY = {
    "emergency": {"label": "Emergency", "help": "Danger, flooding, no water or power, or the home is not safe"},
    "soon": {"label": "Soon", "help": "Needs fixing in the next few days"},
    "whenever": {"label": "When you can", "help": "Small things that can wait"},
}
LABELS = {
    "reported": "Reported",
    "seen": "Seen by the landlord",
    "scheduled": "Visit booked",
    "fixed": "Fixed, waiting for you",
    "closed": "Closed",
}
MANAGER_LABELS = {**LABELS, "reported": "New", "seen": "Seen", "fixed": "Waiting for the tenant"}
OPEN = ("reported", "seen", "scheduled", "fixed")
LIVE_LEASE = ("active", "notice")
CONFIRM_DAYS = 7
MAX_PHOTOS = 8
TENANT_LINK = "/my-rentals?tab=repairs"


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _body():
    return request.get_json(silent=True) or {}


def _clean(text, limit):
    return " ".join(str(text or "").split())[:limit] or None


def _get(repair_id):
    rows = _rows("SELECT * FROM repair_requests WHERE id = ?", (repair_id,))
    return rows[0] if rows else None


def _update(repair_id, **fields):
    fields["updated_at"] = _now()
    db.update("repair_requests", fields, eq={"id": repair_id})
    return _get(repair_id)


def _event(repair_id, user_id, kind, text=None):
    db.insert("repair_events", {"repair_id": repair_id, "user_id": user_id, "kind": kind,
                                "text": text, "created_at": _now()})


def _manager_ids(structure_id):
    s = _structure(structure_id)
    ids = {s["user_id"]} if s else set()
    ids |= {m["user_id"] for m in db.select("building_managers", eq={"structure_id": structure_id, "status": "active"})}
    return ids


def _sms(user_id, text):
    user = db.select("users", eq={"id": user_id})
    if not user or not user[0].get("phone"):
        return
    try:
        from utils.sms_service import send_sms
        send_sms(user[0]["phone"], f"LandLock: {text}"[:300])
    except Exception as exc:  # SMS must never break the request
        print(f"[SMS ERROR] {exc}")


def _tell(user_ids, title, message, link, force_sms=False):
    for uid in set(user_ids):
        create_notification(uid, "repair", title, message, link)
        if force_sms or settings.wants_sms(uid, "rentals"):
            _sms(uid, f"{title}. {message}")


def tick():
    """Close reports the tenant did not confirm within CONFIRM_DAYS of "fixed"."""
    cutoff = (datetime.now() - timedelta(days=CONFIRM_DAYS)).isoformat()
    for r in _rows("SELECT id FROM repair_requests WHERE status = 'fixed' AND fixed_at < ?", (cutoff,)):
        _update(r["id"], status="closed", closed_at=_now(), closed_how="auto")
        _event(r["id"], None, "auto_closed", f"Closed after {CONFIRM_DAYS} days without an answer")


def _where(repair):
    """'A3 at Area 47 Flats'"""
    rows = _rows("SELECT u.label, s.label AS building FROM units u JOIN structures s ON s.id = u.structure_id "
                 "WHERE u.id = ?", (repair["unit_id"],))
    r = rows[0] if rows else {}
    return f"{r.get('label') or 'a unit'} at {r.get('building') or 'the building'}"


def _role_for(user, repair):
    if repair["tenant_id"] == user.id:
        return "tenant"
    structure = _structure(repair["structure_id"])
    if structure and _role(user, structure):
        return "landlord"
    return None


def _photos(repair_id):
    return _rows("SELECT id, image_path, caption, uploaded_by FROM repair_photos WHERE repair_id = ? ORDER BY id",
                 (repair_id,))


def _payload(repair, viewer_id, role, full=False):
    unit = (_rows("SELECT u.label, s.label AS building FROM units u JOIN structures s ON s.id = u.structure_id "
                  "WHERE u.id = ?", (repair["unit_id"],)) or [{}])[0]
    tenant = (_rows("SELECT full_name, phone FROM users WHERE id = ?", (repair["tenant_id"],)) or [{}])[0]
    status = repair["status"]
    out = {
        "id": repair["id"], "lease_id": repair["lease_id"], "unit_id": repair["unit_id"],
        "structure_id": repair["structure_id"], "unit_label": unit.get("label"), "building": unit.get("building"),
        "category": repair["category"], "category_label": CATEGORIES.get(repair["category"], repair["category"]),
        "urgency": repair["urgency"], "urgency_label": URGENCY.get(repair["urgency"], {}).get("label", repair["urgency"]),
        "title": repair["title"], "description": repair["description"], "may_enter": bool(repair["may_enter"]),
        "status": status,
        "status_label": (MANAGER_LABELS if role == "landlord" else LABELS).get(status, status),
        "closed_how": repair["closed_how"], "visit_at": repair["visit_at"], "reopened": repair["reopened"],
        "created_at": repair["created_at"], "updated_at": repair["updated_at"], "fixed_at": repair["fixed_at"],
        "closed_at": repair["closed_at"], "role": role,
        "tenant_name": tenant.get("full_name"),
        "photo_count": len(_photos(repair["id"])),
        # whose move it is
        "my_turn": (role == "tenant" and status == "fixed") or (role == "landlord" and status in ("reported", "seen")),
    }
    if role == "landlord":
        out["tenant_phone"] = tenant.get("phone")
    if status == "fixed" and repair["fixed_at"]:
        out["auto_close_at"] = (datetime.fromisoformat(repair["fixed_at"]) + timedelta(days=CONFIRM_DAYS)).isoformat()
    if full:
        out["photos"] = _photos(repair["id"])
        out["events"] = [{**e, "mine": e["user_id"] == viewer_id} for e in _rows(
            "SELECT e.id, e.user_id, e.kind, e.text, e.created_at, u.full_name AS who FROM repair_events e "
            "LEFT JOIN users u ON u.id = e.user_id WHERE e.repair_id = ? ORDER BY e.id", (repair["id"],))]
    return out


def _load(current_user, repair_id):
    tick()
    repair = _get(repair_id)
    role = _role_for(current_user, repair) if repair else None
    if not repair or not role:
        return None, None, (jsonify({"error": "Repair request not found"}), 404)
    return repair, role, None


# ── Routes ──

@repairs_bp.route("/api/repairs/options", methods=["GET"])
def options():
    return jsonify({
        "categories": [{"value": k, "label": v} for k, v in CATEGORIES.items()],
        "urgency": [{"value": k, **v} for k, v in URGENCY.items()],
        "max_photos": MAX_PHOTOS,
        "confirm_days": CONFIRM_DAYS,
    })


@repairs_bp.route("/api/leases/<int:lease_id>/repairs", methods=["POST"])
@token_required
def report(current_user, lease_id):
    lease = (_rows("SELECT * FROM leases WHERE id = ?", (lease_id,)) or [None])[0]
    if not lease or lease["tenant_id"] != current_user.id:
        return jsonify({"error": "Only the tenant of this unit can report a problem"}), 403
    if lease["status"] not in LIVE_LEASE:
        return jsonify({"error": "You can report problems once your lease is active"}), 400
    form = request.form if request.form else _body()
    category = form.get("category")
    urgency = form.get("urgency") or "soon"
    if category not in CATEGORIES:
        return jsonify({"error": "Choose what kind of problem it is"}), 400
    if urgency not in URGENCY:
        return jsonify({"error": "Choose how urgent it is"}), 400
    description = str(form.get("description") or "").strip()[:2000] or None
    title = _clean(form.get("title"), 120) or (description[:80] if description else None)
    if not title:
        return jsonify({"error": "Say in a few words what is wrong"}), 400
    try:
        photos = read_photos(request.files.getlist("photos"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if len(photos) > MAX_PHOTOS:
        return jsonify({"error": f"At most {MAX_PHOTOS} photos"}), 400
    may_enter = str(form.get("may_enter") or "").lower() in ("1", "true", "yes", "on")
    now = _now()
    row = db.insert("repair_requests", {
        "lease_id": lease_id, "unit_id": lease["unit_id"], "structure_id": lease["structure_id"],
        "tenant_id": current_user.id, "category": category, "urgency": urgency, "title": title,
        "description": description, "may_enter": 1 if may_enter else 0, "status": "reported",
        "created_at": now, "updated_at": now,
    })
    repair_id = row["id"]
    for r in _write_photos(photos, current_user.id, []):
        db.insert("repair_photos", {**{k: v for k, v in r.items() if k != "caption"}, "repair_id": repair_id})
    _event(repair_id, current_user.id, "reported", description)
    repair = _get(repair_id)
    where = _where(repair)
    emergency = urgency == "emergency"
    _tell(_manager_ids(lease["structure_id"]) - {current_user.id},
          "Emergency repair reported" if emergency else "New repair request",
          f"{current_user.full_name or 'Your tenant'} reported “{title}” in {where}.",
          f"/buildings/{lease['structure_id']}?tab=repairs&r={repair_id}", force_sms=emergency)
    return jsonify(_payload(repair, current_user.id, "tenant", full=True)), 201


@repairs_bp.route("/api/repairs/mine", methods=["GET"])
@token_required
def mine(current_user):
    tick()
    rows = _rows("SELECT * FROM repair_requests WHERE tenant_id = ? ORDER BY "
                 "CASE status WHEN 'closed' THEN 1 ELSE 0 END, updated_at DESC", (current_user.id,))
    return jsonify([_payload(r, current_user.id, "tenant") for r in rows])


@repairs_bp.route("/api/buildings/<int:structure_id>/repairs", methods=["GET"])
@token_required
def for_building(current_user, structure_id):
    structure = _structure(structure_id)
    if not structure or not _role(current_user, structure):
        return jsonify({"error": "Building not found"}), 404
    tick()
    status = request.args.get("status") or "open"
    if status == "open":
        where = "AND status != 'closed'"
    elif status == "closed":
        where = "AND status = 'closed'"
    else:
        where = ""
    rows = _rows(f"SELECT * FROM repair_requests WHERE structure_id = ? {where} ORDER BY "
                 "CASE urgency WHEN 'emergency' THEN 0 WHEN 'soon' THEN 1 ELSE 2 END, "
                 "CASE status WHEN 'reported' THEN 0 WHEN 'seen' THEN 1 WHEN 'scheduled' THEN 2 ELSE 3 END, "
                 "created_at DESC", (structure_id,))
    counts = {r["status"]: r["n"] for r in _rows(
        "SELECT status, COUNT(*) AS n FROM repair_requests WHERE structure_id = ? GROUP BY status", (structure_id,))}
    by_unit = {r["unit_id"]: r["n"] for r in _rows(
        "SELECT unit_id, COUNT(*) AS n FROM repair_requests WHERE structure_id = ? GROUP BY unit_id", (structure_id,))}
    return jsonify({
        "repairs": [_payload(r, current_user.id, "landlord") for r in rows],
        "counts": {"open": sum(v for k, v in counts.items() if k != "closed"), "new": counts.get("reported", 0),
                   "closed": counts.get("closed", 0)},
        "by_unit": by_unit,
    })


@repairs_bp.route("/api/repairs/<int:repair_id>", methods=["GET"])
@token_required
def detail(current_user, repair_id):
    repair, role, error = _load(current_user, repair_id)
    if error:
        return error
    if role == "landlord" and repair["status"] == "reported":
        repair = _update(repair_id, status="seen", seen_at=_now())
        _event(repair_id, current_user.id, "seen")
        create_notification(repair["tenant_id"], "repair", "Your landlord saw your repair request",
                            f"“{repair['title']}” was seen by {current_user.full_name or 'the landlord'}.", TENANT_LINK)
    return jsonify(_payload(repair, current_user.id, role, full=True))


def _refuse(message, code=409):
    return jsonify({"error": message}), code


@repairs_bp.route("/api/repairs/<int:repair_id>/schedule", methods=["POST"])
@token_required
def schedule(current_user, repair_id):
    repair, role, error = _load(current_user, repair_id)
    if error:
        return error
    if role != "landlord":
        return _refuse("Only the landlord or caretaker can book a visit", 403)
    if repair["status"] not in ("reported", "seen", "scheduled"):
        return _refuse("This request is already fixed or closed")
    data = _body()
    try:
        visit = datetime.fromisoformat(str(data.get("visit_at") or ""))
    except ValueError:
        return _refuse("Choose the day and time of the visit", 400)
    if visit < datetime.now() - timedelta(hours=1):
        return _refuse("The visit must be in the future", 400)
    note = _clean(data.get("note"), 500)
    repair = _update(repair_id, status="scheduled", visit_at=visit.isoformat(timespec="minutes"),
                     seen_at=repair["seen_at"] or _now())
    when = visit.strftime("%a %d %b, %H:%M")
    _event(repair_id, current_user.id, "scheduled", when + (f". {note}" if note else ""))
    _tell([repair["tenant_id"]], "Repair visit booked",
          f"Someone will come for “{repair['title']}” on {when}." + (f" {note}" if note else ""), TENANT_LINK)
    return jsonify(_payload(repair, current_user.id, role, full=True))


@repairs_bp.route("/api/repairs/<int:repair_id>/fixed", methods=["POST"])
@token_required
def fixed(current_user, repair_id):
    repair, role, error = _load(current_user, repair_id)
    if error:
        return error
    if role != "landlord":
        return _refuse("Only the landlord or caretaker can mark it fixed", 403)
    if repair["status"] not in ("reported", "seen", "scheduled"):
        return _refuse("This request is already fixed or closed")
    note = _clean(_body().get("note"), 500)
    repair = _update(repair_id, status="fixed", fixed_at=_now(), seen_at=repair["seen_at"] or _now())
    _event(repair_id, current_user.id, "fixed", note)
    _tell([repair["tenant_id"]], "Is it fixed?",
          f"Your landlord says “{repair['title']}” is fixed. Confirm it, or reopen it if it is not. "
          f"It closes by itself after {CONFIRM_DAYS} days.", TENANT_LINK)
    return jsonify(_payload(repair, current_user.id, role, full=True))


@repairs_bp.route("/api/repairs/<int:repair_id>/confirm", methods=["POST"])
@token_required
def confirm(current_user, repair_id):
    repair, role, error = _load(current_user, repair_id)
    if error:
        return error
    if role != "tenant":
        return _refuse("Only the tenant can confirm the fix", 403)
    if repair["status"] != "fixed":
        return _refuse("You can confirm once the landlord marks it fixed")
    repair = _update(repair_id, status="closed", closed_at=_now(), closed_how="confirmed")
    _event(repair_id, current_user.id, "confirmed")
    _tell(_manager_ids(repair["structure_id"]), "Tenant confirmed the repair",
          f"{current_user.full_name or 'The tenant'} confirmed “{repair['title']}” in {_where(repair)} is fixed.",
          f"/buildings/{repair['structure_id']}?tab=repairs&r={repair_id}")
    return jsonify(_payload(repair, current_user.id, role, full=True))


@repairs_bp.route("/api/repairs/<int:repair_id>/reopen", methods=["POST"])
@token_required
def reopen(current_user, repair_id):
    repair, role, error = _load(current_user, repair_id)
    if error:
        return error
    if role != "tenant":
        return _refuse("Only the tenant can reopen it", 403)
    if repair["status"] != "fixed" and not (repair["status"] == "closed" and repair["closed_how"] == "auto"):
        return _refuse("Only a repair marked fixed can be reopened")
    note = _clean(_body().get("note"), 500)
    if not note:
        return _refuse("Say what is still wrong", 400)
    repair = _update(repair_id, status="reported", fixed_at=None, closed_at=None, closed_how=None, visit_at=None,
                     reopened=(repair["reopened"] or 0) + 1)
    _event(repair_id, current_user.id, "reopened", note)
    _tell(_manager_ids(repair["structure_id"]), "Repair reopened",
          f"{current_user.full_name or 'The tenant'} says “{repair['title']}” in {_where(repair)} is not fixed: {note}",
          f"/buildings/{repair['structure_id']}?tab=repairs&r={repair_id}",
          force_sms=repair["urgency"] == "emergency")
    return jsonify(_payload(repair, current_user.id, role, full=True))


@repairs_bp.route("/api/repairs/<int:repair_id>/withdraw", methods=["POST"])
@token_required
def withdraw(current_user, repair_id):
    repair, role, error = _load(current_user, repair_id)
    if error:
        return error
    if role != "tenant":
        return _refuse("Only the tenant can withdraw it", 403)
    if repair["status"] not in ("reported", "seen", "scheduled"):
        return _refuse("This request is already fixed or closed")
    repair = _update(repair_id, status="closed", closed_at=_now(), closed_how="withdrawn")
    _event(repair_id, current_user.id, "withdrawn", _clean(_body().get("note"), 500))
    _tell(_manager_ids(repair["structure_id"]), "Repair request withdrawn",
          f"{current_user.full_name or 'The tenant'} withdrew “{repair['title']}” in {_where(repair)}.",
          f"/buildings/{repair['structure_id']}?tab=repairs&r={repair_id}")
    return jsonify(_payload(repair, current_user.id, role, full=True))


@repairs_bp.route("/api/repairs/<int:repair_id>/messages", methods=["POST"])
@token_required
def message(current_user, repair_id):
    repair, role, error = _load(current_user, repair_id)
    if error:
        return error
    text = str(_body().get("text") or "").strip()[:1000]
    if not text:
        return _refuse("Write a message", 400)
    _event(repair_id, current_user.id, "message", text)
    _update(repair_id)
    if role == "tenant":
        create_notification_ids = _manager_ids(repair["structure_id"])
        link = f"/buildings/{repair['structure_id']}?tab=repairs&r={repair_id}"
    else:
        create_notification_ids = {repair["tenant_id"]}
        link = TENANT_LINK
    for uid in create_notification_ids - {current_user.id}:
        create_notification(uid, "repair", f"Message about “{repair['title']}”",
                            f"{current_user.full_name or 'Someone'}: {text[:140]}", link)
    return jsonify(_payload(_get(repair_id), current_user.id, role, full=True)), 201


@repairs_bp.route("/api/repairs/<int:repair_id>/photos", methods=["POST"])
@token_required
def add_photos(current_user, repair_id):
    repair, role, error = _load(current_user, repair_id)
    if error:
        return error
    if repair["status"] == "closed":
        return _refuse("This request is closed")
    try:
        photos = read_photos(request.files.getlist("photos"))
    except ValueError as exc:
        return _refuse(str(exc), 400)
    if not photos:
        return _refuse("Choose a photo", 400)
    if len(_photos(repair_id)) + len(photos) > MAX_PHOTOS:
        return _refuse(f"At most {MAX_PHOTOS} photos per request", 400)
    for r in _write_photos(photos, current_user.id, []):
        db.insert("repair_photos", {**{k: v for k, v in r.items() if k != "caption"}, "repair_id": repair_id})
    _event(repair_id, current_user.id, "photos", f"{len(photos)} photo(s)")
    return jsonify(_payload(_get(repair_id), current_user.id, role, full=True)), 201


# ── For the home dashboard ──

def needs_you(user_id):
    """Repairs waiting on this person: new ones for landlords/caretakers, fixed ones for tenants."""
    tick()
    items = []
    for r in _rows("SELECT r.*, u.label, s.label AS building FROM repair_requests r JOIN units u ON u.id = r.unit_id "
                   "JOIN structures s ON s.id = r.structure_id WHERE r.status = 'reported' AND (s.user_id = ? OR "
                   "s.id IN (SELECT structure_id FROM building_managers WHERE user_id = ? AND status = 'active'))",
                   (user_id, user_id)):
        items.append({"kind": "repair", "urgent": r["urgency"] == "emergency",
                      "title": f"{'Emergency: ' if r['urgency'] == 'emergency' else ''}{r['title']}",
                      "text": f"{r['label']} at {r['building']}" + (" · reopened" if r["reopened"] else ""),
                      "href": f"/buildings/{r['structure_id']}?tab=repairs&r={r['id']}", "cta": "Open",
                      "at": r["updated_at"]})
    for r in _rows("SELECT * FROM repair_requests WHERE tenant_id = ? AND status = 'fixed'", (user_id,)):
        items.append({"kind": "repair", "urgent": False, "title": f"Is “{r['title']}” fixed?",
                      "text": "Confirm it, or reopen it if it is not", "href": f"{TENANT_LINK}&r={r['id']}",
                      "cta": "Check", "at": r["updated_at"]})
    return items
