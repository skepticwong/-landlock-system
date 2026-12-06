# backend/routes/leases.py
"""
Rentals, phase 2: applications, leases and waiting lists.

How a unit is let
  1. Someone applies for a vacant unit (or reaches the top of the building's
     waiting list and accepts the unit they are offered).
  2. The landlord or caretaker accepts one application and sets the terms.
     That creates a *reserved* lease and holds the unit for 72 hours (a
     setting). Other applicants for that unit are told it is taken.
  3. The tenant confirms the lease and the landlord records the deposit
     (skipped when the deposit is 0). Then the lease is *active* and the
     unit is occupied. A hold that runs out frees the unit again.
  4. Either side gives *notice* with an end date. The landlord must give at
     least the lease's notice period.
  5. The landlord confirms move-out: the lease *ends*, the unit is vacant
     again and, with a waiting list, offered to the next person in line.

A unit never has two live leases: a unique index on leases(unit_id) for
reserved/active/notice rows enforces it in the database itself.

Holds and waiting-list offers run out lazily: every request here first
calls tick(), so no background job is needed.

Applications
  POST /api/rentals/<unit_id>/apply              signed-in user applies
  GET  /api/buildings/<id>/applications          manager: applications
  POST /api/applications/<id>/accept             manager: accept, set terms
  POST /api/applications/<id>/decline            manager
  POST /api/applications/<id>/withdraw           applicant
Leases
  POST /api/units/<id>/leases                    manager: add an existing tenant by phone
  GET  /api/leases/<id>                          tenant or manager
  POST /api/leases/<id>/confirm                  tenant agrees to the terms
  POST /api/leases/<id>/deposit-received         manager
  POST /api/leases/<id>/extend-hold              manager
  POST /api/leases/<id>/cancel                   either side, while reserved
  POST /api/leases/<id>/notice                   either side, while active
  POST /api/leases/<id>/withdraw-notice          whoever gave notice
  POST /api/leases/<id>/end                      manager confirms move-out
  GET  /api/my-rentals                           tenant: applications, leases, waiting lists
Waiting lists
  GET  /api/waitlists                            public: buildings with a waiting list
  PUT  /api/buildings/<id>/waitlist              owner: turn on/off
  GET  /api/buildings/<id>/waitlist              manager: the queue
  POST /api/buildings/<id>/waitlist/join         user joins
  DELETE /api/buildings/<id>/waitlist/<entry>    manager removes someone
  POST /api/waitlist/<entry>/accept|decline|leave
"""
import sqlite3
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, request

from db.sqlite_db import db, get_db_connection
from routes.units import (
    UNIT_TYPES, min_building_photos, _body, _float, _int, _is_caretaker, _load_for, _location, _normalize_phone,
    _now, _plot, _public_rental, _role, _rows, _structure,
)
from utils.notifications import create_notification
from utils.plot_protection import is_plot_protected
from utils import settings
from utils.security import token_required

leases_bp = Blueprint("leases", __name__)

LIVE = ("reserved", "active", "notice")
# Hold and offer times are system settings: rental_hold_hours, waitlist_offer_hours


class Refused(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _refused(exc):
    return jsonify({"error": str(exc)}), exc.status


def _later(hours):
    return (datetime.now() + timedelta(hours=hours)).isoformat()


def _one(table, row_id):
    rows = db.select(table, eq={"id": row_id})
    return rows[0] if rows else None


def _user(user_id):
    rows = _rows("SELECT id, full_name, phone, identity_status FROM users WHERE id = ?", (user_id,))
    return rows[0] if rows else {"id": user_id, "full_name": "Unknown", "phone": None, "identity_status": None}


def _manager_ids(structure):
    ids = {structure["user_id"]}
    ids |= {m["user_id"] for m in db.select("building_managers",
                                           eq={"structure_id": structure["id"], "status": "active"})}
    return ids


def _notify(user_ids, title, message, link=None, type_="pending_approval"):
    """In-app notification, plus an SMS (mock by default) for people who keep rental SMS on."""
    for user_id in set(user_ids):
        create_notification(user_id, type_, title, message, link)
        if not settings.wants_sms(user_id, "rentals"):
            continue
        user = db.select("users", eq={"id": user_id})
        if user and user[0].get("phone"):
            try:
                from utils.sms_service import send_sms
                send_sms(user[0]["phone"], f"LandLock: {title}. {message}"[:300])
            except Exception as exc:  # SMS must never break the request
                print(f"[SMS ERROR] {exc}")


def _live_lease(unit_id):
    rows = _rows("SELECT * FROM leases WHERE unit_id = ? AND status IN ('reserved', 'active', 'notice')", (unit_id,))
    return rows[0] if rows else None


def _open_offer(unit_id):
    rows = _rows("SELECT * FROM waitlist_entries WHERE offered_unit_id = ? AND status = 'offered'", (unit_id,))
    return rows[0] if rows else None


def unit_is_locked(unit_id):
    """True when a lease or a waiting-list offer decides this unit's state,
    so it must not be changed by hand."""
    return bool(_live_lease(unit_id) or _open_offer(unit_id) or _rows(
        "SELECT id FROM rental_applications WHERE unit_id = ? AND status = 'pending' AND from_waitlist = 1",
        (unit_id,)))


def _set_unit(unit_id, status):
    db.update("units", {"status": status, "updated_at": _now()}, eq={"id": unit_id})


# ── Freeing units and the waiting list ──────────────────

def offer_next(unit_id):
    """Offer a vacant unit to the first matching person on its building's
    waiting list. Returns True when an offer was made."""
    unit = _one("units", unit_id)
    if not unit or unit["status"] != "vacant" or _live_lease(unit_id) or _open_offer(unit_id):
        return False
    structure = _structure(unit["structure_id"])
    if not structure or not structure.get("waitlist_enabled"):
        return False
    managers = _manager_ids(structure)
    offer_hours = settings.get("waitlist_offer_hours")
    for entry in _rows(
        "SELECT * FROM waitlist_entries WHERE structure_id = ? AND status = 'waiting' "
        "AND (unit_type IS NULL OR unit_type = '' OR unit_type = ?) ORDER BY created_at, id",
        (structure["id"], unit["unit_type"]),
    ):
        if entry["user_id"] in managers:
            continue
        db.update("waitlist_entries", {"status": "offered", "offered_unit_id": unit_id,
                                       "offer_expires_at": _later(offer_hours), "updated_at": _now()},
                  eq={"id": entry["id"]})
        _set_unit(unit_id, "reserved")
        _notify([entry["user_id"]], "A unit is free for you",
                f"{unit['label']} in {structure['label']} is yours to take. Accept within {offer_hours} hours "
                "or it goes to the next person.", "/my-rentals")
        return True
    return False


def free_unit(unit_id):
    """The unit has nobody in it or on the way: vacant, then offered to the
    waiting list if the building has one."""
    _set_unit(unit_id, "vacant")
    offer_next(unit_id)


def tick():
    """Let holds and waiting-list offers that ran out go."""
    now = _now()
    for lease in _rows("SELECT * FROM leases WHERE status = 'reserved' AND hold_until IS NOT NULL AND hold_until < ?",
                       (now,)):
        db.update("leases", {"status": "expired", "updated_at": now}, eq={"id": lease["id"]})
        unit = _one("units", lease["unit_id"])
        structure = _structure(lease["structure_id"])
        free_unit(lease["unit_id"])
        if unit and structure:
            text = f"The hold on {unit['label']} in {structure['label']} ran out before the lease was confirmed."
            _notify(_manager_ids(structure) | {lease["tenant_id"]}, "Reservation expired", text,
                    "/my-rentals", "rejected")
    for entry in _rows("SELECT * FROM waitlist_entries WHERE status = 'offered' AND offer_expires_at < ?", (now,)):
        db.update("waitlist_entries", {"status": "expired", "updated_at": now}, eq={"id": entry["id"]})
        _notify([entry["user_id"]], "Waiting-list offer expired",
                "You did not answer in time, so the unit went to the next person.", "/my-rentals", "rejected")
        if entry.get("offered_unit_id"):
            free_unit(entry["offered_unit_id"])


# ── Shapes ──────────────────────────────────────────────

def _context(unit_id):
    rows = _rows(
        "SELECT u.label AS unit_label, u.unit_type, u.monthly_rent AS unit_rent, s.id AS structure_id, "
        "s.label AS building_label, s.user_id AS owner_id, p.district, p.village, p.traditional_authority "
        "FROM units u JOIN structures s ON s.id = u.structure_id JOIN plots p ON p.id = s.plot_id WHERE u.id = ?",
        (unit_id,),
    )
    if not rows:
        return {}
    row = rows[0]
    row["location"] = _location(row)
    return row


def _lease_view(lease, user):
    structure = _structure(lease["structure_id"])
    role = _role(user, structure) if structure else None
    is_tenant = lease["tenant_id"] == user.id
    ctx = _context(lease["unit_id"])
    tenant = _user(lease["tenant_id"])
    view = {k: lease[k] for k in (
        "id", "unit_id", "structure_id", "status", "monthly_rent", "deposit", "start_date", "end_date", "due_day",
        "grace_days", "late_fee", "notice_days", "terms", "hold_until", "tenant_confirmed_at",
        "deposit_received_at", "activated_at", "notice_given_at", "notice_reason", "ended_at", "end_note",
        "created_at")}
    view.update({
        "unit_label": ctx.get("unit_label"), "unit_type": ctx.get("unit_type"),
        "building_label": ctx.get("building_label"), "location": ctx.get("location"),
        "tenant": {"id": tenant["id"], "full_name": tenant["full_name"],
                   "phone": tenant["phone"] if role else None},
        "notice_given_by": ("tenant" if lease.get("notice_given_by") == lease["tenant_id"]
                            else "landlord" if lease.get("notice_given_by") else None),
        "viewer": "tenant" if is_tenant else role,
    })
    if is_tenant and lease["status"] in LIVE and structure:
        # A tenant with a lease may contact the people who run the building
        view["contacts"] = [
            {"full_name": u["full_name"], "phone": u["phone"],
             "role": "Landlord" if u["id"] == structure["user_id"] else "Caretaker"}
            for u in (_user(uid) for uid in sorted(_manager_ids(structure)))
        ]
    status = lease["status"]
    gave = lease.get("notice_given_by") == user.id or (role and lease.get("notice_given_by") in _manager_ids(structure))
    view["can"] = {
        "confirm": is_tenant and status == "reserved" and not lease["tenant_confirmed_at"],
        "record_deposit": bool(role) and status in ("reserved", "active", "notice")
        and (lease["deposit"] or 0) > 0 and not lease["deposit_received_at"],
        "extend_hold": bool(role) and status == "reserved",
        "cancel": (bool(role) or is_tenant) and status == "reserved",
        "give_notice": (bool(role) or is_tenant) and status == "active",
        "withdraw_notice": status == "notice" and bool(gave),
        "end": bool(role) and status in ("active", "notice"),
    }
    return view


def _application_view(app, include_contact=False):
    ctx = _context(app["unit_id"])
    applicant = _user(app["applicant_id"])
    view = {k: app[k] for k in ("id", "unit_id", "status", "message", "decision_note", "created_at", "decided_at")}
    view["from_waitlist"] = bool(app.get("from_waitlist"))
    view.update({"unit_label": ctx.get("unit_label"), "unit_type": ctx.get("unit_type"),
                 "unit_rent": ctx.get("unit_rent"), "building_id": ctx.get("structure_id"),
                 "building_label": ctx.get("building_label"), "location": ctx.get("location")})
    view["applicant"] = {"id": applicant["id"], "full_name": applicant["full_name"],
                         "identity_verified": applicant.get("identity_status") == "verified"}
    if include_contact:
        view["applicant"]["phone"] = applicant["phone"]
    return view


def lease_summaries(structure_id):
    """Live lease, pending applications and waiting-list offer per unit,
    for the building page."""
    out = {}
    for lease in _rows("SELECT l.*, u.full_name AS tenant_name FROM leases l JOIN users u ON u.id = l.tenant_id "
                       "WHERE l.structure_id = ? AND l.status IN ('reserved', 'active', 'notice')", (structure_id,)):
        out.setdefault(lease["unit_id"], {})["lease"] = {
            "id": lease["id"], "status": lease["status"], "tenant_name": lease["tenant_name"],
            "start_date": lease["start_date"], "end_date": lease["end_date"], "hold_until": lease["hold_until"],
            "tenant_confirmed": bool(lease["tenant_confirmed_at"]),
            "deposit_due": (lease["deposit"] or 0) > 0 and not lease["deposit_received_at"],
        }
    for row in _rows("SELECT a.unit_id, COUNT(*) AS n FROM rental_applications a JOIN units u ON u.id = a.unit_id "
                     "WHERE u.structure_id = ? AND a.status = 'pending' GROUP BY a.unit_id", (structure_id,)):
        out.setdefault(row["unit_id"], {})["applications"] = row["n"]
    for row in _rows("SELECT w.offered_unit_id, w.offer_expires_at, u.full_name FROM waitlist_entries w "
                     "JOIN users u ON u.id = w.user_id WHERE w.structure_id = ? AND w.status = 'offered'",
                     (structure_id,)):
        out.setdefault(row["offered_unit_id"], {})["offer"] = {"to": row["full_name"],
                                                               "expires_at": row["offer_expires_at"]}
    return out


# ── Terms ───────────────────────────────────────────────

def _date(value, field):
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        raise Refused(f"{field} must be a date like 2026-12-31")


def _terms(data, unit):
    try:
        rent = _float(data.get("monthly_rent", unit.get("monthly_rent")), "monthly_rent")
        deposit = _float(data.get("deposit"), "deposit") or 0
        due_day = _int(data.get("due_day"), "due_day", 1) or 1
        grace_days = _int(data.get("grace_days"), "grace_days")
        notice_days = _int(data.get("notice_days"), "notice_days")
        late_fee = _float(data.get("late_fee"), "late_fee")
        hold_hours = _int(data.get("hold_hours"), "hold_hours", 1) or settings.get("rental_hold_hours")
    except ValueError as exc:
        raise Refused(str(exc))
    if not rent:
        raise Refused("Set the monthly rent")
    if due_day > 28:
        raise Refused("Rent day must be between 1 and 28, so it exists in every month")
    if hold_hours > 336:
        raise Refused("A hold can last at most 14 days")
    start = _date(data.get("start_date") or date.today().isoformat(), "start_date")
    return {
        "monthly_rent": rent, "deposit": deposit, "start_date": start.isoformat(), "due_day": due_day,
        "grace_days": 5 if grace_days is None else min(grace_days, 31),
        "notice_days": 30 if notice_days is None else min(notice_days, 180),
        "late_fee": late_fee, "terms": (data.get("terms") or "").strip()[:2000] or None,
        "hold_until": _later(hold_hours),
    }


def _insert_lease(row):
    """Insert a lease on its own connection. Returns the new id, or None
    when the unit already has a live lease (the unique index refused it).
    db.insert would leave its connection open on that error and lock the
    database, so this closes it either way."""
    conn = get_db_connection()
    try:
        cursor = conn.execute(
            f"INSERT INTO leases ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))
        conn.commit()
        return cursor.lastrowid
    except sqlite3.IntegrityError:
        conn.rollback()
        return None
    finally:
        conn.close()


def _create_lease(unit, structure, tenant_id, terms, created_by, application_id=None):
    if unit["status"] in ("occupied", "notice") and not _live_lease(unit["id"]):
        raise Refused(f"{unit['label']} is marked as lived in. Mark it vacant first.", 409)
    offer = _open_offer(unit["id"])
    if offer and offer["user_id"] != tenant_id:
        raise Refused(f"{unit['label']} is offered to someone on the waiting list right now.", 409)
    if tenant_id in _manager_ids(structure):
        raise Refused("You cannot rent your own building to yourself")
    now = _now()
    lease_id = _insert_lease({
        **terms, "unit_id": unit["id"], "structure_id": structure["id"], "tenant_id": tenant_id,
        "landlord_id": structure["user_id"], "application_id": application_id, "status": "reserved",
        "created_by": created_by, "created_at": now, "updated_at": now,
    })
    if lease_id is None:
        raise Refused(f"{unit['label']} already has a tenant or a reservation.", 409)
    lease = _one("leases", lease_id)
    _set_unit(unit["id"], "reserved")
    _notify([tenant_id], "Confirm your lease",
            f"{unit['label']} in {structure['label']} is held for you. Check the terms and confirm.", "/my-rentals")
    return lease


def _maybe_activate(lease):
    lease = _one("leases", lease["id"])
    if lease["status"] != "reserved" or not lease["tenant_confirmed_at"]:
        return lease
    if (lease["deposit"] or 0) > 0 and not lease["deposit_received_at"]:
        return lease
    now = _now()
    db.update("leases", {"status": "active", "activated_at": now, "hold_until": None, "updated_at": now},
              eq={"id": lease["id"]})
    _set_unit(lease["unit_id"], "occupied")
    structure = _structure(lease["structure_id"])
    unit = _one("units", lease["unit_id"])
    _notify(_manager_ids(structure) | {lease["tenant_id"]}, "Lease is active",
            f"The lease for {unit['label']} in {structure['label']} starts on {lease['start_date']}.",
            "/my-rentals", "approved")
    return _one("leases", lease["id"])


# ── Applications ────────────────────────────────────────

def submit_application(current_user, unit_id):
    tick()
    row = _public_rental(unit_id)
    if not row:
        return jsonify({"error": "This unit is no longer available"}), 404
    structure = _structure(row["structure_id"])
    if current_user.id in _manager_ids(structure):
        return jsonify({"error": "You manage this building"}), 400
    if _rows("SELECT id FROM rental_applications WHERE unit_id = ? AND applicant_id = ? AND status = 'pending'",
             (unit_id, current_user.id)):
        return jsonify({"error": "You have already applied for this unit"}), 400
    message = (_body().get("message") or "").strip()[:500]
    app = db.insert("rental_applications", {
        "unit_id": unit_id, "applicant_id": current_user.id, "message": message, "status": "pending",
        "created_at": _now(),
    })
    phone = current_user.phone or "no phone on file"
    text = f"{current_user.full_name} ({phone}) applied for {row['label']} in {row['building_label']}."
    if message:
        text += f' "{message}"'
    _notify(_manager_ids(structure), "New rental application", text, f"/buildings/{structure['id']}")
    return jsonify({"sent": True, "application_id": app["id"]}), 201


@leases_bp.route("/api/rentals/<int:unit_id>/apply", methods=["POST"])
@token_required
def apply_for_unit(current_user, unit_id):
    return submit_application(current_user, unit_id)


@leases_bp.route("/api/buildings/<int:structure_id>/applications", methods=["GET"])
@token_required
def building_applications(current_user, structure_id):
    tick()
    loaded, error = _load_for(current_user, structure_id)
    if error:
        return error
    rows = _rows(
        "SELECT a.* FROM rental_applications a JOIN units u ON u.id = a.unit_id WHERE u.structure_id = ? "
        "ORDER BY CASE a.status WHEN 'pending' THEN 0 ELSE 1 END, a.created_at DESC LIMIT 100",
        (structure_id,),
    )
    return jsonify([_application_view(a, include_contact=True) for a in rows])


def _load_application(current_user, app_id, manager=True):
    app = _one("rental_applications", app_id)
    if not app:
        raise Refused("Application not found", 404)
    unit = _one("units", app["unit_id"])
    structure = _structure(unit["structure_id"])
    if manager and not _role(current_user, structure):
        raise Refused("You do not manage this building", 403)
    if not manager and app["applicant_id"] != current_user.id:
        raise Refused("This is not your application", 403)
    if app["status"] != "pending":
        raise Refused("This application has already been answered")
    return app, unit, structure


def _close_application(app, status, user_id, note=None):
    db.update("rental_applications", {"status": status, "decided_by": user_id, "decided_at": _now(),
                                       "decision_note": note}, eq={"id": app["id"]})


@leases_bp.route("/api/applications/<int:app_id>/accept", methods=["POST"])
@token_required
def accept_application(current_user, app_id):
    tick()
    try:
        app, unit, structure = _load_application(current_user, app_id)
        terms = _terms(_body(), unit)
        lease = _create_lease(unit, structure, app["applicant_id"], terms, current_user.id, app["id"])
    except Refused as exc:
        return _refused(exc)
    _close_application(app, "accepted", current_user.id)
    for other in db.select("rental_applications", eq={"unit_id": unit["id"], "status": "pending"}):
        _close_application(other, "declined", current_user.id, "The unit was let to someone else.")
        _notify([other["applicant_id"]], "Unit taken",
                f"{unit['label']} in {structure['label']} was let to someone else.", "/my-rentals", "rejected")
    return jsonify(_lease_view(lease, current_user)), 201


@leases_bp.route("/api/applications/<int:app_id>/decline", methods=["POST"])
@token_required
def decline_application(current_user, app_id):
    tick()
    try:
        app, unit, structure = _load_application(current_user, app_id)
    except Refused as exc:
        return _refused(exc)
    note = (_body().get("reason") or "").strip()[:300] or None
    _close_application(app, "declined", current_user.id, note)
    _notify([app["applicant_id"]], "Application declined",
            f"Your application for {unit['label']} in {structure['label']} was declined."
            + (f' "{note}"' if note else ""), "/my-rentals", "rejected")
    if app.get("from_waitlist") and not _live_lease(unit["id"]):
        free_unit(unit["id"])
    return jsonify({"declined": app_id})


@leases_bp.route("/api/applications/<int:app_id>/withdraw", methods=["POST"])
@token_required
def withdraw_application(current_user, app_id):
    tick()
    try:
        app, unit, structure = _load_application(current_user, app_id, manager=False)
    except Refused as exc:
        return _refused(exc)
    _close_application(app, "withdrawn", current_user.id)
    if app.get("from_waitlist") and not _live_lease(unit["id"]):
        free_unit(unit["id"])
    return jsonify({"withdrawn": app_id})


# ── Leases ──────────────────────────────────────────────

@leases_bp.route("/api/units/<int:unit_id>/leases", methods=["POST"])
@token_required
def add_tenant(current_user, unit_id):
    """Put a tenant into a unit directly, e.g. someone who already lives
    there. They still confirm the terms from their own account."""
    tick()
    unit = _one("units", unit_id)
    if not unit:
        return jsonify({"error": "Unit not found"}), 404
    loaded, error = _load_for(current_user, unit["structure_id"])
    if error:
        return error
    structure = loaded[0]
    data = _body()
    phone = _normalize_phone(data.get("phone"))
    candidates = {phone, "+265" + phone[1:], "265" + phone[1:]} if phone.startswith("0") else {phone}
    users = _rows(f"SELECT id FROM users WHERE phone IN ({','.join('?' * len(candidates))})", tuple(candidates)) \
        if len(phone) >= 9 else []
    if not users:
        return jsonify({"error": "No LandLock account uses that phone number. Ask the tenant to sign up first."}), 404
    try:
        if unit["status"] in ("occupied", "notice") and not _live_lease(unit_id):
            # Moving an offline tenant onto LandLock: the unit is already lived in
            _set_unit(unit_id, "vacant")
            unit["status"] = "vacant"
        terms = _terms(data, unit)
        lease = _create_lease(unit, structure, users[0]["id"], terms, current_user.id)
    except Refused as exc:
        return _refused(exc)
    if data.get("deposit_received"):
        db.update("leases", {"deposit_received_at": _now()}, eq={"id": lease["id"]})
    return jsonify(_lease_view(_one("leases", lease["id"]), current_user)), 201


def _load_lease(current_user, lease_id):
    tick()
    lease = _one("leases", lease_id)
    if not lease:
        raise Refused("Lease not found", 404)
    structure = _structure(lease["structure_id"])
    role = _role(current_user, structure)
    if lease["tenant_id"] != current_user.id and not role:
        raise Refused("This is not your lease", 403)
    return lease, structure, role


def _lease_action(fn):
    """Wrap a lease action: load + permission check, Refused -> 4xx."""
    def run(current_user, lease_id):
        try:
            lease, structure, role = _load_lease(current_user, lease_id)
            result = fn(current_user, lease, structure, role, _body())
        except Refused as exc:
            return _refused(exc)
        return jsonify(_lease_view(_one("leases", lease_id), current_user)) if result is None else result
    run.__name__ = fn.__name__
    return run


@leases_bp.route("/api/leases/<int:lease_id>", methods=["GET"])
@token_required
@_lease_action
def get_lease(current_user, lease, structure, role, data):
    return None


def _unit_and_names(lease, structure):
    unit = _one("units", lease["unit_id"])
    return unit, f"{unit['label']} in {structure['label']}"


@leases_bp.route("/api/leases/<int:lease_id>/confirm", methods=["POST"])
@token_required
@_lease_action
def confirm_lease(current_user, lease, structure, role, data):
    if lease["tenant_id"] != current_user.id:
        raise Refused("Only the tenant can confirm the lease", 403)
    if lease["status"] != "reserved":
        raise Refused("This lease is not waiting for you")
    if not lease["tenant_confirmed_at"]:
        db.update("leases", {"tenant_confirmed_at": _now(), "updated_at": _now()}, eq={"id": lease["id"]})
        _, name = _unit_and_names(lease, structure)
        _notify(_manager_ids(structure), "Tenant confirmed the lease",
                f"{current_user.full_name} confirmed the lease for {name}.", f"/buildings/{structure['id']}",
                "approved")
    _maybe_activate(lease)


@leases_bp.route("/api/leases/<int:lease_id>/deposit-received", methods=["POST"])
@token_required
@_lease_action
def deposit_received(current_user, lease, structure, role, data):
    if not role:
        raise Refused("Only the landlord or caretaker can record the deposit", 403)
    if lease["status"] not in LIVE:
        raise Refused("This lease is closed")
    if not lease["deposit_received_at"]:
        db.update("leases", {"deposit_received_at": _now(), "updated_at": _now()}, eq={"id": lease["id"]})
        _, name = _unit_and_names(lease, structure)
        _notify([lease["tenant_id"]], "Deposit recorded", f"Your deposit for {name} was recorded as received.",
                "/my-rentals", "approved")
    _maybe_activate(lease)


@leases_bp.route("/api/leases/<int:lease_id>/extend-hold", methods=["POST"])
@token_required
@_lease_action
def extend_hold(current_user, lease, structure, role, data):
    if not role or lease["status"] != "reserved":
        raise Refused("Only a reservation can be extended, by the landlord or caretaker")
    try:
        hours = _int(data.get("hours"), "hours", 1) or 24
    except ValueError as exc:
        raise Refused(str(exc))
    if hours > 336:
        raise Refused("You can extend by at most 14 days")
    current = datetime.fromisoformat(lease["hold_until"]) if lease["hold_until"] else datetime.now()
    db.update("leases", {"hold_until": (max(current, datetime.now()) + timedelta(hours=hours)).isoformat(),
                         "updated_at": _now()}, eq={"id": lease["id"]})


@leases_bp.route("/api/leases/<int:lease_id>/cancel", methods=["POST"])
@token_required
@_lease_action
def cancel_lease(current_user, lease, structure, role, data):
    if lease["status"] != "reserved":
        raise Refused("Only a reservation can be cancelled. Give notice to end an active lease.")
    db.update("leases", {"status": "cancelled", "end_note": (data.get("reason") or "").strip()[:300] or None,
                         "updated_at": _now()}, eq={"id": lease["id"]})
    free_unit(lease["unit_id"])
    _, name = _unit_and_names(lease, structure)
    others = (_manager_ids(structure) | {lease["tenant_id"]}) - {current_user.id}
    _notify(others, "Reservation cancelled", f"{current_user.full_name} cancelled the reservation for {name}.",
            "/my-rentals", "rejected")


@leases_bp.route("/api/leases/<int:lease_id>/notice", methods=["POST"])
@token_required
@_lease_action
def give_notice(current_user, lease, structure, role, data):
    if lease["status"] != "active":
        raise Refused("Notice can only be given on an active lease")
    end = _date(data.get("end_date"), "end_date")
    is_tenant = lease["tenant_id"] == current_user.id
    earliest = date.today() if is_tenant else date.today() + timedelta(days=lease["notice_days"] or 0)
    if end < earliest:
        raise Refused(f"The end date must be on or after {earliest.isoformat()}"
                      + ("" if is_tenant else f" ({lease['notice_days']} days' notice, as the lease says)"))
    db.update("leases", {"status": "notice", "end_date": end.isoformat(), "notice_given_by": current_user.id,
                         "notice_given_at": _now(), "notice_reason": (data.get("reason") or "").strip()[:500] or None,
                         "updated_at": _now()}, eq={"id": lease["id"]})
    _set_unit(lease["unit_id"], "notice")
    _, name = _unit_and_names(lease, structure)
    others = (_manager_ids(structure) | {lease["tenant_id"]}) - {current_user.id}
    _notify(others, "Notice given", f"{current_user.full_name} gave notice on {name}. The lease ends on {end}.",
            "/my-rentals")


@leases_bp.route("/api/leases/<int:lease_id>/withdraw-notice", methods=["POST"])
@token_required
@_lease_action
def withdraw_notice(current_user, lease, structure, role, data):
    if lease["status"] != "notice":
        raise Refused("There is no notice to withdraw")
    gave_tenant = lease["notice_given_by"] == lease["tenant_id"]
    if (gave_tenant and lease["tenant_id"] != current_user.id) or (not gave_tenant and not role):
        raise Refused("Only the side that gave notice can withdraw it", 403)
    db.update("leases", {"status": "active", "end_date": None, "notice_given_by": None, "notice_given_at": None,
                         "notice_reason": None, "updated_at": _now()}, eq={"id": lease["id"]})
    _set_unit(lease["unit_id"], "occupied")
    _, name = _unit_and_names(lease, structure)
    others = (_manager_ids(structure) | {lease["tenant_id"]}) - {current_user.id}
    _notify(others, "Notice withdrawn", f"The notice on {name} was withdrawn. The lease carries on.", "/my-rentals",
            "approved")


@leases_bp.route("/api/leases/<int:lease_id>/end", methods=["POST"])
@token_required
@_lease_action
def end_lease(current_user, lease, structure, role, data):
    if not role:
        raise Refused("The landlord or caretaker confirms move-out", 403)
    if lease["status"] not in ("active", "notice"):
        raise Refused("This lease is not running")
    now = _now()
    db.update("leases", {"status": "ended", "ended_at": now, "end_date": lease["end_date"] or now[:10],
                         "end_note": (data.get("note") or "").strip()[:500] or None, "updated_at": now},
              eq={"id": lease["id"]})
    free_unit(lease["unit_id"])
    _, name = _unit_and_names(lease, structure)
    _notify([lease["tenant_id"]], "Lease ended", f"Your lease for {name} has ended. Thank you.", "/my-rentals",
            "completed")


@leases_bp.route("/api/my-rentals", methods=["GET"])
@token_required
def my_rentals(current_user):
    tick()
    leases = _rows("SELECT * FROM leases WHERE tenant_id = ? ORDER BY CASE WHEN status IN "
                   "('reserved', 'active', 'notice') THEN 0 ELSE 1 END, created_at DESC LIMIT 50", (current_user.id,))
    apps = _rows("SELECT * FROM rental_applications WHERE applicant_id = ? ORDER BY "
                 "CASE status WHEN 'pending' THEN 0 ELSE 1 END, created_at DESC LIMIT 50", (current_user.id,))
    entries = _rows("SELECT * FROM waitlist_entries WHERE user_id = ? AND status IN ('waiting', 'offered') "
                    "ORDER BY created_at", (current_user.id,))
    return jsonify({
        "leases": [_lease_view(l, current_user) for l in leases],
        "applications": [_application_view(a) for a in apps],
        "waitlist": [_entry_view(e, mine=True) for e in entries],
    })


# ── Waiting lists ───────────────────────────────────────

def _entry_view(entry, mine=False):
    structure = _structure(entry["structure_id"])
    plot = _plot(structure["plot_id"]) if structure else None
    view = {k: entry[k] for k in ("id", "structure_id", "unit_type", "note", "status", "offer_expires_at",
                                  "created_at")}
    view["building_label"] = structure["label"] if structure else ""
    view["location"] = _location(plot)
    ahead = _rows("SELECT COUNT(*) AS n FROM waitlist_entries WHERE structure_id = ? AND status = 'waiting' "
                  "AND (created_at < ? OR (created_at = ? AND id < ?))",
                  (entry["structure_id"], entry["created_at"], entry["created_at"], entry["id"]))[0]["n"]
    view["position"] = ahead + 1 if entry["status"] == "waiting" else None
    if entry.get("offered_unit_id"):
        unit = _one("units", entry["offered_unit_id"])
        view["offered_unit"] = {"id": unit["id"], "label": unit["label"], "unit_type": unit["unit_type"],
                                "monthly_rent": unit["monthly_rent"]} if unit else None
    if not mine:
        person = _user(entry["user_id"])
        view["person"] = {"full_name": person["full_name"], "phone": person["phone"]}
    return view


@leases_bp.route("/api/waitlists", methods=["GET"])
def public_waitlists():
    tick()
    rows = _rows(
        "SELECT s.id, s.label, s.structure_type, s.plot_id, p.district, p.village, p.traditional_authority, "
        "p.plot_type, p.is_protected FROM structures s JOIN plots p ON p.id = s.plot_id "
        "WHERE s.waitlist_enabled = 1 AND s.status = 'active' AND p.status IN ('verified', 'approved') "
        f"AND (SELECT COUNT(*) FROM structure_images i WHERE i.structure_id = s.id) >= {int(min_building_photos())} "
        "ORDER BY s.label")
    out = []
    for row in rows:
        counts = _rows("SELECT unit_type, status FROM units WHERE structure_id = ?", (row["id"],))
        waiting = _rows("SELECT COUNT(*) AS n FROM waitlist_entries WHERE structure_id = ? AND status = 'waiting'",
                        (row["id"],))[0]["n"]
        out.append({
            "id": row["id"], "label": row["label"], "structure_type": row["structure_type"],
            "location": _location(row), "district": row["district"], "government": is_plot_protected(row),
            "unit_types": sorted({c["unit_type"] for c in counts}), "units": len(counts),
            "vacant": sum(1 for c in counts if c["status"] == "vacant"), "waiting": waiting,
        })
    return jsonify(out)


@leases_bp.route("/api/buildings/<int:structure_id>/waitlist", methods=["PUT"])
@token_required
def set_waitlist(current_user, structure_id):
    loaded, error = _load_for(current_user, structure_id)
    if error:
        return error
    structure, _plot_row, role = loaded
    if role not in ("owner", "admin"):
        return jsonify({"error": "Only the owner can turn the waiting list on or off"}), 403
    enabled = bool(_body().get("enabled"))
    db.update("structures", {"waitlist_enabled": 1 if enabled else 0, "updated_at": _now()},
              eq={"id": structure_id})
    if enabled:
        for unit in db.select("units", eq={"structure_id": structure_id, "status": "vacant"}):
            offer_next(unit["id"])
    else:
        for entry in db.select("waitlist_entries", eq={"structure_id": structure_id}):
            if entry["status"] in ("waiting", "offered"):
                db.update("waitlist_entries", {"status": "closed", "updated_at": _now()}, eq={"id": entry["id"]})
                _notify([entry["user_id"]], "Waiting list closed",
                        f"{structure['label']} no longer keeps a waiting list.", "/my-rentals", "rejected")
                if entry["status"] == "offered" and entry.get("offered_unit_id"):
                    _set_unit(entry["offered_unit_id"], "vacant")
    return jsonify({"waitlist_enabled": enabled})


@leases_bp.route("/api/buildings/<int:structure_id>/waitlist", methods=["GET"])
@token_required
def building_waitlist(current_user, structure_id):
    tick()
    loaded, error = _load_for(current_user, structure_id)
    if error:
        return error
    entries = _rows("SELECT * FROM waitlist_entries WHERE structure_id = ? AND status IN ('waiting', 'offered') "
                    "ORDER BY CASE status WHEN 'offered' THEN 0 ELSE 1 END, created_at, id", (structure_id,))
    return jsonify([_entry_view(e) for e in entries])


@leases_bp.route("/api/buildings/<int:structure_id>/waitlist/join", methods=["POST"])
@token_required
def join_waitlist(current_user, structure_id):
    tick()
    structure = _structure(structure_id)
    if not structure or not structure.get("waitlist_enabled"):
        return jsonify({"error": "This building does not keep a waiting list"}), 404
    if current_user.id in _manager_ids(structure):
        return jsonify({"error": "You manage this building"}), 400
    if _rows("SELECT id FROM waitlist_entries WHERE structure_id = ? AND user_id = ? AND status IN "
             "('waiting', 'offered')", (structure_id, current_user.id)):
        return jsonify({"error": "You are already on this waiting list"}), 400
    data = _body()
    unit_type = (data.get("unit_type") or "").strip().lower() or None
    if unit_type and unit_type not in UNIT_TYPES:
        return jsonify({"error": "Unknown unit type"}), 400
    now = _now()
    entry = db.insert("waitlist_entries", {
        "structure_id": structure_id, "user_id": current_user.id, "unit_type": unit_type,
        "note": (data.get("note") or "").strip()[:300] or None, "status": "waiting", "created_at": now,
        "updated_at": now,
    })
    for unit in db.select("units", eq={"structure_id": structure_id, "status": "vacant"}):
        if offer_next(unit["id"]):
            break
    return jsonify(_entry_view(_one("waitlist_entries", entry["id"]), mine=True)), 201


def _load_entry(current_user, entry_id, statuses):
    tick()
    entry = _one("waitlist_entries", entry_id)
    if not entry or entry["user_id"] != current_user.id:
        raise Refused("Waiting-list place not found", 404)
    if entry["status"] not in statuses:
        raise Refused("This offer is no longer open" if "offered" in statuses else "You are not on this list")
    return entry


@leases_bp.route("/api/waitlist/<int:entry_id>/accept", methods=["POST"])
@token_required
def accept_offer(current_user, entry_id):
    try:
        entry = _load_entry(current_user, entry_id, ("offered",))
    except Refused as exc:
        return _refused(exc)
    unit = _one("units", entry["offered_unit_id"])
    structure = _structure(entry["structure_id"])
    db.update("waitlist_entries", {"status": "accepted", "updated_at": _now()}, eq={"id": entry_id})
    app = db.insert("rental_applications", {
        "unit_id": unit["id"], "applicant_id": current_user.id, "status": "pending", "from_waitlist": 1,
        "message": "Accepted from the waiting list.", "created_at": _now(),
    })
    _notify(_manager_ids(structure), "Waiting-list offer accepted",
            f"{current_user.full_name} accepted {unit['label']} from the waiting list. Set the lease terms.",
            f"/buildings/{structure['id']}")
    return jsonify({"application_id": app["id"]}), 201


@leases_bp.route("/api/waitlist/<int:entry_id>/decline", methods=["POST"])
@token_required
def decline_offer(current_user, entry_id):
    try:
        entry = _load_entry(current_user, entry_id, ("offered",))
    except Refused as exc:
        return _refused(exc)
    db.update("waitlist_entries", {"status": "passed", "updated_at": _now()}, eq={"id": entry_id})
    free_unit(entry["offered_unit_id"])
    return jsonify({"declined": entry_id})


@leases_bp.route("/api/waitlist/<int:entry_id>/leave", methods=["POST"])
@token_required
def leave_waitlist(current_user, entry_id):
    try:
        entry = _load_entry(current_user, entry_id, ("waiting", "offered"))
    except Refused as exc:
        return _refused(exc)
    db.update("waitlist_entries", {"status": "left", "updated_at": _now()}, eq={"id": entry_id})
    if entry["status"] == "offered":
        free_unit(entry["offered_unit_id"])
    return jsonify({"left": entry_id})


@leases_bp.route("/api/buildings/<int:structure_id>/waitlist/<int:entry_id>", methods=["DELETE"])
@token_required
def remove_from_waitlist(current_user, structure_id, entry_id):
    loaded, error = _load_for(current_user, structure_id)
    if error:
        return error
    entry = _one("waitlist_entries", entry_id)
    if not entry or entry["structure_id"] != structure_id or entry["status"] not in ("waiting", "offered"):
        return jsonify({"error": "Not on the waiting list"}), 404
    db.update("waitlist_entries", {"status": "removed", "updated_at": _now()}, eq={"id": entry_id})
    _notify([entry["user_id"]], "Removed from waiting list",
            f"You were taken off the waiting list for {loaded[0]['label']}.", "/my-rentals", "rejected")
    if entry["status"] == "offered":
        free_unit(entry["offered_unit_id"])
    return jsonify({"removed": entry_id})
