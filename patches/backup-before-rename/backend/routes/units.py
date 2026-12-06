# backend/routes/units.py
"""
Rentals, phase 1: units inside a building, caretakers, and vacant units on
the marketplace.

A "building" is a row in `structures` (a house, apartment block, office
block, market ...). Each building holds `units` (flats, rooms, shops,
stalls, offices, parking bays). The owner can let caretakers manage the
building. Superusers can manage any building, and land officials can
manage buildings on state-held (government/military/city) plots, so
government houses use the same tools.

Building management (owner, caretaker, admin)
  GET    /api/buildings                         buildings I own or manage
  GET    /api/buildings/<id>                    one building, its units, caretakers
  POST   /api/buildings/<id>/units              add one unit or a range ("S1".."S24")
  PUT    /api/units/<id>                        change a unit
  DELETE /api/units/<id>                        remove a unit that is not occupied
Caretakers (owner or admin only)
  POST   /api/buildings/<id>/managers           grant by phone number
  DELETE /api/buildings/<id>/managers/<mid>     revoke
Public: GET /api/rental-buildings/<id>  a building with its units still free to rent

Building photos (owner, caretaker, admin)
  POST   /api/buildings/<id>/photos             add photos (multipart, field "photos")
  DELETE /api/buildings/<id>/photos/<photo_id>  remove one, never below the minimum
  PUT    /api/buildings/<id>/photos/<photo_id>  {caption} text shown under one photo
  PUT    /api/buildings/<id>/photos             {caption} the same text under every photo
  Uploads may send "captions": a JSON list of texts in the same order as the photos.

Unit photos (optional, up to the max_unit_photos setting; shown before the building's photos)
  POST   /api/units/<id>/photos                 add (multipart "photos", optional "captions")
  PUT    /api/units/<id>/photos/<photo_id>      {caption}
  DELETE /api/units/<id>/photos/<photo_id>
  A building is registered with at least min_building_photos() photos (a system setting) (see
  create_structure in app.py), and units of a building with fewer are not
  shown on the marketplace.
Marketplace (public)
  GET    /api/rentals                           vacant, advertised units + filters
  GET    /api/rentals/<unit_id>                 one rental
  POST   /api/rentals/<unit_id>/enquire         same as /apply (see routes/leases.py)
"""
import json
import os
import re
import uuid
from datetime import datetime

from flask import Blueprint, jsonify, request, send_from_directory

from db.sqlite_db import db, get_db_connection
from utils.notifications import create_notification
from utils.plot_protection import is_plot_protected
from utils import settings
from utils.security import token_required

units_bp = Blueprint("units", __name__)

UNIT_TYPES = ("flat", "room", "house", "shop", "stall", "office", "warehouse", "parking", "other")
UNIT_STATUSES = ("vacant", "reserved", "occupied", "notice")
LISTABLE_PLOT_STATUSES = ("verified", "approved")
MAX_UNITS_PER_REQUEST = 300
MAX_UNITS_PER_BUILDING = 2000
LABEL_RE = re.compile(r"^[\w .\-/#]{1,40}$")

# Photo rules are system settings (utils/settings.py): an admin can change them.
def min_building_photos():
    return settings.get("min_building_photos")


def max_building_photos():
    return max(settings.get("max_building_photos"), min_building_photos())


def max_unit_photos():
    return settings.get("max_unit_photos")


PHOTO_MAX_BYTES = 5 * 1024 * 1024
PHOTO_FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads", "structures")
# File signatures, so a renamed PDF or script is not stored as a "photo"
_PHOTO_MAGIC = ((b"\xff\xd8\xff", "jpg"), (b"\x89PNG\r\n\x1a\n", "png"), (b"GIF87a", "gif"), (b"GIF89a", "gif"))


def _body():
    return request.get_json(silent=True) or {}


def _now():
    return datetime.now().isoformat()


def _rows(sql, params=()):
    conn = get_db_connection()
    conn.row_factory = lambda cursor, row: {c[0]: row[i] for i, c in enumerate(cursor.description)}
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def _int(value, field, minimum=0):
    if value in (None, ""):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be a whole number")
    if number < minimum:
        raise ValueError(f"{field} cannot be below {minimum}")
    return number


def _float(value, field):
    if value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be a number")
    if number < 0:
        raise ValueError(f"{field} cannot be negative")
    return number


def _normalize_phone(phone):
    cleaned = "".join(c for c in str(phone or "") if c.isdigit() or c == "+")
    if cleaned.startswith("+265"):
        return "0" + cleaned[4:]
    if cleaned.startswith("265"):
        return "0" + cleaned[3:]
    return cleaned


# ── Photos ──────────────────────────────────────────────

def _photo_kind(head):
    for magic, ext in _PHOTO_MAGIC:
        if head.startswith(magic):
            return ext
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def read_photos(files):
    """Check uploaded photos before anything is saved.
    Returns [(bytes, ext, original_name)] or raises ValueError."""
    photos = []
    for f in files:
        if not f or not f.filename:
            continue
        data = f.read(PHOTO_MAX_BYTES + 1)
        if len(data) > PHOTO_MAX_BYTES:
            raise ValueError(f"{f.filename} is larger than 5 MB")
        ext = _photo_kind(data[:16])
        if not ext:
            raise ValueError(f"{f.filename} is not a photo (use JPG, PNG or WebP)")
        photos.append((data, ext, f.filename[:120]))
    return photos


CAPTION_MAX = 200


def clean_caption(text):
    return " ".join(str(text or "").split())[:CAPTION_MAX] or None


def read_captions(raw):
    """The "captions" form field: a JSON list of texts, one per photo, in order."""
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except (TypeError, ValueError):
        return []
    return [clean_caption(t) for t in items] if isinstance(items, list) else []


def _write_photos(photos, user_id, captions):
    os.makedirs(PHOTO_FOLDER, exist_ok=True)
    now = _now()
    captions = list(captions or [])
    rows = []
    for i, (data, ext, name) in enumerate(photos):
        filename = f"{uuid.uuid4().hex}.{ext}"
        with open(os.path.join(PHOTO_FOLDER, filename), "wb") as out:
            out.write(data)
        rows.append({"image_path": f"/uploads/structures/{filename}", "image_filename": name,
                     "uploaded_by": user_id, "created_at": now,
                     "caption": captions[i] if i < len(captions) else None})
    return rows


def save_photos(structure_id, photos, user_id, captions=None):
    rows = [{**r, "structure_id": structure_id} for r in _write_photos(photos, user_id, captions)]
    return db.insert("structure_images", rows) if rows else []


def save_unit_photos(unit_id, photos, user_id, captions=None):
    rows = [{**r, "unit_id": unit_id} for r in _write_photos(photos, user_id, captions)]
    return db.insert("unit_images", rows) if rows else []


def _remove_photo_file(image_path):
    try:
        os.remove(os.path.join(PHOTO_FOLDER, os.path.basename(image_path)))
    except OSError:
        pass


def unit_photos(unit_id):
    return _rows("SELECT id, image_path, caption FROM unit_images WHERE unit_id = ? ORDER BY id", (unit_id,))


def unit_photos_for(unit_ids):
    """{unit_id: [photos]} for many units in one query."""
    ids = list(unit_ids)
    if not ids:
        return {}
    out = {}
    marks = ",".join("?" * len(ids))
    for p in _rows(f"SELECT id, unit_id, image_path, caption FROM unit_images WHERE unit_id IN ({marks}) ORDER BY id",
                   tuple(ids)):
        out.setdefault(p["unit_id"], []).append({"id": p["id"], "image_path": p["image_path"], "caption": p["caption"]})
    return out


def building_photos(structure_id):
    return _rows("SELECT id, image_path, caption FROM structure_images WHERE structure_id = ? ORDER BY id",
                 (structure_id,))


@units_bp.route("/uploads/structures/<path:filename>", methods=["GET"])
def serve_building_photo(filename):
    return send_from_directory(PHOTO_FOLDER, filename)


# ── Access ──────────────────────────────────────────────

def _structure(structure_id):
    rows = db.select("structures", eq={"id": structure_id})
    return rows[0] if rows else None


def _plot(plot_id):
    rows = db.select("plots", eq={"id": plot_id})
    return rows[0] if rows else None


def _is_caretaker(user_id, structure_id):
    return bool(db.select("building_managers",
                          eq={"structure_id": structure_id, "user_id": user_id, "status": "active"}))


def _role(user, structure, plot=None):
    """'owner', 'admin', 'caretaker' or None."""
    if structure["user_id"] == user.id:
        return "owner"
    if user.is_superuser:
        return "admin"
    if user.role == "official":
        plot = plot or _plot(structure["plot_id"])
        if is_plot_protected(plot):
            return "admin"
    if _is_caretaker(user.id, structure["id"]):
        return "caretaker"
    return None


def _load_for(user, structure_id):
    """(structure, plot, role) or a Flask error response."""
    structure = _structure(structure_id)
    if not structure:
        return None, (jsonify({"error": "Building not found"}), 404)
    plot = _plot(structure["plot_id"])
    role = _role(user, structure, plot)
    if not role:
        return None, (jsonify({"error": "You do not manage this building"}), 403)
    return (structure, plot, role), None


# ── Shapes ──────────────────────────────────────────────

def _location(plot):
    if not plot:
        return ""
    parts = [plot.get("village"), plot.get("traditional_authority"), plot.get("district")]
    return ", ".join(p for p in parts if p)


def _decode(value):
    if isinstance(value, str):
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return None
    return value


def _unit(row):
    row = dict(row)
    row["advertised"] = bool(row.get("advertised"))
    return row


def _counts(structure_id):
    counts = {status: 0 for status in UNIT_STATUSES}
    for row in _rows("SELECT status, COUNT(*) AS n FROM units WHERE structure_id = ? GROUP BY status",
                     (structure_id,)):
        counts[row["status"]] = row["n"]
    counts["total"] = sum(counts[s] for s in UNIT_STATUSES)
    return counts


def _building_summary(structure, plot, role):
    return {
        "id": structure["id"],
        "label": structure["label"],
        "structure_type": structure["structure_type"],
        "description": structure.get("description") or "",
        "status": structure.get("status"),
        "plot_id": structure["plot_id"],
        "plot_name": (plot or {}).get("plot_name"),
        "location": _location(plot),
        "government": is_plot_protected(plot),
        "role": role,
        "counts": _counts(structure["id"]),
        "waitlist_enabled": bool(structure.get("waitlist_enabled")),
        "photos": building_photos(structure["id"]),
        "min_photos": min_building_photos(),
        "pending_applications": _rows(
            "SELECT COUNT(*) AS n FROM rental_applications a JOIN units u ON u.id = a.unit_id "
            "WHERE u.structure_id = ? AND a.status = 'pending'", (structure["id"],))[0]["n"],
    }


def _managers(structure_id):
    return _rows(
        "SELECT m.id, m.user_id, m.created_at, u.full_name, u.phone "
        "FROM building_managers m JOIN users u ON u.id = m.user_id "
        "WHERE m.structure_id = ? AND m.status = 'active' ORDER BY m.created_at",
        (structure_id,),
    )


# ── Buildings ───────────────────────────────────────────

@units_bp.route("/api/buildings", methods=["GET"])
@token_required
def list_buildings(current_user):
    from routes.leases import tick
    tick()
    owned = _rows("SELECT * FROM structures WHERE user_id = ? ORDER BY created_at DESC", (current_user.id,))
    managed = _rows(
        "SELECT s.* FROM structures s JOIN building_managers m ON m.structure_id = s.id "
        "WHERE m.user_id = ? AND m.status = 'active' AND s.user_id != ? ORDER BY s.created_at DESC",
        (current_user.id, current_user.id),
    )
    government = []
    if current_user.is_superuser or current_user.role == "official":
        government = [
            s for s in _rows("SELECT s.*, p.plot_type, p.is_protected FROM structures s "
                             "JOIN plots p ON p.id = s.plot_id WHERE s.user_id != ? ORDER BY s.created_at DESC",
                             (current_user.id,))
            if is_plot_protected(s)
        ]
    seen, result = set(), []
    for group, fallback in ((owned, "owner"), (managed, "caretaker"), (government, "admin")):
        for structure in group:
            if structure["id"] in seen:
                continue
            seen.add(structure["id"])
            plot = _plot(structure["plot_id"])
            result.append(_building_summary(structure, plot, _role(current_user, structure, plot) or fallback))
    return jsonify(result)


@units_bp.route("/api/buildings/<int:structure_id>", methods=["GET"])
@token_required
def get_building(current_user, structure_id):
    from routes.leases import lease_summaries, tick
    tick()
    loaded, error = _load_for(current_user, structure_id)
    if error:
        return error
    structure, plot, role = loaded
    body = _building_summary(structure, plot, role)
    body["amenities"] = _decode(structure.get("amenities")) or []
    extras = lease_summaries(structure_id)
    unit_rows = _rows("SELECT * FROM units WHERE structure_id = ? ORDER BY floor, length(label), label",
                      (structure_id,))
    own = unit_photos_for(u["id"] for u in unit_rows)
    body["units"] = [{**_unit(u), **extras.get(u["id"], {}), "photos": own.get(u["id"], [])} for u in unit_rows]
    body["max_unit_photos"] = max_unit_photos()
    if role in ("owner", "admin"):
        body["managers"] = _managers(structure_id)
    else:
        body["managers"] = []
    owner = db.select("users", eq={"id": structure["user_id"]})
    body["owner_name"] = owner[0].get("full_name") if owner else ""
    return jsonify(body)


# ── Units ───────────────────────────────────────────────

def _unit_fields(data, partial=False):
    """Validated column values from a request body."""
    fields = {}
    if not partial or "unit_type" in data:
        unit_type = (data.get("unit_type") or "flat").strip().lower()
        if unit_type not in UNIT_TYPES:
            raise ValueError(f"unit_type must be one of: {', '.join(UNIT_TYPES)}")
        fields["unit_type"] = unit_type
    if not partial or "status" in data:
        status = (data.get("status") or "vacant").strip().lower()
        if status not in UNIT_STATUSES:
            raise ValueError(f"status must be one of: {', '.join(UNIT_STATUSES)}")
        fields["status"] = status
    if "floor" in data or not partial:
        floor = data.get("floor")
        fields["floor"] = str(floor).strip()[:20] if floor not in (None, "") else None
    for name in ("bedrooms", "bathrooms"):
        if name in data or not partial:
            fields[name] = _int(data.get(name), name)
    if "size_sqm" in data or not partial:
        fields["size_sqm"] = _float(data.get("size_sqm"), "size_sqm")
    if "monthly_rent" in data or not partial:
        fields["monthly_rent"] = _float(data.get("monthly_rent"), "monthly_rent")
    if "advertised" in data or not partial:
        fields["advertised"] = 1 if data.get("advertised", True) else 0
    if "description" in data or not partial:
        fields["description"] = (data.get("description") or "").strip()[:1000]
    return fields


def _labels_from(data):
    """One label, a list of labels, or a numbered range like S1..S24."""
    if data.get("labels") is not None:
        labels = data["labels"]
        if not isinstance(labels, list):
            raise ValueError("labels must be a list")
        labels = [str(label).strip() for label in labels]
    elif data.get("range_from") not in (None, "") or data.get("range_to") not in (None, ""):
        start = _int(data.get("range_from"), "range_from")
        end = _int(data.get("range_to"), "range_to")
        if start is None or end is None:
            raise ValueError("range_from and range_to are both needed")
        if end < start:
            raise ValueError("range_to must not be smaller than range_from")
        if end - start + 1 > MAX_UNITS_PER_REQUEST:
            raise ValueError(f"You can add at most {MAX_UNITS_PER_REQUEST} units at once")
        prefix = str(data.get("prefix") or "").strip()
        width = len(str(end)) if data.get("pad") else 0
        labels = [f"{prefix}{str(n).zfill(width)}" for n in range(start, end + 1)]
    else:
        labels = [str(data.get("label") or "").strip()]

    labels = [label for label in labels if label]
    if not labels:
        raise ValueError("Give a unit name, or a range of numbers")
    if len(labels) > MAX_UNITS_PER_REQUEST:
        raise ValueError(f"You can add at most {MAX_UNITS_PER_REQUEST} units at once")
    for label in labels:
        if not LABEL_RE.match(label):
            raise ValueError(f"'{label}' is not a valid unit name (letters, numbers, - . / # only)")
    return labels


@units_bp.route("/api/buildings/<int:structure_id>/units", methods=["POST"])
@token_required
def add_units(current_user, structure_id):
    loaded, error = _load_for(current_user, structure_id)
    if error:
        return error
    data = _body()
    try:
        labels = _labels_from(data)
        fields = _unit_fields(data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    existing = {row["label"].lower() for row in _rows("SELECT label FROM units WHERE structure_id = ?",
                                                      (structure_id,))}
    if len(existing) + len(labels) > MAX_UNITS_PER_BUILDING:
        return jsonify({"error": f"A building can hold at most {MAX_UNITS_PER_BUILDING} units"}), 400

    now = _now()
    created, skipped = [], []
    for label in labels:
        if label.lower() in existing:
            skipped.append(label)
            continue
        existing.add(label.lower())
        created.append({**fields, "structure_id": structure_id, "label": label,
                        "created_at": now, "updated_at": now})
    rows = db.insert("units", created) if created else []
    from routes.leases import offer_next
    for row in rows:
        if row["status"] == "vacant":
            offer_next(row["id"])
    return jsonify({"created": [_unit(r) for r in rows], "skipped": skipped}), 201


def _load_unit(current_user, unit_id):
    rows = db.select("units", eq={"id": unit_id})
    if not rows:
        return None, (jsonify({"error": "Unit not found"}), 404)
    unit = rows[0]
    loaded, error = _load_for(current_user, unit["structure_id"])
    if error:
        return None, error
    return (unit, *loaded), None


@units_bp.route("/api/units/<int:unit_id>", methods=["PUT"])
@token_required
def update_unit(current_user, unit_id):
    loaded, error = _load_unit(current_user, unit_id)
    if error:
        return error
    unit = loaded[0]
    data = _body()
    try:
        fields = _unit_fields(data, partial=True)
        if "label" in data:
            label = _labels_from({"label": data["label"]})[0]
            clash = _rows("SELECT id FROM units WHERE structure_id = ? AND lower(label) = lower(?) AND id != ?",
                          (unit["structure_id"], label, unit_id))
            if clash:
                raise ValueError(f"There is already a unit called {label}")
            fields["label"] = label
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if not fields:
        return jsonify({"error": "Nothing to change"}), 400
    from routes.leases import offer_next, unit_is_locked
    if fields.get("status", unit["status"]) != unit["status"] and unit_is_locked(unit_id):
        return jsonify({"error": "A lease or waiting-list offer decides this unit's state. "
                                 "Use the lease actions instead."}), 400
    fields["updated_at"] = _now()
    updated = db.update("units", fields, eq={"id": unit_id})
    if fields.get("status") == "vacant" and unit["status"] != "vacant":
        offer_next(unit_id)
        updated = db.select("units", eq={"id": unit_id})
    return jsonify(_unit(updated[0] if updated else {**unit, **fields}))


@units_bp.route("/api/units/<int:unit_id>", methods=["DELETE"])
@token_required
def delete_unit(current_user, unit_id):
    loaded, error = _load_unit(current_user, unit_id)
    if error:
        return error
    unit = loaded[0]
    from routes.leases import unit_is_locked
    if unit_is_locked(unit_id):
        return jsonify({"error": "This unit has a lease, a reservation or a waiting-list offer. Close that first."}), 400
    if unit["status"] in ("occupied", "notice"):
        return jsonify({"error": "Someone lives or trades in this unit. Mark it vacant before removing it."}), 400
    for p in unit_photos(unit_id):
        _remove_photo_file(p["image_path"])
    db.delete("unit_images", eq={"unit_id": unit_id})
    db.delete("units", eq={"id": unit_id})
    return jsonify({"deleted": unit_id})


@units_bp.route("/api/buildings/<int:structure_id>/photos", methods=["POST"])
@token_required
def add_building_photos(current_user, structure_id):
    loaded, error = _load_for(current_user, structure_id)
    if error:
        return error
    try:
        photos = read_photos(request.files.getlist("photos"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if not photos:
        return jsonify({"error": "Choose at least one photo"}), 400
    have = len(building_photos(structure_id))
    most = max_building_photos()
    if have + len(photos) > most:
        return jsonify({"error": f"A building can have at most {most} photos "
                                 f"({max(0, most - have)} more)"}), 400
    save_photos(structure_id, photos, current_user.id, read_captions(request.form.get("captions")))
    return jsonify(building_photos(structure_id)), 201


@units_bp.route("/api/buildings/<int:structure_id>/photos/<int:photo_id>", methods=["PUT"])
@token_required
def caption_building_photo(current_user, structure_id, photo_id):
    loaded, error = _load_for(current_user, structure_id)
    if error:
        return error
    if not any(p["id"] == photo_id for p in building_photos(structure_id)):
        return jsonify({"error": "Photo not found"}), 404
    caption = clean_caption((request.get_json(silent=True) or {}).get("caption"))
    db.update("structure_images", {"caption": caption}, eq={"id": photo_id})
    return jsonify(building_photos(structure_id))


@units_bp.route("/api/buildings/<int:structure_id>/photos", methods=["PUT"])
@token_required
def caption_all_building_photos(current_user, structure_id):
    loaded, error = _load_for(current_user, structure_id)
    if error:
        return error
    caption = clean_caption((request.get_json(silent=True) or {}).get("caption"))
    db.update("structure_images", {"caption": caption}, eq={"structure_id": structure_id})
    return jsonify(building_photos(structure_id))


@units_bp.route("/api/buildings/<int:structure_id>/photos/<int:photo_id>", methods=["DELETE"])
@token_required
def delete_building_photo(current_user, structure_id, photo_id):
    loaded, error = _load_for(current_user, structure_id)
    if error:
        return error
    photos = building_photos(structure_id)
    photo = next((p for p in photos if p["id"] == photo_id), None)
    if not photo:
        return jsonify({"error": "Photo not found"}), 404
    if len(photos) <= min_building_photos():
        return jsonify({"error": f"A building needs at least {min_building_photos()} photos. "
                                 "Add another before removing this one."}), 400
    db.delete("structure_images", eq={"id": photo_id})
    try:
        os.remove(os.path.join(PHOTO_FOLDER, os.path.basename(photo["image_path"])))
    except OSError:
        pass
    return jsonify(building_photos(structure_id))


@units_bp.route("/api/units/<int:unit_id>/photos", methods=["POST"])
@token_required
def add_unit_photos(current_user, unit_id):
    loaded, error = _load_unit(current_user, unit_id)
    if error:
        return error
    try:
        photos = read_photos(request.files.getlist("photos"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if not photos:
        return jsonify({"error": "Choose at least one photo"}), 400
    have = len(unit_photos(unit_id))
    most = max_unit_photos()
    if have + len(photos) > most:
        return jsonify({"error": f"A unit can have at most {most} photos of its own "
                                 f"({max(0, most - have)} more)"}), 400
    save_unit_photos(unit_id, photos, current_user.id, read_captions(request.form.get("captions")))
    return jsonify(unit_photos(unit_id)), 201


@units_bp.route("/api/units/<int:unit_id>/photos/<int:photo_id>", methods=["PUT", "DELETE"])
@token_required
def change_unit_photo(current_user, unit_id, photo_id):
    loaded, error = _load_unit(current_user, unit_id)
    if error:
        return error
    photo = next((p for p in unit_photos(unit_id) if p["id"] == photo_id), None)
    if not photo:
        return jsonify({"error": "Photo not found"}), 404
    if request.method == "DELETE":
        db.delete("unit_images", eq={"id": photo_id})
        _remove_photo_file(photo["image_path"])
    else:
        caption = clean_caption((request.get_json(silent=True) or {}).get("caption"))
        db.update("unit_images", {"caption": caption}, eq={"id": photo_id})
    return jsonify(unit_photos(unit_id))


# ── Caretakers ──────────────────────────────────────────

@units_bp.route("/api/buildings/<int:structure_id>/managers", methods=["POST"])
@token_required
def add_manager(current_user, structure_id):
    loaded, error = _load_for(current_user, structure_id)
    if error:
        return error
    structure, _plot_row, role = loaded
    if role not in ("owner", "admin"):
        return jsonify({"error": "Only the owner can choose caretakers"}), 403

    phone = _normalize_phone(_body().get("phone"))
    if len(phone) < 9:
        return jsonify({"error": "Enter the caretaker's phone number"}), 400
    candidates = {phone, "+265" + phone[1:], "265" + phone[1:]} if phone.startswith("0") else {phone}
    placeholders = ",".join("?" * len(candidates))
    users = _rows(f"SELECT id, full_name, phone FROM users WHERE phone IN ({placeholders})", tuple(candidates))
    if not users:
        return jsonify({"error": "No LandLock account uses that phone number. Ask them to sign up first."}), 404
    user = users[0]
    if user["id"] == structure["user_id"]:
        return jsonify({"error": "The owner already manages this building"}), 400
    if _is_caretaker(user["id"], structure_id):
        return jsonify({"error": f"{user['full_name']} is already a caretaker here"}), 400

    row = db.insert("building_managers", {
        "structure_id": structure_id, "user_id": user["id"], "granted_by": current_user.id,
        "status": "active", "created_at": _now(),
    })
    create_notification(
        user["id"], "approved", "You are now a caretaker",
        f"You can now manage units in {structure['label']}.", f"/buildings/{structure_id}",
    )
    return jsonify({"id": row["id"], "user_id": user["id"], "full_name": user["full_name"],
                    "phone": user["phone"], "created_at": row["created_at"]}), 201


@units_bp.route("/api/buildings/<int:structure_id>/managers/<int:manager_id>", methods=["DELETE"])
@token_required
def remove_manager(current_user, structure_id, manager_id):
    loaded, error = _load_for(current_user, structure_id)
    if error:
        return error
    structure, _plot_row, role = loaded
    if role not in ("owner", "admin"):
        return jsonify({"error": "Only the owner can remove caretakers"}), 403
    rows = db.select("building_managers", eq={"id": manager_id, "structure_id": structure_id, "status": "active"})
    if not rows:
        return jsonify({"error": "Caretaker not found"}), 404
    db.update("building_managers", {"status": "revoked", "revoked_at": _now()}, eq={"id": manager_id})
    create_notification(
        rows[0]["user_id"], "rejected", "Caretaker access ended",
        f"You no longer manage {structure['label']}.", None,
    )
    return jsonify({"revoked": manager_id})


# ── Marketplace ─────────────────────────────────────────

def rental_sql():
    """Advertised vacant units in buildings with enough photos (the minimum is a setting)."""
    return (
        "SELECT u.*, s.label AS building_label, s.structure_type, s.amenities, s.plot_id, s.user_id AS owner_id, "
        "s.waitlist_enabled, (SELECT COUNT(*) FROM units x WHERE x.structure_id = s.id) AS building_units, "
        "p.district, p.village, p.traditional_authority, p.plot_type, p.is_protected "
        "FROM units u JOIN structures s ON s.id = u.structure_id JOIN plots p ON p.id = s.plot_id "
        "WHERE u.status = 'vacant' AND u.advertised = 1 AND u.monthly_rent IS NOT NULL "
        "AND s.status = 'active' AND p.status IN ('verified', 'approved') "
        f"AND (SELECT COUNT(*) FROM structure_images i WHERE i.structure_id = s.id) >= {int(min_building_photos())}"
    )


def _cover(plot_id, structure_id=None):
    if structure_id:
        photos = building_photos(structure_id)
        if photos:
            return photos[0]["image_path"]
    media = _rows("SELECT file_path FROM plot_media WHERE plot_id = ? AND (media_type IS NULL OR media_type = 'image') "
                  "ORDER BY id LIMIT 1", (plot_id,))
    return media[0]["file_path"] if media else None


def _rental(row, detail=False):
    rental = {
        "id": row["id"],
        "label": row["label"],
        "unit_type": row["unit_type"],
        "floor": row.get("floor"),
        "bedrooms": row.get("bedrooms"),
        "bathrooms": row.get("bathrooms"),
        "size_sqm": row.get("size_sqm"),
        "monthly_rent": row["monthly_rent"],
        "building_id": row["structure_id"],
        "building_label": row["building_label"],
        "structure_type": row["structure_type"],
        "plot_id": row["plot_id"],
        "district": row.get("district"),
        "location": _location(row),
        "government": is_plot_protected(row),
        "cover_image": _cover(row["plot_id"], row["structure_id"]),
        "unit_photo": None,
        "created_at": row.get("created_at"),
        # How big the building is, so the marketplace can show one card per
        # building ("3 of 12 flats left") instead of one card per unit.
        "building_units": row.get("building_units") or 1,
    }
    own = unit_photos(row["id"])
    if own:
        rental["unit_photo"] = own[0]["image_path"]
    if detail:
        rental["description"] = row.get("description") or ""
        rental["amenities"] = _decode(row.get("amenities")) or []
        # This unit's own photos first, then the building's
        rental["photos"] = [{"url": p["image_path"], "caption": p["caption"] or "", "own": True} for p in own] + \
                           [{"url": p["image_path"], "caption": p["caption"] or "", "own": False}
                            for p in building_photos(row["structure_id"])]
        rental["vacant_in_building"] = _rows(
            "SELECT COUNT(*) AS n FROM units WHERE structure_id = ? AND status = 'vacant' AND advertised = 1",
            (row["structure_id"],),
        )[0]["n"]
    return rental


@units_bp.route("/api/rentals", methods=["GET"])
def list_rentals():
    from routes.leases import tick
    tick()
    args = request.args
    sql, params = rental_sql(), []
    unit_type = (args.get("unit_type") or "").strip().lower()
    if unit_type:
        if unit_type not in UNIT_TYPES:
            return jsonify({"error": "Unknown unit type"}), 400
        sql += " AND u.unit_type = ?"
        params.append(unit_type)
    try:
        min_bedrooms = _int(args.get("min_bedrooms"), "min_bedrooms")
        min_rent = _float(args.get("min_rent"), "min_rent")
        max_rent = _float(args.get("max_rent"), "max_rent")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if min_bedrooms:
        sql += " AND COALESCE(u.bedrooms, 0) >= ?"
        params.append(min_bedrooms)
    if min_rent is not None:
        sql += " AND u.monthly_rent >= ?"
        params.append(min_rent)
    if max_rent is not None:
        sql += " AND u.monthly_rent <= ?"
        params.append(max_rent)
    district = (args.get("district") or "").strip()
    if district:
        sql += " AND p.district = ?"
        params.append(district)
    q = (args.get("q") or "").strip()
    if q:
        like = f"%{q}%"
        sql += (" AND (u.label LIKE ? OR s.label LIKE ? OR p.district LIKE ? OR p.village LIKE ? "
                "OR p.traditional_authority LIKE ?)")
        params += [like] * 5
    sort = args.get("sort")
    sql += " ORDER BY u.monthly_rent ASC" if sort == "rent_asc" else \
        " ORDER BY u.monthly_rent DESC" if sort == "rent_desc" else " ORDER BY u.updated_at DESC"
    sql += " LIMIT 500"
    return jsonify([_rental(row) for row in _rows(sql, tuple(params))])


def _public_rental(unit_id):
    rows = _rows(rental_sql() + " AND u.id = ?", (unit_id,))
    return rows[0] if rows else None


@units_bp.route("/api/rentals/<int:unit_id>", methods=["GET"])
def get_rental(unit_id):
    from routes.leases import tick
    tick()
    row = _public_rental(unit_id)
    if not row:
        return jsonify({"available": False}), 404
    return jsonify({"available": True, **_rental(row, detail=True)})


@units_bp.route("/api/rental-buildings/<int:structure_id>", methods=["GET"])
def get_rental_building(structure_id):
    """Public page of a building with units to let: photos, what it has, and
    every unit still free, so people see how many are left in one place."""
    from routes.leases import tick
    tick()
    rows = _rows(rental_sql() + " AND s.id = ? ORDER BY COALESCE(u.floor, 0), u.monthly_rent, u.label", (structure_id,))
    structure = _structure(structure_id)
    plot = _plot(structure["plot_id"]) if structure else None
    if not structure or structure.get("status") != "active" or not plot \
            or plot.get("status") not in ("verified", "approved") \
            or len(building_photos(structure_id)) < min_building_photos():
        return jsonify({"available": False}), 404
    total = _counts(structure_id)
    units = [_rental(row) for row in rows]
    return jsonify({
        "available": True,
        "id": structure["id"],
        "label": structure["label"],
        "structure_type": structure["structure_type"],
        "description": structure.get("description") or "",
        "amenities": _decode(structure.get("amenities")) or [],
        "location": _location(plot),
        "district": plot.get("district"),
        "government": is_plot_protected(plot),
        "photos": [{"url": p["image_path"], "caption": p["caption"] or ""} for p in building_photos(structure_id)],
        "total_units": total["total"],
        "units_left": len(units),
        "waitlist_enabled": bool(structure.get("waitlist_enabled")),
        "units": units,
    })


@units_bp.route("/api/rentals/<int:unit_id>/enquire", methods=["POST"])
@token_required
def enquire_rental(current_user, unit_id):
    """Kept for older pages: an enquiry is now a rental application."""
    from routes.leases import submit_application
    return submit_application(current_user, unit_id)
