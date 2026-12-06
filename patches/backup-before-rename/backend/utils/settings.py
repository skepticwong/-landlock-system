# backend/utils/settings.py
"""
Settings in two layers:

  System settings: rules for the whole of LandLock that an administrator can
  change from /dashboard/admin/settings without touching code (fees, hold
  times, photo rules, land tax, a notice banner...). Stored in
  `system_settings` (key -> JSON value). A key that was never changed uses its
  default from SYSTEM_SETTINGS below, so the defaults are the old constants.

  User preferences: what one person wants (which SMS they get, how their name
  shows, theme, language). Stored in `user_preferences` (user_id -> JSON).

Read a system setting with get("key"); it always returns a valid value.
"""
import json
from datetime import datetime

# key: (default, kind, group, label, help, min, max)
SYSTEM_SETTINGS = {
    # Money
    "platform_fee_percent": (2.0, "number", "money", "LandLock fee on each rent payment (%)",
                             "Taken from each rent payment once mobile money is switched on. The rest goes to the landlord's wallet.", 0, 10),
    "land_tax_annual_mwk": (15000, "int", "money", "Annual land tax for city plots (MK)",
                            "Charged once a year for plots under city or municipal control.", 0, 10_000_000),
    # Renting
    "rental_hold_hours": (72, "int", "renting", "Hold a unit for an accepted tenant (hours)",
                          "How long an accepted tenant has to confirm the lease before the unit is freed.", 1, 720),
    "waitlist_offer_hours": (48, "int", "renting", "Time to answer a waiting-list offer (hours)",
                             "When a unit frees up, the first person in line has this long to take it.", 1, 336),
    # Offers
    "offer_expiry_days": (7, "int", "offers", "Days an offer stays open",
                          "An offer or counter-offer nobody answers in this many days expires.", 1, 60),
    "max_offers_per_day": (3, "int", "offers", "New offers one buyer can make in a day",
                           "Stops one person flooding owners with offers.", 1, 50),
    # Photos
    "min_building_photos": (2, "int", "photos", "Photos needed to register a building",
                            "Buildings with fewer photos are hidden from the marketplace.", 1, 6),
    "max_building_photos": (12, "int", "photos", "Most photos per building", "", 2, 30),
    "max_unit_photos": (8, "int", "photos", "Most photos per unit", "Unit photos are optional.", 0, 20),
    "max_listing_photos": (5, "int", "photos", "Most photos per land listing", "", 1, 20),
    # Prices
    "estimate_years": (3, "int", "prices", "Sales used for the LandLock Estimate (years back)",
                       "Only sales from this many years back count towards an estimate.", 1, 10),
    "estimate_min_sales": (3, "int", "prices", "Sales needed before showing an estimate",
                           "With fewer sales nearby, plot pages say there is not enough data.", 1, 20),
    # Platform
    "allow_new_accounts": (True, "bool", "platform", "Allow new people to sign up",
                           "Turn off to pause new registrations, for example during maintenance.", None, None),
    "notice_banner": ("", "text", "platform", "Notice shown to everyone",
                      "A short message at the top of every page. Leave empty to hide it.", 0, 240),
    "support_phone": ("", "text", "platform", "Support phone number",
                      "Shown on help messages and the settings page.", 0, 30),
}

GROUPS = [
    ("money", "Money and fees"),
    ("renting", "Renting"),
    ("offers", "Offers"),
    ("photos", "Photos"),
    ("prices", "Price estimates"),
    ("platform", "Platform"),
]

# Shown to everyone (no sign-in) by GET /api/settings/public
PUBLIC_KEYS = ("notice_banner", "support_phone", "allow_new_accounts", "min_building_photos",
               "max_building_photos", "max_unit_photos", "max_listing_photos", "platform_fee_percent")

USER_DEFAULTS = {
    "sms_leads": True,          # someone is interested in my land, visit updates
    "sms_rentals": True,        # applications, holds, waiting-list offers, notices
    "sms_price_alerts": True,   # saved-search alerts (each search also has its own SMS switch)
    "show_full_name": True,     # False: buyers see first name only
    "theme": "system",          # light | dark | system
    "language": "en",           # en | ny (Chichewa, coming)
}
USER_CHOICES = {"theme": ("light", "dark", "system"), "language": ("en", "ny")}
# Which preference switches off SMS for a kind of message
SMS_KINDS = {"leads": "sms_leads", "rentals": "sms_rentals", "price_alerts": "sms_price_alerts"}


def _rows(sql, params=()):
    from db.sqlite_db import get_db_connection

    conn = get_db_connection()
    conn.row_factory = lambda cursor, row: {c[0]: row[i] for i, c in enumerate(cursor.description)}
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def _write(sql, params):
    from db.sqlite_db import get_db_connection

    conn = get_db_connection()
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def ensure_tables(cursor):
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS system_settings (
        key TEXT PRIMARY KEY,
        value TEXT,
        updated_by INTEGER,
        updated_at TEXT
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS user_preferences (
        user_id INTEGER PRIMARY KEY,
        prefs TEXT,
        updated_at TEXT
    )
    ''')


# ── System settings ─────────────────────────────────────

def clean_value(key, value):
    """Validated value for a system setting, or raises ValueError."""
    if key not in SYSTEM_SETTINGS:
        raise ValueError(f"Unknown setting: {key}")
    default, kind, _group, label, _help, low, high = SYSTEM_SETTINGS[key]
    if kind == "bool":
        if isinstance(value, bool):
            return value
        if str(value).lower() in ("true", "1", "yes", "on"):
            return True
        if str(value).lower() in ("false", "0", "no", "off"):
            return False
        raise ValueError(f"{label}: choose on or off")
    if kind == "text":
        text = " ".join(str(value or "").split())
        if high is not None and len(text) > high:
            raise ValueError(f"{label}: at most {high} characters")
        return text
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label}: enter a number")
    if kind == "int":
        if number != int(number):
            raise ValueError(f"{label}: enter a whole number")
        number = int(number)
    if low is not None and number < low:
        raise ValueError(f"{label}: at least {low}")
    if high is not None and number > high:
        raise ValueError(f"{label}: at most {high}")
    return number


def _stored():
    try:
        rows = _rows("SELECT key, value, updated_by, updated_at FROM system_settings")
    except Exception:
        return {}
    return {r["key"]: r for r in rows}


def get(key):
    if key not in SYSTEM_SETTINGS:
        raise KeyError(key)
    row = _stored().get(key)
    if row is not None:
        try:
            return clean_value(key, json.loads(row["value"]))
        except (ValueError, TypeError):
            pass
    return SYSTEM_SETTINGS[key][0]


def get_all():
    stored = _stored()
    out = {}
    for key in SYSTEM_SETTINGS:
        row = stored.get(key)
        value = SYSTEM_SETTINGS[key][0]
        if row is not None:
            try:
                value = clean_value(key, json.loads(row["value"]))
            except (ValueError, TypeError):
                pass
        out[key] = value
    return out


def describe():
    """Everything the admin settings page needs, grouped."""
    stored = _stored()
    values = get_all()
    groups = []
    for group_key, title in GROUPS:
        items = []
        for key, (default, kind, group, label, help_text, low, high) in SYSTEM_SETTINGS.items():
            if group != group_key:
                continue
            row = stored.get(key)
            items.append({
                "key": key, "label": label, "help": help_text, "kind": kind, "min": low, "max": high,
                "default": default, "value": values[key], "changed": values[key] != default,
                "updated_at": row["updated_at"] if row else None, "updated_by": row["updated_by"] if row else None,
            })
        groups.append({"key": group_key, "title": title, "items": items})
    return groups


def save(changes, user_id):
    """Validate every change first, then save them together. Returns the keys changed."""
    cleaned = {key: clean_value(key, value) for key, value in (changes or {}).items()}
    now = datetime.now().isoformat()
    for key, value in cleaned.items():
        _write("INSERT INTO system_settings (key, value, updated_by, updated_at) VALUES (?, ?, ?, ?) "
               "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_by = excluded.updated_by, "
               "updated_at = excluded.updated_at", (key, json.dumps(value), user_id, now))
    return list(cleaned)


def reset(key, user_id=None):
    if key not in SYSTEM_SETTINGS:
        raise ValueError(f"Unknown setting: {key}")
    _write("DELETE FROM system_settings WHERE key = ?", (key,))


def public():
    values = get_all()
    return {key: values[key] for key in PUBLIC_KEYS}


# ── User preferences ────────────────────────────────────

def user_prefs(user_id):
    prefs = dict(USER_DEFAULTS)
    try:
        rows = _rows("SELECT prefs FROM user_preferences WHERE user_id = ?", (user_id,))
    except Exception:
        rows = []
    if rows and rows[0]["prefs"]:
        try:
            stored = json.loads(rows[0]["prefs"])
            prefs.update({k: v for k, v in stored.items() if k in USER_DEFAULTS})
        except ValueError:
            pass
    return prefs


def clean_prefs(changes):
    out = {}
    for key, value in (changes or {}).items():
        if key not in USER_DEFAULTS:
            raise ValueError(f"Unknown preference: {key}")
        if isinstance(USER_DEFAULTS[key], bool):
            if not isinstance(value, bool):
                raise ValueError(f"{key} must be true or false")
        elif value not in USER_CHOICES.get(key, ()):
            raise ValueError(f"{key} must be one of: {', '.join(USER_CHOICES[key])}")
        out[key] = value
    return out


def save_prefs(user_id, changes):
    prefs = user_prefs(user_id)
    prefs.update(clean_prefs(changes))
    _write("INSERT INTO user_preferences (user_id, prefs, updated_at) VALUES (?, ?, ?) "
           "ON CONFLICT(user_id) DO UPDATE SET prefs = excluded.prefs, updated_at = excluded.updated_at",
           (user_id, json.dumps(prefs), datetime.now().isoformat()))
    return prefs


def wants_sms(user_id, kind):
    """False when this person switched off SMS for this kind of message."""
    key = SMS_KINDS.get(kind)
    return True if not key or not user_id else bool(user_prefs(user_id).get(key, True))


def display_name(user_id, full_name):
    """The name buyers see, following the person's privacy choice."""
    if not full_name or user_prefs(user_id).get("show_full_name", True):
        return full_name
    return full_name.split()[0]
