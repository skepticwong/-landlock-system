# backend/routes/helpers.py
"""
Helpers: an owner lets someone act for them on ONE plot (FR-10.2 to 10.4).

  GET  /api/grants/options                 kinds of help and how long it can last
  GET  /api/grants                         {given, helping, plots}: help I gave, help I give, my plots
  POST /api/grants                         owner invites {plot_id, capability, days, note?, phone?}
  GET  /api/grants/code/<code>             what an invite would let me do
  POST /api/grants/code/<code>/accept      take up the invite
  POST /api/grants/<id>/end                owner stops the help, or the helper steps down
  GET  /api/plots/<id>/history             audit trail for the owner and current helpers
  GET  /api/me/work                        which extra tools to show (helping, companies)
"""
from flask import Blueprint, jsonify, request

from db.sqlite_db import db
from utils import access as A
from utils.notifications import create_notification
from utils.security import token_required

helpers_bp = Blueprint("helpers", __name__)
HELPERS_LINK = "/helpers"


def _body():
    return request.get_json(silent=True) or {}


def _phone(value):
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    if digits.startswith("265"):
        digits = "0" + digits[3:]
    return digits


def _plot_name(plot):
    return (plot or {}).get("plot_name") or f"Plot {(plot or {}).get('id', '')}".strip()


def _grant_payload(g, viewer_id):
    plot = A.one("SELECT id, plot_name, district, user_id FROM plots WHERE id = ?", (g["plot_id"],)) or {}
    owner = A.one("SELECT id, full_name FROM users WHERE id = ?", (g["owner_id"],)) or {}
    helper = A.one("SELECT id, full_name, phone FROM users WHERE id = ?", (g["grantee_id"],)) if g.get("grantee_id") else None
    cap = A.CAPABILITIES.get(g["capability"], {})
    listing = A.one("SELECT id, title, status, asking_price, listing_type FROM land_listings WHERE plot_id = ? "
                    "ORDER BY CASE status WHEN 'active' THEN 0 ELSE 1 END, id DESC LIMIT 1", (g["plot_id"],))
    out = {
        "id": g["id"],
        "plot_id": g["plot_id"],
        "plot_name": _plot_name(plot),
        "district": plot.get("district"),
        "capability": g["capability"],
        "capability_label": cap.get("label", g["capability"]),
        "capability_help": cap.get("help", ""),
        "powers": list(cap.get("powers", ())),
        "status": g["status"],
        "days": g["days"],
        "note": g.get("note"),
        "expires_at": g.get("expires_at"),
        "accepted_at": g.get("accepted_at"),
        "ended_at": g.get("ended_at"),
        "created_at": g.get("created_at"),
        "owner_id": g["owner_id"],
        "owner_name": owner.get("full_name") or "The owner",
        "helper_id": g.get("grantee_id"),
        "helper_name": (helper or {}).get("full_name"),
        "listing": listing,
    }
    if viewer_id == g["owner_id"]:
        if g["status"] == "invited":
            out.update({"code": g["code"], "invite_expires_at": g.get("invite_expires_at")})
        out["helper_phone"] = (helper or {}).get("phone")
    return out


@helpers_bp.route("/api/grants/options", methods=["GET"])
def grant_options():
    return jsonify({
        "capabilities": [{"value": k, "label": v["label"], "help": v["help"], "powers": list(v["powers"])}
                         for k, v in A.CAPABILITIES.items()],
        "durations": list(A.DURATIONS),
        "default_days": A.DEFAULT_DAYS,
    })


@helpers_bp.route("/api/grants", methods=["GET"])
@token_required
def list_grants(current_user):
    A.tick()
    given = A.rows("SELECT * FROM representation_grants WHERE owner_id = ? ORDER BY "
                   "CASE status WHEN 'active' THEN 0 WHEN 'invited' THEN 1 ELSE 2 END, created_at DESC",
                   (current_user.id,))
    helping = A.rows("SELECT * FROM representation_grants WHERE grantee_id = ? AND status = 'active' "
                     "ORDER BY accepted_at DESC", (current_user.id,))
    plots = A.rows("SELECT id, plot_name, district, status FROM plots WHERE user_id = ? ORDER BY id DESC",
                   (current_user.id,))
    return jsonify({
        "given": [_grant_payload(g, current_user.id) for g in given],
        "helping": [_grant_payload(g, current_user.id) for g in helping],
        "plots": [{"id": p["id"], "name": _plot_name(p), "district": p.get("district"), "status": p.get("status")}
                  for p in plots],
    })


@helpers_bp.route("/api/grants", methods=["POST"])
@token_required
def create_grant(current_user):
    data = _body()
    plot = A.one("SELECT * FROM plots WHERE id = ?", (data.get("plot_id"),)) if data.get("plot_id") else None
    if not plot:
        return jsonify({"error": "Choose one of your plots"}), 400
    if plot["user_id"] != current_user.id:
        return jsonify({"error": "Only the owner of this plot can ask someone to help with it"}), 403
    capability = data.get("capability")
    if capability not in A.CAPABILITIES:
        return jsonify({"error": "Choose what they can do"}), 400
    try:
        days = int(data.get("days") or A.DEFAULT_DAYS)
    except (TypeError, ValueError):
        days = 0
    if days not in A.DURATIONS:
        return jsonify({"error": f"Choose {', '.join(str(d) for d in A.DURATIONS)} days"}), 400
    note = " ".join(str(data.get("note") or "").split())[:300] or None

    helper = None
    if data.get("phone"):
        phone = _phone(data["phone"])
        helper = next((u for u in A.rows("SELECT id, full_name, phone FROM users")
                       if _phone(u.get("phone")) == phone), None)
        if not helper:
            return jsonify({"error": "Nobody on LandLock has that phone number. Send them the code instead."}), 404
        if helper["id"] == current_user.id:
            return jsonify({"error": "That is your own number"}), 400

    now = A.now_iso()
    code = A.new_code()
    gid = A.write(
        "INSERT INTO representation_grants (owner_id, plot_id, capability, status, code, days, note, "
        "invite_expires_at, created_at) VALUES (?, ?, ?, 'invited', ?, ?, ?, ?, ?)",
        (current_user.id, plot["id"], capability, code, days, note, A.expires_in(A.INVITE_DAYS), now))
    if helper:
        create_notification(helper["id"], "helper", "Someone asked for your help",
                            f"{current_user.full_name or 'A plot owner'} asked you to "
                            f"“{A.CAPABILITIES[capability]['label'].lower()}” for {_plot_name(plot)}. Open the invite to say yes.",
                            f"{HELPERS_LINK}?code={code}")
    g = A.one("SELECT * FROM representation_grants WHERE id = ?", (gid,))
    return jsonify(_grant_payload(g, current_user.id)), 201


def _invite(code):
    A.tick()
    return A.one("SELECT * FROM representation_grants WHERE code = ?", ((code or "").strip().upper(),))


@helpers_bp.route("/api/grants/code/<code>", methods=["GET"])
@token_required
def preview_invite(current_user, code):
    g = _invite(code)
    if not g or g["status"] != "invited":
        return jsonify({"error": "This code is not valid any more. Ask the owner for a new one."}), 404
    if g["owner_id"] == current_user.id:
        return jsonify({"error": "This is your own invite. Send the code to the person who will help you."}), 400
    return jsonify(_grant_payload(g, current_user.id))


@helpers_bp.route("/api/grants/code/<code>/accept", methods=["POST"])
@token_required
def accept_invite(current_user, code):
    g = _invite(code)
    if not g or g["status"] != "invited":
        return jsonify({"error": "This code is not valid any more. Ask the owner for a new one."}), 404
    if g["owner_id"] == current_user.id:
        return jsonify({"error": "You cannot accept your own invite"}), 400
    now = A.now_iso()
    # One active help per person per plot: the new one replaces the old one
    for old in A.rows("SELECT id FROM representation_grants WHERE plot_id = ? AND grantee_id = ? AND status = 'active'",
                      (g["plot_id"], current_user.id)):
        A.write("UPDATE representation_grants SET status = 'replaced', ended_at = ? WHERE id = ?", (now, old["id"]))
    A.write("UPDATE representation_grants SET status = 'active', grantee_id = ?, accepted_at = ?, expires_at = ?, "
            "code = NULL WHERE id = ?", (current_user.id, now, A.expires_in(g["days"]), g["id"]))
    g = A.one("SELECT * FROM representation_grants WHERE id = ?", (g["id"],))
    A.audit(current_user.id, "help_started", "grant", g["id"],
            {"via": "grant", "grant_id": g["id"], "owner_id": g["owner_id"]}, plot_id=g["plot_id"],
            detail=A.CAPABILITIES[g["capability"]]["label"])
    plot = A.one("SELECT plot_name, id FROM plots WHERE id = ?", (g["plot_id"],))
    create_notification(g["owner_id"], "helper", "Your helper said yes",
                        f"{current_user.full_name or 'Your helper'} can now "
                        f"“{A.CAPABILITIES[g['capability']]['label'].lower()}” for {_plot_name(plot)} "
                        f"for {g['days']} days.", HELPERS_LINK)
    return jsonify(_grant_payload(g, current_user.id))


@helpers_bp.route("/api/grants/<int:grant_id>/end", methods=["POST"])
@token_required
def end_grant(current_user, grant_id):
    g = A.one("SELECT * FROM representation_grants WHERE id = ?", (grant_id,))
    if not g or current_user.id not in (g["owner_id"], g.get("grantee_id")):
        return jsonify({"error": "Not found"}), 404
    if g["status"] not in ("active", "invited"):
        return jsonify({"error": "This help has already ended"}), 409
    now = A.now_iso()
    status = "revoked" if current_user.id == g["owner_id"] else "stepped_down"
    A.write("UPDATE representation_grants SET status = ?, ended_at = ?, ended_by = ?, code = NULL WHERE id = ?",
            (status, now, current_user.id, grant_id))
    plot = A.one("SELECT plot_name, id FROM plots WHERE id = ?", (g["plot_id"],))
    if g["status"] == "active":
        A.audit(current_user.id, "help_ended", "grant", grant_id,
                {"via": "owner" if status == "revoked" else "grant", "grant_id": grant_id, "owner_id": g["owner_id"]},
                plot_id=g["plot_id"])
        other = g["grantee_id"] if status == "revoked" else g["owner_id"]
        create_notification(other, "helper", "Help on a plot ended",
                            (f"{current_user.full_name or 'The owner'} stopped your help with {_plot_name(plot)}."
                             if status == "revoked" else
                             f"{current_user.full_name or 'Your helper'} stopped helping with {_plot_name(plot)}."),
                            HELPERS_LINK)
    g = A.one("SELECT * FROM representation_grants WHERE id = ?", (grant_id,))
    return jsonify(_grant_payload(g, current_user.id))


@helpers_bp.route("/api/plots/<int:plot_id>/history", methods=["GET"])
@token_required
def plot_history(current_user, plot_id):
    plot = A.one("SELECT id, user_id FROM plots WHERE id = ?", (plot_id,))
    if not plot:
        return jsonify({"error": "Plot not found"}), 404
    if plot["user_id"] != current_user.id and not current_user.is_superuser \
            and not A.grant_for(current_user.id, plot_id, "inquiries"):
        return jsonify({"error": "Plot not found"}), 404
    return jsonify(A.history(plot_id))


@helpers_bp.route("/api/me/work", methods=["GET"])
@token_required
def my_work(current_user):
    return jsonify(A.work_summary(current_user.id))
