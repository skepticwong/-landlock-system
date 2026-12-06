# backend/routes/settings.py
"""
Settings API.

  GET    /api/settings/public            notice banner, support phone, photo rules (no sign-in)
  GET    /api/admin/settings             every system setting, grouped (admins)
  PUT    /api/admin/settings             {"changes": {key: value}} saves them together (admins)
  DELETE /api/admin/settings/<key>       back to the default (admins)
  GET    /api/user/me/preferences        my SMS, privacy and appearance choices
  PUT    /api/user/me/preferences        {key: value} changes some of them
  PUT    /api/user/me                    my name, email and phone
"""
import re
from datetime import datetime

from flask import Blueprint, jsonify, request

from db.sqlite_db import db
from utils import settings
from utils.security import admin_required, token_required

settings_bp = Blueprint("settings", __name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _body():
    return request.get_json(silent=True) or {}


def _normalize_phone(phone):
    cleaned = "".join(c for c in str(phone or "") if c.isdigit() or c == "+").strip()
    if cleaned.startswith("+265"):
        return "0" + cleaned[4:]
    if cleaned.startswith("265"):
        return "0" + cleaned[3:]
    return cleaned


def _admin_view():
    groups = settings.describe()
    ids = {item["updated_by"] for g in groups for item in g["items"] if item["updated_by"]}
    names = {}
    for user_id in ids:
        rows = db.select("users", eq={"id": user_id})
        names[user_id] = rows[0].get("full_name") if rows else None
    for group in groups:
        for item in group["items"]:
            item["updated_by_name"] = names.get(item["updated_by"])
    return {"groups": groups}


@settings_bp.route("/api/settings/public", methods=["GET"])
def public_settings():
    return jsonify(settings.public())


@settings_bp.route("/api/admin/settings", methods=["GET"])
@admin_required
def admin_settings(current_user):
    return jsonify(_admin_view())


@settings_bp.route("/api/admin/settings", methods=["PUT"])
@admin_required
def save_admin_settings(current_user):
    changes = _body().get("changes")
    if not isinstance(changes, dict) or not changes:
        return jsonify({"error": "Nothing to save"}), 400
    merged = {**settings.get_all(), **changes}
    try:
        cleaned = {key: settings.clean_value(key, value) for key, value in merged.items()}
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    if cleaned["max_building_photos"] < cleaned["min_building_photos"]:
        return jsonify({"error": "Most photos per building must be at least the photos needed to register one"}), 400
    saved = settings.save(changes, current_user.id)
    return jsonify({"saved": saved, **_admin_view()})


@settings_bp.route("/api/admin/settings/<key>", methods=["DELETE"])
@admin_required
def reset_admin_setting(current_user, key):
    try:
        settings.reset(key, current_user.id)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404
    return jsonify({"reset": key, **_admin_view()})


@settings_bp.route("/api/user/me/preferences", methods=["GET"])
@token_required
def my_preferences(current_user):
    return jsonify(settings.user_prefs(current_user.id))


@settings_bp.route("/api/user/me/preferences", methods=["PUT"])
@token_required
def save_my_preferences(current_user):
    try:
        return jsonify(settings.save_prefs(current_user.id, _body()))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@settings_bp.route("/api/user/me", methods=["PUT"])
@token_required
def update_me(current_user):
    data = _body()
    changes = {}
    if "full_name" in data:
        name = " ".join(str(data.get("full_name") or "").split())
        if len(name) < 2:
            return jsonify({"error": "Enter your full name"}), 400
        changes["full_name"] = name[:120]
    if "email" in data:
        email = str(data.get("email") or "").strip().lower()
        if not EMAIL_RE.match(email):
            return jsonify({"error": "Enter a valid email address"}), 400
        other = db.select("users", eq={"email": email})
        if other and other[0]["id"] != current_user.id:
            return jsonify({"error": "Another account already uses this email"}), 400
        changes["email"] = email
    if "phone" in data:
        phone = _normalize_phone(data.get("phone"))
        if len(re.sub(r"\D", "", phone)) < 9:
            return jsonify({"error": "Enter a valid phone number"}), 400
        other = db.select("users", eq={"phone": phone})
        if other and other[0]["id"] != current_user.id:
            return jsonify({"error": "Another account already uses this phone number"}), 400
        changes["phone"] = phone
    if not changes:
        return jsonify({"error": "Nothing to save"}), 400
    changes["updated_at"] = datetime.now().isoformat()
    db.update("users", changes, eq={"id": current_user.id})
    user = db.select("users", eq={"id": current_user.id})[0]
    return jsonify({k: user.get(k) for k in ("id", "full_name", "email", "phone", "role", "created_at")})
