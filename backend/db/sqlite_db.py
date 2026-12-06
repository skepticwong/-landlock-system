import sqlite3
import json
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'landlock.db')

def get_db_connection():
    try:
        conn = sqlite3.connect(DB_PATH)
    except sqlite3.DatabaseError as e:
        if "database disk image is malformed" in str(e):
            # Try to recover using SQLite's recovery mode
            conn = sqlite3.connect(DB_PATH, isolation_level=None)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
        else:
            raise
    conn.row_factory = sqlite3.Row
    return conn

def init_db(retry_count=0):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Create Users Table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            email TEXT UNIQUE,
            phone TEXT UNIQUE,
            password_hash TEXT,
            hashed_password TEXT,
            full_name TEXT,
            is_active BOOLEAN DEFAULT 1,
            is_superuser BOOLEAN DEFAULT 0,
            created_at TEXT,
            updated_at TEXT
        )
        ''')

        cursor.execute("PRAGMA table_info(users)")
        user_columns = [column[1] for column in cursor.fetchall()]
        if 'password_attempts' not in user_columns:
            cursor.execute("ALTER TABLE users ADD COLUMN password_attempts INTEGER DEFAULT 0")
        if 'must_change_password' not in user_columns:
            cursor.execute("ALTER TABLE users ADD COLUMN must_change_password BOOLEAN DEFAULT 0")
        if 'identity_status' not in user_columns:
            cursor.execute("ALTER TABLE users ADD COLUMN identity_status TEXT NOT NULL DEFAULT 'unverified'")

        cursor.execute('''
        CREATE TABLE IF NOT EXISTS identity_verifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            national_id_encrypted TEXT NOT NULL,
            front_path TEXT NOT NULL,
            front_mime TEXT NOT NULL,
            back_path TEXT NOT NULL,
            back_mime TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            submitted_at TEXT NOT NULL,
            reviewed_at TEXT,
            reviewed_by INTEGER,
            review_reason TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (reviewed_by) REFERENCES users(id)
        )
        ''')
        cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_identity_verifications_status
        ON identity_verifications(status, submitted_at)
        ''')

        cursor.execute('''
        CREATE TABLE IF NOT EXISTS citizen_registrations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL UNIQUE,
            district TEXT NOT NULL,
            traditional_authority TEXT NOT NULL,
            village TEXT NOT NULL,
            relationship_to_land TEXT,
            additional_notes TEXT,
            registered_by INTEGER,
            status TEXT NOT NULL DEFAULT 'pending',
            submitted_at TEXT NOT NULL,
            reviewed_at TEXT,
            reviewed_by INTEGER,
            review_reason TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (registered_by) REFERENCES users(id),
            FOREIGN KEY (reviewed_by) REFERENCES users(id)
        )
        ''')
        cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_citizen_registrations_status
        ON citizen_registrations(status, submitted_at)
        ''')
        
        # Create Plots Table
        # For JSON arrays like points, we can store as TEXT and serialize/deserialize
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS plots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            plot_name TEXT,
            points TEXT,
            status TEXT DEFAULT 'pending',
            approved_by INTEGER,
            approved_at TEXT,
            created_at TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (approved_by) REFERENCES users(id)
        )
        ''')

        # Add new columns to existing plots table if they don't exist (migration)
        cursor.execute("PRAGMA table_info(plots)")
        columns = [column[1] for column in cursor.fetchall()]
        if 'status' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN status TEXT DEFAULT 'pending'")
        if 'approved_by' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN approved_by INTEGER")
        if 'approved_at' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN approved_at TEXT")
        if 'district' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN district TEXT")
        if 'traditional_authority' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN traditional_authority TEXT")
        if 'village' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN village TEXT")
        if 'landmark_description' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN landmark_description TEXT")
        if 'witnesses' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN witnesses TEXT")
        if 'land_use' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN land_use TEXT")
        if 'acquisition_method' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN acquisition_method TEXT")
        if 'estimated_size' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN estimated_size TEXT")
        if 'has_map_boundary' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN has_map_boundary BOOLEAN DEFAULT 0")
        if 'size_unit' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN size_unit TEXT DEFAULT 'meters'")
        # Proof document for the declared land authority (chief consent letter / city lease)
        if 'authority_doc_name' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN authority_doc_name TEXT")
        if 'authority_doc_type' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN authority_doc_type TEXT")
        if 'area' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN area REAL")
        if 'location' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN location TEXT")
        if 'description' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN description TEXT")
        if 'payment_id' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN payment_id INTEGER")
        # Plot type: normal citizen plots vs state-held plots (government/military/city)
        if 'plot_type' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN plot_type TEXT DEFAULT 'private'")
        if 'is_protected' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN is_protected BOOLEAN DEFAULT 0")
        if 'created_by_official' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN created_by_official INTEGER")
        # Land authority: 'chief' (customary land controlled by a traditional authority)
        # or 'city' (leasehold on city/town land, subject to land tax)
        if 'land_authority' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN land_authority TEXT DEFAULT 'chief'")
        if 'authority_doc' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN authority_doc TEXT")  # proof: chief consent letter / city lease
        if 'authority_verified' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN authority_verified BOOLEAN DEFAULT 0")
        if 'authority_verified_by' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN authority_verified_by INTEGER")
        if 'authority_verified_at' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN authority_verified_at TEXT")
        # Review gate: officials must open (review) a claim before they can approve it
        if 'reviewed_by' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN reviewed_by INTEGER")
        if 'reviewed_at' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN reviewed_at TEXT")
        if 'land_tax_paid_until' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN land_tax_paid_until TEXT")  # ISO date, city plots only

        # Create Transactions Table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            plot_id INTEGER,
            transaction_type TEXT,
            counterparty TEXT,
            status TEXT DEFAULT 'pending',
            amount REAL,
            notes TEXT,
            created_at TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (plot_id) REFERENCES plots(id)
        )
        ''')

        # Structures Table — buildings/improvements sitting on a verified plot
        # (house, apartment, office block, shop, warehouse ...)
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS structures (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plot_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            structure_type TEXT NOT NULL DEFAULT 'house',
            label TEXT NOT NULL,
            description TEXT,
            bedrooms INTEGER,
            bathrooms INTEGER,
            floor_area REAL,
            floor_area_unit TEXT DEFAULT 'sqm',
            amenities TEXT,
            status TEXT DEFAULT 'active',
            created_at TEXT,
            updated_at TEXT,
            FOREIGN KEY (plot_id) REFERENCES plots(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
        ''')

        # Create Land Listings Table (for citizens selling/leasing their land)
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS land_listings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            plot_id INTEGER,
            structure_id INTEGER,
            property_category TEXT DEFAULT 'land',
            title TEXT NOT NULL,
            description TEXT,
            asking_price REAL,
            rent_period TEXT,
            deposit REAL,
            min_lease_months INTEGER,
            available_from TEXT,
            utilities_included TEXT,
            location TEXT,
            size_description TEXT,
            listing_type TEXT DEFAULT 'sale',
            status TEXT DEFAULT 'active',
            created_at TEXT,
            updated_at TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (plot_id) REFERENCES plots(id)
        )
        ''')

        # Create Listing Images Table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS listing_images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL,
            image_path TEXT NOT NULL,
            image_filename TEXT,
            created_at TEXT,
            FOREIGN KEY (listing_id) REFERENCES land_listings(id)
        )
        ''')

        # Create Plot History Table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS plot_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plot_id INTEGER,
            user_id INTEGER,
            change_type TEXT,
            previous_status TEXT,
            new_status TEXT,
            changes TEXT,
            created_at TEXT,
            FOREIGN KEY (plot_id) REFERENCES plots(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
        ''')
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS plot_media (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plot_id INTEGER NOT NULL,
            media_type TEXT NOT NULL,
            file_path TEXT NOT NULL,
            file_name TEXT NOT NULL,
            created_at TEXT,
            FOREIGN KEY (plot_id) REFERENCES plots(id)
        )
        ''')

        # Add updated_at column to plots if it doesn't exist
        cursor.execute("PRAGMA table_info(plots)")
        columns = [column[1] for column in cursor.fetchall()]
        if 'updated_at' not in columns:
            cursor.execute("ALTER TABLE plots ADD COLUMN updated_at TEXT")

        # Migrate existing land_listings: rental/structure support columns
        cursor.execute("PRAGMA table_info(land_listings)")
        listing_columns = [column[1] for column in cursor.fetchall()]
        for col_def in [
            ('structure_id', 'INTEGER'),
            ('property_category', "TEXT DEFAULT 'land'"),
            ('rent_period', 'TEXT'),
            ('deposit', 'REAL'),
            ('min_lease_months', 'INTEGER'),
            ('available_from', 'TEXT'),
            ('utilities_included', 'TEXT'),
        ]:
            if col_def[0] not in listing_columns:
                cursor.execute(f"ALTER TABLE land_listings ADD COLUMN {col_def[0]} {col_def[1]}")

        # Add role column to users if it doesn't exist
        cursor.execute("PRAGMA table_info(users)")
        columns = [column[1] for column in cursor.fetchall()]
        if 'role' not in columns:
            cursor.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'citizen'")
        if 'admin_access' not in columns:
            cursor.execute("ALTER TABLE users ADD COLUMN admin_access BOOLEAN NOT NULL DEFAULT 0")
            cursor.execute("""
                UPDATE users
                SET admin_access = CASE
                    WHEN role = 'admin'
                         OR (
                             COALESCE(is_superuser, 0) = 1
                             AND COALESCE(role, '') != 'official'
                         )
                    THEN 1
                    ELSE 0
                END
            """)

        # Add multi-party approval columns to transactions
        cursor.execute("PRAGMA table_info(transactions)")
        tx_columns = [column[1] for column in cursor.fetchall()]
        if 'seller_id' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN seller_id INTEGER REFERENCES users(id)")
        if 'buyer_id' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN buyer_id INTEGER REFERENCES users(id)")
        if 'witness_id' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN witness_id INTEGER REFERENCES users(id)")
        if 'chief_id' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN chief_id INTEGER REFERENCES users(id)")
        if 'witness_approval_code' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN witness_approval_code TEXT")
        if 'witness_approval_status' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN witness_approval_status TEXT DEFAULT 'pending'")
        if 'witness_approved_at' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN witness_approved_at TEXT")
        if 'chief_approval_code' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN chief_approval_code TEXT")
        if 'chief_approval_status' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN chief_approval_status TEXT DEFAULT 'pending'")
        if 'chief_approved_at' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN chief_approved_at TEXT")
        # 5% chief fee on sales of chief-controlled (customary) plots
        if 'chief_fee' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN chief_fee REAL DEFAULT 0")
        if 'land_authority' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN land_authority TEXT")
        if 'buyer_approval_status' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN buyer_approval_status TEXT DEFAULT 'pending'")
        if 'buyer_approved_at' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN buyer_approved_at TEXT")
        if 'updated_at' not in tx_columns:
            cursor.execute("ALTER TABLE transactions ADD COLUMN updated_at TEXT")

        # Create Chief Areas Table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS chief_areas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chief_id INTEGER,
            area_type TEXT,
            area_id TEXT,
            area_name TEXT,
            created_at TEXT,
            updated_at TEXT,
            FOREIGN KEY (chief_id) REFERENCES users(id)
        )
        ''')

        cursor.execute("PRAGMA table_info(chief_areas)")
        chief_area_columns = {column[1] for column in cursor.fetchall()}
        if 'district_id' not in chief_area_columns:
            cursor.execute("ALTER TABLE chief_areas ADD COLUMN district_id TEXT")
        if 'boundary' not in chief_area_columns:
            cursor.execute("ALTER TABLE chief_areas ADD COLUMN boundary TEXT")
        if 'villages_json' not in chief_area_columns:
            cursor.execute("ALTER TABLE chief_areas ADD COLUMN villages_json TEXT DEFAULT '[]'")

        # Create Buyer Interests Table (for marketplace interest requests)
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS buyer_interests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            listing_id INTEGER NOT NULL,
            buyer_id INTEGER NOT NULL,
            seller_id INTEGER NOT NULL,
            message TEXT,
            status TEXT DEFAULT 'pending_consent',
            created_at TEXT,
            updated_at TEXT,
            FOREIGN KEY (listing_id) REFERENCES land_listings(id),
            FOREIGN KEY (buyer_id) REFERENCES users(id),
            FOREIGN KEY (seller_id) REFERENCES users(id)
        )
        ''')

        # Create Messages Table (for buyer-seller chat)
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            interest_id INTEGER NOT NULL,
            sender_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            message TEXT NOT NULL,
            message_type TEXT DEFAULT 'text',
            is_read BOOLEAN DEFAULT 0,
            created_at TEXT,
            FOREIGN KEY (interest_id) REFERENCES buyer_interests(id),
            FOREIGN KEY (sender_id) REFERENCES users(id),
            FOREIGN KEY (receiver_id) REFERENCES users(id)
        )
        ''')

        # Create Transaction Events Table (immutable audit trail)
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS transaction_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            transaction_id INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            actor_id INTEGER,
            actor_role TEXT,
            metadata TEXT,
            previous_event_hash TEXT,
            event_hash TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (transaction_id) REFERENCES transactions(id),
            FOREIGN KEY (actor_id) REFERENCES users(id)
        )
        ''')

        # Create Notifications Table
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            type TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            link TEXT,
            is_read BOOLEAN DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
        ''')

        # Create Payments Table (mock payment records)
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            plot_id INTEGER,
            transaction_id INTEGER,
            payment_type TEXT NOT NULL,
            amount REAL NOT NULL,
            currency TEXT DEFAULT 'MWK',
            status TEXT DEFAULT 'pending',
            payment_method TEXT,
            payment_reference TEXT,
            description TEXT,
            created_at TEXT,
            updated_at TEXT,
            completed_at TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (plot_id) REFERENCES plots(id)
        )
        ''')

        cursor.execute("PRAGMA table_info(payments)")
        payment_columns = {column[1] for column in cursor.fetchall()}
        if 'payment_method' not in payment_columns:
            cursor.execute("ALTER TABLE payments ADD COLUMN payment_method TEXT")
        if 'payment_reference' not in payment_columns:
            cursor.execute("ALTER TABLE payments ADD COLUMN payment_reference TEXT")
        if 'completed_at' not in payment_columns:
            cursor.execute("ALTER TABLE payments ADD COLUMN completed_at TEXT")

        # FR-3: favorites. One row per (user, listing). seen_status / seen_price
        # hold what the user last saw, so the Saved plots page can highlight
        # listings that were sold, withdrawn or repriced since then.
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            listing_id INTEGER NOT NULL,
            seen_status TEXT,
            seen_price REAL,
            created_at TEXT NOT NULL,
            UNIQUE (user_id, listing_id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (listing_id) REFERENCES land_listings(id)
        )
        ''')
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_favorites_listing ON favorites(listing_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_land_listings_plot ON land_listings(plot_id, status)"
        )

        _migrate_leads(cursor)
        _migrate_plot_statuses(cursor)
        _migrate_units(cursor)
        _migrate_leases(cursor)
        from utils.settings import ensure_tables as _settings_tables
        _settings_tables(cursor)
        _migrate_offers(cursor)
        _migrate_trust(cursor)
        _migrate_representation(cursor)
        _migrate_repairs(cursor)

        conn.commit()
        conn.close()
    except sqlite3.DatabaseError as e:
        if "database disk image is malformed" in str(e) and retry_count < 1:
            print(f"Database corrupted: {e}")
            print("Attempting to recover by recreating database...")
            # Backup the corrupted file
            backup_path = DB_PATH + '.corrupted'
            try:
                import shutil
                shutil.move(DB_PATH, backup_path)
                print(f"Corrupted database backed up to: {backup_path}")
            except Exception as backup_error:
                print(f"Could not backup corrupted database: {backup_error}")
                # If backup fails, try deleting directly
                try:
                    os.remove(DB_PATH)
                    print(f"Deleted corrupted database: {DB_PATH}")
                except Exception as delete_error:
                    print(f"Could not delete corrupted database: {delete_error}")
                    raise
            # Retry initialization once
            init_db(retry_count + 1)
        else:
            raise

def _migrate_offers(cursor):
    """Offers on land for sale and their history (see utils/offers.py)."""
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS offers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        listing_id INTEGER NOT NULL,
        plot_id INTEGER,
        interest_id INTEGER,
        buyer_id INTEGER NOT NULL,
        seller_id INTEGER NOT NULL,
        amount REAL NOT NULL,
        conditions TEXT,
        completion_date TEXT,
        status TEXT NOT NULL DEFAULT 'pending',
        counter_amount REAL,
        counter_note TEXT,
        agreed_amount REAL,
        transaction_id INTEGER,
        expires_at TEXT,
        created_at TEXT,
        updated_at TEXT
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS offer_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        offer_id INTEGER NOT NULL,
        actor_id INTEGER,
        action TEXT NOT NULL,
        amount REAL,
        note TEXT,
        created_at TEXT
    )
    ''')
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_offers_listing ON offers(listing_id, status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_offers_buyer ON offers(buyer_id, created_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_offers_interest ON offers(interest_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_offer_events_offer ON offer_events(offer_id)")


def _migrate_trust(cursor):
    """Ratings after a completed sale, and listings reported to admins (routes/trust.py)."""
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS seller_reviews (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        transaction_id INTEGER NOT NULL UNIQUE,
        seller_id INTEGER NOT NULL,
        buyer_id INTEGER NOT NULL,
        rating INTEGER NOT NULL,
        text TEXT,
        created_at TEXT
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS listing_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        listing_id INTEGER NOT NULL,
        reporter_id INTEGER NOT NULL,
        reason TEXT NOT NULL,
        details TEXT,
        status TEXT NOT NULL DEFAULT 'open',
        admin_note TEXT,
        reviewed_by INTEGER,
        reviewed_at TEXT,
        created_at TEXT
    )
    ''')
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_seller_reviews_seller ON seller_reviews(seller_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_listing_reports_status ON listing_reports(status, listing_id)")


def _migrate_units(cursor):
    """Rentable units inside a building (flats, rooms, shops, stalls,
    offices, parking) and the caretakers an owner lets manage a building.
    Safe to run on every start."""
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS units (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        structure_id INTEGER NOT NULL,
        label TEXT NOT NULL,
        unit_type TEXT NOT NULL DEFAULT 'flat',
        floor TEXT,
        size_sqm REAL,
        bedrooms INTEGER,
        bathrooms INTEGER,
        monthly_rent REAL,
        status TEXT NOT NULL DEFAULT 'vacant',
        advertised INTEGER NOT NULL DEFAULT 1,
        description TEXT,
        created_at TEXT,
        updated_at TEXT,
        UNIQUE (structure_id, label),
        FOREIGN KEY (structure_id) REFERENCES structures(id)
    )
    ''')
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_units_status ON units(status, advertised)")
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS building_managers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        structure_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        granted_by INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'active',
        created_at TEXT,
        revoked_at TEXT,
        FOREIGN KEY (structure_id) REFERENCES structures(id),
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    ''')
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_building_managers_user ON building_managers(user_id, status)"
    )
    # Photos of a building. A building needs at least MIN_BUILDING_PHOTOS
    # (routes/units.py) to be registered and to show on the marketplace.
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS structure_images (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        structure_id INTEGER NOT NULL,
        image_path TEXT NOT NULL,
        image_filename TEXT,
        uploaded_by INTEGER,
        created_at TEXT,
        FOREIGN KEY (structure_id) REFERENCES structures(id)
    )
    ''')
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_structure_images ON structure_images(structure_id)")
    # A short line of text under each photo, like a Facebook caption
    cursor.execute("PRAGMA table_info(structure_images)")
    if "caption" not in {column[1] for column in cursor.fetchall()}:
        cursor.execute("ALTER TABLE structure_images ADD COLUMN caption TEXT")
    # Optional photos of one unit (a flat or shop that differs from the rest).
    # The building's photos are still shown with every unit.
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS unit_images (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        unit_id INTEGER NOT NULL,
        image_path TEXT NOT NULL,
        image_filename TEXT,
        caption TEXT,
        uploaded_by INTEGER,
        created_at TEXT,
        FOREIGN KEY (unit_id) REFERENCES units(id)
    )
    ''')
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_unit_images ON unit_images(unit_id)")


def _migrate_leases(cursor):
    """Rentals phase 2: applications for a unit, leases (one live lease per
    unit), and per-building waiting lists. Safe to run on every start."""
    cursor.execute("PRAGMA table_info(structures)")
    if "waitlist_enabled" not in {column[1] for column in cursor.fetchall()}:
        cursor.execute("ALTER TABLE structures ADD COLUMN waitlist_enabled INTEGER NOT NULL DEFAULT 0")
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS rental_applications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        unit_id INTEGER NOT NULL,
        applicant_id INTEGER NOT NULL,
        message TEXT,
        status TEXT NOT NULL DEFAULT 'pending',
        from_waitlist INTEGER NOT NULL DEFAULT 0,
        decision_note TEXT,
        decided_by INTEGER,
        decided_at TEXT,
        created_at TEXT,
        FOREIGN KEY (unit_id) REFERENCES units(id),
        FOREIGN KEY (applicant_id) REFERENCES users(id)
    )
    ''')
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_rental_applications_unit ON rental_applications(unit_id, status)"
    )
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS leases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        unit_id INTEGER NOT NULL,
        structure_id INTEGER NOT NULL,
        tenant_id INTEGER NOT NULL,
        landlord_id INTEGER NOT NULL,
        application_id INTEGER,
        monthly_rent REAL NOT NULL,
        deposit REAL NOT NULL DEFAULT 0,
        start_date TEXT NOT NULL,
        end_date TEXT,
        due_day INTEGER NOT NULL DEFAULT 1,
        grace_days INTEGER NOT NULL DEFAULT 5,
        late_fee REAL,
        notice_days INTEGER NOT NULL DEFAULT 30,
        terms TEXT,
        status TEXT NOT NULL DEFAULT 'reserved',
        hold_until TEXT,
        tenant_confirmed_at TEXT,
        deposit_received_at TEXT,
        activated_at TEXT,
        notice_given_by INTEGER,
        notice_given_at TEXT,
        notice_reason TEXT,
        ended_at TEXT,
        end_note TEXT,
        created_by INTEGER NOT NULL,
        created_at TEXT,
        updated_at TEXT,
        FOREIGN KEY (unit_id) REFERENCES units(id),
        FOREIGN KEY (tenant_id) REFERENCES users(id)
    )
    ''')
    # The rule that matters most: a unit can never have two live leases.
    cursor.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_leases_one_live_per_unit ON leases(unit_id) "
        "WHERE status IN ('reserved', 'active', 'notice')"
    )
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_leases_tenant ON leases(tenant_id, status)")
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS waitlist_entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        structure_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        unit_type TEXT,
        note TEXT,
        status TEXT NOT NULL DEFAULT 'waiting',
        offered_unit_id INTEGER,
        offer_expires_at TEXT,
        created_at TEXT,
        updated_at TEXT,
        FOREIGN KEY (structure_id) REFERENCES structures(id),
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    ''')
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_waitlist_queue ON waitlist_entries(structure_id, status, created_at)"
    )


def _migrate_plot_statuses(cursor):
    """Older official approvals stored the action word ("approve"/"reject")
    as the plot status. Everything else (certificates, selling, transfers)
    expects "approved"/"rejected", so fix those rows once."""
    cursor.execute("UPDATE plots SET status = 'approved' WHERE status = 'approve'")
    cursor.execute("UPDATE plots SET status = 'rejected' WHERE status = 'reject'")


def _migrate_leads(cursor):
    """Buyer leads (contact form, site visits, seller pipeline) and saved
    searches with alerts. Safe to run on every start."""
    # buyer_interests.status stays the privacy gate the old code used:
    #   pending_consent -> contact_shared (owner accepted) | rejected
    # lead_status is the seller's pipeline:
    #   new, contacted, visit_booked, offer, sold, closed
    cursor.execute("PRAGMA table_info(buyer_interests)")
    interest_columns = {column[1] for column in cursor.fetchall()}
    for name, definition in [
        ("lead_status", "TEXT"),
        ("contact_name", "TEXT"),
        ("contact_phone", "TEXT"),
        ("contact_email", "TEXT"),
        ("wants_visit", "BOOLEAN DEFAULT 0"),
        ("transaction_id", "INTEGER"),
        ("seller_note", "TEXT"),
        ("last_activity_at", "TEXT"),
    ]:
        if name not in interest_columns:
            cursor.execute(f"ALTER TABLE buyer_interests ADD COLUMN {name} {definition}")
    # Old interests: map the consent status onto the new pipeline once.
    cursor.execute("""
        UPDATE buyer_interests
        SET lead_status = CASE status
                WHEN 'contact_shared' THEN 'contacted'
                WHEN 'rejected' THEN 'closed'
                ELSE 'new'
            END,
            last_activity_at = COALESCE(last_activity_at, updated_at, created_at)
        WHERE lead_status IS NULL
    """)
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_buyer_interests_seller ON buyer_interests(seller_id, lead_status)"
    )
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_buyer_interests_listing ON buyer_interests(listing_id, buyer_id)"
    )

    cursor.execute("PRAGMA table_info(transactions)")
    if "interest_id" not in {column[1] for column in cursor.fetchall()}:
        cursor.execute("ALTER TABLE transactions ADD COLUMN interest_id INTEGER REFERENCES buyer_interests(id)")

    # Site visits: the buyer proposes up to three times, the owner confirms one.
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS visit_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        interest_id INTEGER NOT NULL,
        proposed_slots TEXT NOT NULL,
        confirmed_slot TEXT,
        status TEXT NOT NULL DEFAULT 'requested',
        buyer_note TEXT,
        seller_note TEXT,
        reminder_sent_at TEXT,
        created_by INTEGER,
        created_at TEXT NOT NULL,
        updated_at TEXT,
        FOREIGN KEY (interest_id) REFERENCES buyer_interests(id)
    )
    ''')
    cursor.execute(
        "CREATE INDEX IF NOT EXISTS idx_visit_requests_interest ON visit_requests(interest_id, status)"
    )

    # Owner price changes, used for price-drop alerts.
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS listing_price_changes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        listing_id INTEGER NOT NULL,
        old_price REAL,
        new_price REAL,
        changed_by INTEGER,
        created_at TEXT NOT NULL,
        FOREIGN KEY (listing_id) REFERENCES land_listings(id)
    )
    ''')

    # Saved searches (FR-3.4 to 3.8). filters is JSON.
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS saved_searches (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        filters TEXT NOT NULL,
        alert_in_app BOOLEAN NOT NULL DEFAULT 1,
        alert_sms BOOLEAN NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    ''')
    # One row per alert sent, so the same listing/price is never alerted twice.
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS saved_search_alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        search_id INTEGER NOT NULL,
        listing_id INTEGER NOT NULL,
        kind TEXT NOT NULL,
        price REAL,
        created_at TEXT NOT NULL,
        UNIQUE (search_id, listing_id, kind, price),
        FOREIGN KEY (search_id) REFERENCES saved_searches(id),
        FOREIGN KEY (listing_id) REFERENCES land_listings(id)
    )
    ''')


def _migrate_representation(cursor):
    """Helpers acting for an owner, companies and their teams, and the audit
    trail of who changed a listing (utils/access.py, FR-10)."""
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS representation_grants (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        owner_id INTEGER NOT NULL,
        grantee_id INTEGER,
        plot_id INTEGER NOT NULL,
        capability TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'invited',
        code TEXT UNIQUE,
        days INTEGER NOT NULL DEFAULT 90,
        note TEXT,
        invite_expires_at TEXT,
        expires_at TEXT,
        accepted_at TEXT,
        ended_at TEXT,
        ended_by INTEGER,
        created_at TEXT
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS organizations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        reg_number TEXT,
        kind TEXT,
        phone TEXT,
        email TEXT,
        district TEXT,
        about TEXT,
        doc_path TEXT,
        verification_status TEXT NOT NULL DEFAULT 'pending',
        review_note TEXT,
        verified_by INTEGER,
        verified_at TEXT,
        created_by INTEGER NOT NULL,
        created_at TEXT,
        updated_at TEXT
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS org_members (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        org_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        member_role TEXT NOT NULL DEFAULT 'agent',
        added_by INTEGER,
        created_at TEXT,
        UNIQUE(org_id, user_id)
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        actor_id INTEGER NOT NULL,
        owner_id INTEGER,
        via TEXT NOT NULL DEFAULT 'owner',
        grant_id INTEGER,
        org_id INTEGER,
        action TEXT NOT NULL,
        target_type TEXT NOT NULL,
        target_id INTEGER,
        plot_id INTEGER,
        detail TEXT,
        created_at TEXT
    )
    ''')
    cursor.execute("PRAGMA table_info(land_listings)")
    cols = [c[1] for c in cursor.fetchall()]
    if "org_id" not in cols:
        cursor.execute("ALTER TABLE land_listings ADD COLUMN org_id INTEGER")
    if "created_by" not in cols:
        cursor.execute("ALTER TABLE land_listings ADD COLUMN created_by INTEGER")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_grants_grantee ON representation_grants(grantee_id, status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_grants_plot ON representation_grants(plot_id, status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_org_members_user ON org_members(user_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_audit_plot ON audit_log(plot_id, created_at)")


def _migrate_repairs(cursor):
    """Tenants report problems in their unit to the landlord (routes/repairs.py)."""
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS repair_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lease_id INTEGER NOT NULL,
        unit_id INTEGER NOT NULL,
        structure_id INTEGER NOT NULL,
        tenant_id INTEGER NOT NULL,
        category TEXT NOT NULL,
        urgency TEXT NOT NULL DEFAULT 'soon',
        title TEXT NOT NULL,
        description TEXT,
        may_enter INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'reported',
        visit_at TEXT,
        seen_at TEXT,
        fixed_at TEXT,
        closed_at TEXT,
        closed_how TEXT,
        reopened INTEGER NOT NULL DEFAULT 0,
        created_at TEXT,
        updated_at TEXT
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS repair_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        repair_id INTEGER NOT NULL,
        user_id INTEGER,
        kind TEXT NOT NULL,
        text TEXT,
        created_at TEXT
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS repair_photos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        repair_id INTEGER NOT NULL,
        image_path TEXT NOT NULL,
        image_filename TEXT,
        caption TEXT,
        uploaded_by INTEGER,
        created_at TEXT
    )
    ''')
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_repairs_structure ON repair_requests(structure_id, status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_repairs_tenant ON repair_requests(tenant_id, status)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_repair_events ON repair_events(repair_id)")


class SQLiteClient:
    def __init__(self):
        # Ensure DB is initialized
        init_db()
        
    def _dict_factory(self, cursor, row):
        d = {}
        for idx, col in enumerate(cursor.description):
            d[col[0]] = row[idx]
        return d

    def select(self, table, columns="*", eq=None, order=None):
        conn = get_db_connection()
        conn.row_factory = self._dict_factory
        cursor = conn.cursor()
        
        query = f"SELECT {columns} FROM {table}"
        params = []
        
        if eq:
            conditions = []
            for key, value in eq.items():
                conditions.append(f"{key} = ?")
                params.append(value)
            query += " WHERE " + " AND ".join(conditions)
            
        if order:
            query += f" ORDER BY {order}"
            
        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()
        return rows

    def insert(self, table, data):
        conn = get_db_connection()
        conn.row_factory = self._dict_factory
        cursor = conn.cursor()
        
        is_list = isinstance(data, list)
        items = data if is_list else [data]
        
        inserted_rows = []
        for item in items:
            # Handle JSON serialization for 'points' in plots
            if 'points' in item and isinstance(item['points'], list):
                item['points'] = json.dumps(item['points'])
                
            columns = ', '.join(item.keys())
            placeholders = ', '.join(['?'] * len(item))
            values = tuple(item.values())
            
            query = f"INSERT INTO {table} ({columns}) VALUES ({placeholders})"
            cursor.execute(query, values)
            
            # Fetch the inserted row (sqlite3 lastrowid)
            cursor.execute(f"SELECT * FROM {table} WHERE id = ?", (cursor.lastrowid,))
            inserted_rows.append(cursor.fetchone())
            
        conn.commit()
        conn.close()
        
        return inserted_rows if is_list else (inserted_rows[0] if inserted_rows else None)

    def update(self, table, data, eq=None):
        conn = get_db_connection()
        conn.row_factory = self._dict_factory
        cursor = conn.cursor()
        
        if 'points' in data and isinstance(data['points'], list):
            data['points'] = json.dumps(data['points'])
            
        set_clause = ', '.join([f"{k} = ?" for k in data.keys()])
        values = list(data.values())
        
        query = f"UPDATE {table} SET {set_clause}"
        
        if eq:
            conditions = []
            for key, value in eq.items():
                conditions.append(f"{key} = ?")
                values.append(value)
            query += " WHERE " + " AND ".join(conditions)
            
        cursor.execute(query, tuple(values))
        conn.commit()
        
        # We try to return updated rows if eq was provided and simple
        updated_rows = []
        if eq and len(eq) == 1 and 'id' in eq:
            cursor.execute(f"SELECT * FROM {table} WHERE id = ?", (eq['id'],))
            updated_rows = cursor.fetchall()
            
        conn.close()
        return updated_rows

    def delete(self, table, eq):
        conn = get_db_connection()
        conn.row_factory = self._dict_factory
        cursor = conn.cursor()
        
        query = f"DELETE FROM {table}"
        params = []
        
        if eq:
            conditions = []
            for key, value in eq.items():
                conditions.append(f"{key} = ?")
                params.append(value)
            query += " WHERE " + " AND ".join(conditions)
            
        cursor.execute(query, tuple(params))
        conn.commit()
        conn.close()
        return True

    def create_citizen_registration(self, user_data, registration_data):
        conn = get_db_connection()
        conn.row_factory = self._dict_factory
        cursor = conn.cursor()
        try:
            cursor.execute("BEGIN")
            columns = ", ".join(user_data.keys())
            placeholders = ", ".join(["?"] * len(user_data))
            cursor.execute(
                f"INSERT INTO users ({columns}) VALUES ({placeholders})",
                tuple(user_data.values()),
            )
            user_id = cursor.lastrowid
            registration_data = {**registration_data, "user_id": user_id}
            columns = ", ".join(registration_data.keys())
            placeholders = ", ".join(["?"] * len(registration_data))
            cursor.execute(
                f"INSERT INTO citizen_registrations ({columns}) VALUES ({placeholders})",
                tuple(registration_data.values()),
            )
            cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            user = cursor.fetchone()
            conn.commit()
            return user
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def review_citizen_registration(self, registration_id, decision, reason, reviewer_id, reviewed_at):
        conn = get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("BEGIN IMMEDIATE")
            cursor.execute(
                "SELECT user_id FROM citizen_registrations WHERE id = ? AND status = 'pending'",
                (registration_id,),
            )
            registration = cursor.fetchone()
            if not registration:
                conn.rollback()
                return False

            user_id = registration[0]
            cursor.execute(
                '''
                UPDATE citizen_registrations
                SET status = ?, review_reason = ?, reviewed_by = ?, reviewed_at = ?
                WHERE id = ? AND status = 'pending'
                ''',
                (decision, reason or None, reviewer_id, reviewed_at, registration_id),
            )
            if cursor.rowcount != 1:
                conn.rollback()
                return False

            cursor.execute(
                "UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?",
                (1 if decision == "approved" else 0, reviewed_at, user_id),
            )
            if cursor.rowcount != 1:
                raise sqlite3.DatabaseError("Citizen account could not be updated during review.")

            conn.commit()
            return True
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

db = SQLiteClient()

