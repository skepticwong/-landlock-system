# backend/routes/orgs.py
"""
Companies (FR-10.5 to 10.7, 10.11).

A company is a profile that a team of personal accounts works under. It can
put listings on the marketplace once an admin has checked its registration
document. Nobody gets a second account: people join with their own.

  POST /api/orgs                              start a company (multipart: name, reg_number, kind, phone,
                                              email, district, about, document)
  GET  /api/orgs/mine                         companies I belong to, with the team for owners/managers
  GET  /api/orgs/<id>                         public company page (verified companies only)
  PUT  /api/orgs/<id>                         owner/manager edits contact details and about
  POST /api/orgs/<id>/document                send a new registration document (after a rejection)
  POST /api/orgs/<id>/members                 owner/manager adds a person {phone, member_role}
  PUT  /api/orgs/<id>/members/<user_id>       owner changes someone's role
  DELETE /api/orgs/<id>/members/<user_id>     remove someone, or leave
  GET  /api/admin/orgs?status=pending         admin queue
  GET  /api/admin/orgs/<id>/document          admin views the registration document
  POST /api/admin/orgs/<id>                   admin {action: verify | reject, note}
"""
import os
import uuid

from flask import Blueprint, jsonify, request, send_file

from utils import access as A
from utils.notifications import create_notification
from utils.security import admin_required, token_required

orgs_bp = Blueprint("orgs", __name__)

DOC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "private_uploads", "orgs")
MAX_DOC_BYTES = 8 * 1024 * 1024
COMPANY_LINK = "/company"


def _clean(value, limit):
    return " ".join(str(value or "").split())[:limit] or None


def _phone(value):
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    if digits.startswith("265"):
        digits = "0" + digits[3:]
    return digits


def _read_doc(upload):
    content = upload.read(MAX_DOC_BYTES + 1)
    if len(content) > MAX_DOC_BYTES:
        return None, None, "The document must be 8 MB or smaller"
    if content.startswith(b"%PDF"):
        return content, "pdf", None
    if content.startswith(b"\xff\xd8\xff"):
        return content, "jpg", None
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return content, "png", None
    return None, None, "Send the registration certificate as a PDF, JPEG or PNG"


def _save_doc(content, ext):
    os.makedirs(DOC_DIR, exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    with open(os.path.join(DOC_DIR, name), "xb") as fh:
        fh.write(content)
    return name


def _get(org_id):
    return A.one("SELECT * FROM organizations WHERE id = ?", (org_id,))


def _team(org_id):
    return [{"user_id": m["user_id"], "name": m["full_name"] or "Unknown", "phone": m["phone"],
             "member_role": m["member_role"], "role_label": A.ORG_ROLES.get(m["member_role"], m["member_role"]),
             "joined_at": m["created_at"]}
            for m in A.rows("SELECT m.*, u.full_name, u.phone FROM org_members m JOIN users u ON u.id = m.user_id "
                            "WHERE m.org_id = ? ORDER BY CASE m.member_role WHEN 'owner' THEN 0 WHEN 'manager' "
                            "THEN 1 ELSE 2 END, u.full_name", (org_id,))]


def _listings(org_id, only_active=True):
    where = "AND l.status = 'active'" if only_active else ""
    return A.rows(
        "SELECT l.id, l.plot_id, l.title, l.asking_price, l.listing_type, l.location, l.status, l.created_by, "
        "u.full_name AS agent_name, (SELECT image_path FROM listing_images i WHERE i.listing_id = l.id "
        "ORDER BY i.id LIMIT 1) AS cover FROM land_listings l LEFT JOIN users u ON u.id = l.created_by "
        f"WHERE l.org_id = ? {where} ORDER BY l.created_at DESC", (org_id,))


def _payload(org, viewer_id=None, private=False):
    out = {
        "id": org["id"], "name": org["name"], "kind": org.get("kind"),
        "kind_label": A.ORG_KINDS.get(org.get("kind") or "", "Business"),
        "district": org.get("district"), "about": org.get("about"),
        "phone": org.get("phone"), "email": org.get("email"),
        "verified": org["verification_status"] == "verified",
        "verification_status": org["verification_status"],
        "created_at": org.get("created_at"), "verified_at": org.get("verified_at"),
    }
    if private:
        m = A.membership(viewer_id, org["id"])
        out.update({
            "reg_number": org.get("reg_number"), "review_note": org.get("review_note"),
            "has_document": bool(org.get("doc_path")),
            "my_role": m["member_role"] if m else None,
            "team": _team(org["id"]),
            "listings": _listings(org["id"], only_active=False),
            "work": _work(org, m),
        })
    return out


def _work(org, m):
    """What is waiting for this member on the company's listings: the company
    home when they switch to working as the company."""
    if not m:
        return None
    if m["member_role"] in ("owner", "manager"):
        ids = [r["id"] for r in A.rows("SELECT id FROM land_listings WHERE org_id = ?", (org["id"],))]
    else:
        ids = [r["id"] for r in A.rows("SELECT id FROM land_listings WHERE org_id = ? AND created_by = ?",
                                        (org["id"], m["user_id"]))]
    out = {"enquiries_new": 0, "conversations": 0, "offers_live": 0, "listings_live": 0, "needs": []}
    if not ids:
        return out
    marks = ",".join("?" * len(ids))
    out["listings_live"] = A.one(f"SELECT COUNT(*) AS n FROM land_listings WHERE id IN ({marks}) AND status = 'active'",
                                 ids)["n"]
    for r in A.rows(f"SELECT i.id, i.status, i.created_at, i.contact_name, u.full_name, l.title FROM buyer_interests i "
                    f"JOIN land_listings l ON l.id = i.listing_id LEFT JOIN users u ON u.id = i.buyer_id "
                    f"WHERE i.listing_id IN ({marks}) AND COALESCE(i.status, '') != 'rejected' ORDER BY i.created_at DESC",
                    ids):
        out["conversations"] += 1
        if r["status"] == "pending_consent":
            out["enquiries_new"] += 1
            out["needs"].append({"kind": "enquiry", "title": f"{r['contact_name'] or r['full_name'] or 'A buyer'} wants to talk",
                                 "text": r["title"] or "A listing", "href": f"/leads?c={r['id']}", "cta": "Reply",
                                 "at": r["created_at"]})
    try:
        offers = A.rows(f"SELECT o.id, o.interest_id, o.amount, o.status, o.updated_at, u.full_name, l.title FROM offers o "
                        f"JOIN land_listings l ON l.id = o.listing_id LEFT JOIN users u ON u.id = o.buyer_id "
                        f"WHERE o.listing_id IN ({marks}) AND o.status IN ('pending', 'countered')", ids)
    except Exception:  # older database without offers
        offers = []
    out["offers_live"] = len(offers)
    for o in offers:
        if o["status"] == "pending":
            out["needs"].append({"kind": "offer", "title": f"{o['full_name'] or 'A buyer'} offered MK {float(o['amount']):,.0f}",
                                 "text": o["title"] or "A listing",
                                 "href": f"/leads?c={o['interest_id']}" if o["interest_id"] else "/leads",
                                 "cta": "Answer", "at": o["updated_at"]})
    out["needs"].sort(key=lambda n: n.get("at") or "", reverse=True)
    return out


def _admins():
    return A.rows("SELECT id FROM users WHERE COALESCE(admin_access, is_superuser) = 1 AND COALESCE(role, '') != 'official'")


@orgs_bp.route("/api/orgs", methods=["POST"])
@token_required
def create_org(current_user):
    if not current_user.is_superuser and current_user.identity_status != "verified":
        return jsonify({"error": "Verify your National ID before starting a company profile"}), 403
    form = request.form if request.form else (request.get_json(silent=True) or {})
    name = _clean(form.get("name"), 120)
    reg = _clean(form.get("reg_number"), 60)
    kind = form.get("kind") if form.get("kind") in A.ORG_KINDS else "other"
    if not name or len(name) < 3:
        return jsonify({"error": "Enter the company's registered name"}), 400
    if not reg:
        return jsonify({"error": "Enter the registration number from the certificate"}), 400
    if A.one("SELECT id FROM organizations WHERE LOWER(reg_number) = LOWER(?) AND verification_status != 'rejected'", (reg,)):
        return jsonify({"error": "A company with this registration number is already on LandLock"}), 409
    upload = request.files.get("document")
    if not upload:
        return jsonify({"error": "Attach the registration certificate"}), 400
    content, ext, err = _read_doc(upload)
    if err:
        return jsonify({"error": err}), 400
    now = A.now_iso()
    org_id = A.write(
        "INSERT INTO organizations (name, reg_number, kind, phone, email, district, about, doc_path, "
        "verification_status, created_by, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)",
        (name, reg, kind, _clean(form.get("phone"), 30), _clean(form.get("email"), 120),
         _clean(form.get("district"), 60), (str(form.get("about") or "").strip()[:1000] or None),
         _save_doc(content, ext), current_user.id, now, now))
    A.write("INSERT INTO org_members (org_id, user_id, member_role, added_by, created_at) VALUES (?, ?, 'owner', ?, ?)",
            (org_id, current_user.id, current_user.id, now))
    for admin in _admins():
        create_notification(admin["id"], "company", "Company waiting for checks",
                            f"{name} (reg. {reg}) sent its registration certificate.", "/dashboard/admin/companies")
    return jsonify(_payload(_get(org_id), current_user.id, private=True)), 201


@orgs_bp.route("/api/orgs/mine", methods=["GET"])
@token_required
def my_orgs(current_user):
    return jsonify([_payload(o, current_user.id, private=True) for o in A.my_orgs(current_user.id)])


@orgs_bp.route("/api/orgs/<int:org_id>", methods=["GET"])
def public_org(org_id):
    org = _get(org_id)
    if not org or org["verification_status"] != "verified":
        return jsonify({"error": "Company not found"}), 404
    out = _payload(org)
    out["listings"] = _listings(org_id)
    out["team"] = [{"name": (t["name"] or "").split(" ")[0], "role_label": t["role_label"]} for t in _team(org_id)]
    return jsonify(out)


def _manager(current_user, org_id):
    org = _get(org_id)
    m = A.membership(current_user.id, org_id)
    if not org or not m:
        return None, None, (jsonify({"error": "Company not found"}), 404)
    if m["member_role"] not in ("owner", "manager"):
        return None, None, (jsonify({"error": "Only the company's owner or a manager can do this"}), 403)
    return org, m, None


@orgs_bp.route("/api/orgs/<int:org_id>", methods=["PUT"])
@token_required
def update_org(current_user, org_id):
    org, _, error = _manager(current_user, org_id)
    if error:
        return error
    data = request.get_json(silent=True) or {}
    fields = {}
    for key, limit in (("phone", 30), ("email", 120), ("district", 60)):
        if key in data:
            fields[key] = _clean(data.get(key), limit)
    if "about" in data:
        fields["about"] = str(data.get("about") or "").strip()[:1000] or None
    if "kind" in data and data["kind"] in A.ORG_KINDS:
        fields["kind"] = data["kind"]
    if fields:
        fields["updated_at"] = A.now_iso()
        sets = ", ".join(f"{k} = ?" for k in fields)
        A.write(f"UPDATE organizations SET {sets} WHERE id = ?", (*fields.values(), org_id))
    return jsonify(_payload(_get(org_id), current_user.id, private=True))


@orgs_bp.route("/api/orgs/<int:org_id>/document", methods=["POST"])
@token_required
def resend_document(current_user, org_id):
    org, _, error = _manager(current_user, org_id)
    if error:
        return error
    if org["verification_status"] == "verified":
        return jsonify({"error": "This company is already verified"}), 409
    upload = request.files.get("document")
    if not upload:
        return jsonify({"error": "Attach the registration certificate"}), 400
    content, ext, err = _read_doc(upload)
    if err:
        return jsonify({"error": err}), 400
    A.write("UPDATE organizations SET doc_path = ?, verification_status = 'pending', review_note = NULL, "
            "updated_at = ? WHERE id = ?", (_save_doc(content, ext), A.now_iso(), org_id))
    for admin in _admins():
        create_notification(admin["id"], "company", "Company waiting for checks",
                            f"{org['name']} sent a new registration certificate.", "/dashboard/admin/companies")
    return jsonify(_payload(_get(org_id), current_user.id, private=True))


@orgs_bp.route("/api/orgs/<int:org_id>/members", methods=["POST"])
@token_required
def add_member(current_user, org_id):
    org, me, error = _manager(current_user, org_id)
    if error:
        return error
    data = request.get_json(silent=True) or {}
    role = data.get("member_role") or "agent"
    if role not in A.ORG_ROLES:
        return jsonify({"error": "Choose owner, manager or listing agent"}), 400
    if role == "owner" and me["member_role"] != "owner":
        return jsonify({"error": "Only an owner can add another owner"}), 403
    phone = _phone(data.get("phone"))
    if len(phone) < 9:
        return jsonify({"error": "Enter their phone number"}), 400
    person = next((u for u in A.rows("SELECT id, full_name, phone FROM users") if _phone(u.get("phone")) == phone), None)
    if not person:
        return jsonify({"error": "Nobody on LandLock has that phone number. Ask them to sign up first."}), 404
    if A.membership(person["id"], org_id):
        return jsonify({"error": f"{person['full_name'] or 'They'} is already in the team"}), 409
    A.write("INSERT INTO org_members (org_id, user_id, member_role, added_by, created_at) VALUES (?, ?, ?, ?, ?)",
            (org_id, person["id"], role, current_user.id, A.now_iso()))
    create_notification(person["id"], "company", f"You joined {org['name']}",
                        f"{current_user.full_name or 'A colleague'} added you to {org['name']} as "
                        f"{A.ORG_ROLES[role].lower()}. You can now list plots under the company.", COMPANY_LINK)
    return jsonify(_payload(_get(org_id), current_user.id, private=True)), 201


@orgs_bp.route("/api/orgs/<int:org_id>/members/<int:user_id>", methods=["PUT"])
@token_required
def change_member(current_user, org_id, user_id):
    org, me, error = _manager(current_user, org_id)
    if error:
        return error
    if me["member_role"] != "owner":
        return jsonify({"error": "Only an owner can change roles"}), 403
    role = (request.get_json(silent=True) or {}).get("member_role")
    if role not in A.ORG_ROLES:
        return jsonify({"error": "Choose owner, manager or listing agent"}), 400
    them = A.membership(user_id, org_id)
    if not them:
        return jsonify({"error": "Not in this team"}), 404
    if them["member_role"] == "owner" and role != "owner" and _owner_count(org_id) == 1:
        return jsonify({"error": "A company needs at least one owner"}), 400
    A.write("UPDATE org_members SET member_role = ? WHERE org_id = ? AND user_id = ?", (role, org_id, user_id))
    return jsonify(_payload(_get(org_id), current_user.id, private=True))


def _owner_count(org_id):
    return A.one("SELECT COUNT(*) AS n FROM org_members WHERE org_id = ? AND member_role = 'owner'", (org_id,))["n"]


@orgs_bp.route("/api/orgs/<int:org_id>/members/<int:user_id>", methods=["DELETE"])
@token_required
def remove_member(current_user, org_id, user_id):
    them = A.membership(user_id, org_id)
    if not them:
        return jsonify({"error": "Not in this team"}), 404
    if user_id != current_user.id:
        org, me, error = _manager(current_user, org_id)
        if error:
            return error
        if me["member_role"] == "manager" and them["member_role"] in ("owner", "manager"):
            return jsonify({"error": "A manager can only remove listing agents"}), 403
    if them["member_role"] == "owner" and _owner_count(org_id) == 1:
        return jsonify({"error": "A company needs at least one owner. Make someone else owner first."}), 400
    A.write("DELETE FROM org_members WHERE org_id = ? AND user_id = ?", (org_id, user_id))
    if user_id != current_user.id:
        org = _get(org_id)
        create_notification(user_id, "company", f"You left {org['name']}",
                            f"{current_user.full_name or 'A manager'} removed you from {org['name']}. "
                            "Listings you put up stay under the company.", COMPANY_LINK)
    return jsonify({"ok": True})


# ── Admin ──

@orgs_bp.route("/api/admin/orgs", methods=["GET"])
@admin_required
def admin_orgs(current_user):
    status = request.args.get("status") or "pending"
    where, params = ("", ()) if status == "all" else ("WHERE o.verification_status = ?", (status,))
    found = A.rows("SELECT o.*, u.full_name AS creator_name, u.phone AS creator_phone, "
                   "(SELECT COUNT(*) FROM org_members m WHERE m.org_id = o.id) AS team_size FROM organizations o "
                   f"LEFT JOIN users u ON u.id = o.created_by {where} ORDER BY o.updated_at DESC", params)
    counts = {r["verification_status"]: r["n"] for r in
              A.rows("SELECT verification_status, COUNT(*) AS n FROM organizations GROUP BY verification_status")}
    return jsonify({
        "orgs": [{**_payload(o), "reg_number": o["reg_number"], "creator_name": o["creator_name"],
                  "creator_phone": o["creator_phone"], "team_size": o["team_size"], "review_note": o["review_note"],
                  "has_document": bool(o["doc_path"]), "updated_at": o["updated_at"]} for o in found],
        "counts": {k: counts.get(k, 0) for k in ("pending", "verified", "rejected")},
    })


@orgs_bp.route("/api/admin/orgs/<int:org_id>/document", methods=["GET"])
@admin_required
def admin_org_document(current_user, org_id):
    org = _get(org_id)
    if not org or not org.get("doc_path"):
        return jsonify({"error": "No document"}), 404
    path = os.path.join(DOC_DIR, os.path.basename(org["doc_path"]))
    if not os.path.exists(path):
        return jsonify({"error": "The document file is missing"}), 404
    mime = {"pdf": "application/pdf", "jpg": "image/jpeg", "png": "image/png"}.get(path.rsplit(".", 1)[-1])
    return send_file(path, mimetype=mime)


@orgs_bp.route("/api/admin/orgs/<int:org_id>", methods=["POST"])
@admin_required
def admin_decide_org(current_user, org_id):
    org = _get(org_id)
    if not org:
        return jsonify({"error": "Company not found"}), 404
    data = request.get_json(silent=True) or {}
    action = data.get("action")
    note = _clean(data.get("note"), 500)
    if action not in ("verify", "reject"):
        return jsonify({"error": "Choose verify or reject"}), 400
    if action == "reject" and not note:
        return jsonify({"error": "Say what is wrong so they can fix it"}), 400
    if org["verification_status"] != "pending":
        return jsonify({"error": "This company was already checked"}), 409
    now = A.now_iso()
    status = "verified" if action == "verify" else "rejected"
    A.write("UPDATE organizations SET verification_status = ?, review_note = ?, verified_by = ?, verified_at = ?, "
            "updated_at = ? WHERE id = ?", (status, note, current_user.id, now if status == "verified" else None,
                                            now, org_id))
    for m in A.rows("SELECT user_id FROM org_members WHERE org_id = ? AND member_role IN ('owner', 'manager')", (org_id,)):
        if status == "verified":
            create_notification(m["user_id"], "company", "Company verified",
                                f"{org['name']} is verified. Your team can now list plots under the company.",
                                COMPANY_LINK)
        else:
            create_notification(m["user_id"], "company", "Company not verified yet",
                                f"{org['name']} could not be verified: {note} Send a new document from your company page.",
                                COMPANY_LINK)
    return jsonify(_payload(_get(org_id)))
