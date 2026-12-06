# backend/utils/access.py
"""
Who may act on a plot or listing (FR-10).

One account per person. Nobody signs up as an "agent": an owner lets
someone help with one plot, and companies are teams of personal accounts.

  owner     the person the plot is registered to. Can do everything.
  helper    someone the owner invited for ONE plot (representation_grants).
            What they may do depends on the help asked for:
              list       "List it for me"       list, edit, answer enquiries
              inquiries  "Answer enquiries"     answer enquiries
              co_manage  "Manage it with me"    all of the above + offers
            A helper never sells or transfers the land: starting the sale
            stays with the owner. Help ends on its own after the agreed
            number of days, and the owner can stop it at any time.
  company   a listing put up under a verified company. The company's owner
            and managers can manage all of its listings; a listing agent
            manages the ones they put up.

Powers: list, edit, inquiries, offers.

Every change to a listing is written to audit_log with who did it and
under which help or company (FR-10.12).
"""
import secrets
from datetime import datetime, timedelta

from db import sqlite_db

CAPABILITIES = {
    "list": {
        "label": "List it for me",
        "help": "Put the plot on the marketplace, change the price and photos, and answer buyers.",
        "powers": ("list", "edit", "inquiries"),
    },
    "inquiries": {
        "label": "Answer enquiries",
        "help": "Reply to buyers and arrange visits. Cannot change the listing or answer offers.",
        "powers": ("inquiries",),
    },
    "co_manage": {
        "label": "Manage it with me",
        "help": "Everything above, plus accepting, countering and declining offers. Only you can start the sale.",
        "powers": ("list", "edit", "inquiries", "offers"),
    },
}
DURATIONS = (30, 90, 180, 365)
DEFAULT_DAYS = 90
INVITE_DAYS = 7

ORG_ROLES = {
    "owner": "Owner",
    "manager": "Manager",
    "agent": "Listing agent",
}
ORG_KINDS = {
    "agency": "Estate agency",
    "developer": "Property developer",
    "landlord": "Landlord or property manager",
    "other": "Other business",
}

ACTION_LABELS = {
    "listed": "put the plot on the marketplace",
    "price_changed": "changed the price",
    "photos_added": "added photos",
    "listing_removed": "took the listing down",
    "offer_accept": "accepted an offer",
    "offer_decline": "declined an offer",
    "offer_counter": "countered an offer",
    "offer_cancel": "cancelled an accepted offer",
    "lead_status": "moved an enquiry",
    "visit_confirm": "confirmed a visit",
    "visit_decline": "declined a visit",
    "help_started": "started helping",
    "help_ended": "stopped helping",
}


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def rows(sql, params=()):
    conn = sqlite_db.get_db_connection()
    conn.row_factory = lambda cursor, row: {c[0]: row[i] for i, c in enumerate(cursor.description)}
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def write(sql, params=()):
    conn = sqlite_db.get_db_connection()
    try:
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def one(sql, params=()):
    found = rows(sql, params)
    return found[0] if found else None


def new_code():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I to misread
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(8))
        if not one("SELECT id FROM representation_grants WHERE code = ?", (code,)):
            return code


def tick():
    """Close help that ran out, and invites nobody used."""
    now = now_iso()
    for g in rows("SELECT id, owner_id, grantee_id FROM representation_grants "
                  "WHERE status = 'active' AND expires_at IS NOT NULL AND expires_at < ?", (now,)):
        write("UPDATE representation_grants SET status = 'expired', ended_at = ? WHERE id = ?", (now, g["id"]))
    write("UPDATE representation_grants SET status = 'expired', ended_at = ? "
          "WHERE status = 'invited' AND invite_expires_at < ?", (now, now))


# ── Grants ──

def grant_for(user_id, plot_id, power):
    """The user's active help on this plot that includes `power`."""
    if not user_id or not plot_id:
        return None
    tick()
    for g in rows("SELECT * FROM representation_grants WHERE grantee_id = ? AND plot_id = ? AND status = 'active' "
                  "ORDER BY id DESC", (user_id, plot_id)):
        if power in CAPABILITIES.get(g["capability"], {}).get("powers", ()):
            return g
    return None


def granted_plot_ids(user_id, power):
    tick()
    return sorted({g["plot_id"] for g in rows(
        "SELECT plot_id, capability FROM representation_grants WHERE grantee_id = ? AND status = 'active'",
        (user_id,)) if power in CAPABILITIES.get(g["capability"], {}).get("powers", ())})


# ── Companies ──

def membership(user_id, org_id):
    if not user_id or not org_id:
        return None
    return one("SELECT m.*, o.verification_status FROM org_members m JOIN organizations o ON o.id = m.org_id "
               "WHERE m.user_id = ? AND m.org_id = ?", (user_id, org_id))


def my_orgs(user_id):
    return rows("SELECT o.*, m.member_role FROM org_members m JOIN organizations o ON o.id = m.org_id "
                "WHERE m.user_id = ? ORDER BY o.name", (user_id,))


def org_brief(org_id):
    if not org_id:
        return None
    org = one("SELECT id, name, verification_status FROM organizations WHERE id = ?", (org_id,))
    if not org:
        return None
    return {"id": org["id"], "name": org["name"], "verified": org["verification_status"] == "verified"}


def listing_face(listing):
    """Who the buyer deals with on a company listing: the company and the agent
    who posted it. None for a private listing or an unverified company."""
    org_id = (listing or {}).get("org_id")
    if not org_id:
        return None
    org = one("SELECT id, name, phone, email, verification_status FROM organizations WHERE id = ?", (org_id,))
    if not org or org["verification_status"] != "verified":
        return None
    agent = None
    agent_id = listing.get("created_by")
    if agent_id and membership(agent_id, org_id):
        agent = one("SELECT id, full_name, phone, email FROM users WHERE id = ?", (agent_id,))
    if not agent:  # posted by the owner themself, or the agent left: the company's managers answer
        agent = one("SELECT u.id, u.full_name, u.phone, u.email FROM org_members m JOIN users u ON u.id = m.user_id "
                    "WHERE m.org_id = ? AND m.member_role IN ('owner', 'manager') ORDER BY m.member_role = 'owner' DESC, "
                    "m.id LIMIT 1", (org_id,))
    return {
        "org": {"id": org["id"], "name": org["name"], "verified": True},
        "agent_id": agent["id"] if agent else None,
        "agent_name": agent["full_name"] if agent else None,
        "phone": (agent or {}).get("phone") or org.get("phone"),
        "email": org.get("email") or (agent or {}).get("email"),
        "label": f"{org['name']} · {agent['full_name']}" if agent else org["name"],
    }


def responders(listing):
    """Everyone who should hear about an enquiry on this listing: the owner,
    helpers who handle enquiries for the plot, and for a company listing the
    agent who posted it plus the company's owners and managers."""
    listing = listing or {}
    ids = {listing.get("user_id")}
    if listing.get("plot_id"):
        for g in rows("SELECT DISTINCT grantee_id FROM representation_grants WHERE plot_id = ? AND status = 'active' "
                      "AND grantee_id IS NOT NULL", (listing["plot_id"],)):
            if grant_for(g["grantee_id"], listing["plot_id"], "inquiries"):
                ids.add(g["grantee_id"])
    face = listing_face(listing)
    if face:
        ids.add(face["agent_id"])
        ids.update(r["user_id"] for r in rows(
            "SELECT user_id FROM org_members WHERE org_id = ? AND member_role IN ('owner', 'manager')",
            (listing["org_id"],)))
    ids.discard(None)
    return ids


def _org_allows(user_id, listing):
    org_id = listing.get("org_id")
    m = membership(user_id, org_id)
    if not m or m["verification_status"] != "verified":
        return None
    if m["member_role"] in ("owner", "manager") or listing.get("created_by") == user_id:
        return {"via": "org", "org_id": org_id, "member_role": m["member_role"]}
    return None


# ── The one question everything asks ──

def can(user_id, power, plot=None, listing=None):
    """How `user_id` may do `power` on this plot/listing, or None.

    Returns {"via": "owner" | "grant" | "org", "grant_id"?, "org_id"?, "owner_id"}.
    """
    if not user_id:
        return None
    if listing is not None and plot is None and listing.get("plot_id"):
        plot = one("SELECT id, user_id FROM plots WHERE id = ?", (listing["plot_id"],))
    owner_id = (listing or {}).get("user_id") or (plot or {}).get("user_id")
    if owner_id == user_id:
        return {"via": "owner", "owner_id": owner_id}
    if plot is not None:
        g = grant_for(user_id, plot["id"], power)
        if g:
            return {"via": "grant", "grant_id": g["id"], "owner_id": owner_id}
    if listing is not None and listing.get("org_id"):
        org = _org_allows(user_id, listing)
        if org:
            return {**org, "owner_id": owner_id}
    return None


def managed_listing_ids(user_id, power):
    """Listings someone else owns that this user may act on."""
    ids = set()
    plots = granted_plot_ids(user_id, power)
    if plots:
        marks = ",".join("?" * len(plots))
        ids.update(r["id"] for r in rows(
            f"SELECT id FROM land_listings WHERE plot_id IN ({marks}) AND user_id != ?", (*plots, user_id)))
    for org in my_orgs(user_id):
        if org["verification_status"] != "verified":
            continue
        if org["member_role"] in ("owner", "manager"):
            found = rows("SELECT id FROM land_listings WHERE org_id = ? AND user_id != ?", (org["id"], user_id))
        else:
            found = rows("SELECT id FROM land_listings WHERE org_id = ? AND created_by = ? AND user_id != ?",
                         (org["id"], user_id, user_id))
        ids.update(r["id"] for r in found)
    return sorted(ids)


# ── Audit trail ──

def audit(actor_id, action, target_type, target_id, access=None, plot_id=None, detail=None):
    access = access or {"via": "owner"}
    write("INSERT INTO audit_log (actor_id, owner_id, via, grant_id, org_id, action, target_type, target_id, "
          "plot_id, detail, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
          (actor_id, access.get("owner_id"), access.get("via", "owner"), access.get("grant_id"),
           access.get("org_id"), action, target_type, target_id, plot_id, detail, now_iso()))


def history(plot_id, limit=50):
    out = []
    for r in rows("SELECT a.*, u.full_name AS actor_name, o.name AS org_name FROM audit_log a "
                  "LEFT JOIN users u ON u.id = a.actor_id LEFT JOIN organizations o ON o.id = a.org_id "
                  "WHERE a.plot_id = ? ORDER BY a.created_at DESC, a.id DESC LIMIT ?", (plot_id, limit)):
        via = {"grant": "as your helper", "org": f"for {r['org_name'] or 'their company'}"}.get(r["via"], "")
        out.append({
            "id": r["id"], "actor_id": r["actor_id"], "actor_name": r["actor_name"] or "Someone",
            "action": r["action"], "label": ACTION_LABELS.get(r["action"], r["action"].replace("_", " ")),
            "via": r["via"], "via_label": via, "org_id": r["org_id"], "grant_id": r["grant_id"],
            "detail": r["detail"], "created_at": r["created_at"],
        })
    return out


def work_summary(user_id):
    """What extra tools this person should see (FR-10.10)."""
    tick()
    helping = one("SELECT COUNT(*) AS n FROM representation_grants WHERE grantee_id = ? AND status = 'active'",
                  (user_id,))["n"]
    orgs = [{"id": o["id"], "name": o["name"], "member_role": o["member_role"],
             "verified": o["verification_status"] == "verified"} for o in my_orgs(user_id)]
    return {"helping": helping, "orgs": orgs}


def expires_in(days):
    return (datetime.now() + timedelta(days=days)).isoformat(timespec="seconds")
