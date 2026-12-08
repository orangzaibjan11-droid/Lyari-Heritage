import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("LYARI_DB_PATH", BASE_DIR / "lyari_heritage.db"))
UPLOAD_ROOT = Path(os.environ.get("LYARI_UPLOAD_DIR", BASE_DIR / "uploads"))

ALLOWED_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
ALLOWED_MEDIA_EXT = {".mp3", ".wav", ".ogg", ".mp4", ".webm"}
ALLOWED_DOC_EXT = {".pdf", ".txt", ".md", ".csv", ".doc", ".docx"}
ALLOWED_UPLOAD_EXT = ALLOWED_IMAGE_EXT | ALLOWED_MEDIA_EXT | ALLOWED_DOC_EXT

USER_ROLES = (
    "super_admin",
    "founder_director",
    "editor",
    "reviewer",
    "editorial_reviewer",
    "researcher",
    "field_surveyor",
    "sports_researcher",
    "political_researcher",
    "cultural_researcher",
    "contributor",
)

WORKFLOW_STATUSES = (
    "draft",
    "submitted",
    "pending_review",
    "editorial_review",
    "correction_requested",
    "resubmitted",
    "approved",
    "published",
    "archived",
)

VERIFICATION_LABELS = (
    "verified",
    "partially_verified",
    "oral_history",
    "disputed",
    "unverified",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {r["name"] for r in rows}


def _ensure_column(conn: sqlite3.Connection, table_name: str, column_name: str, column_def: str) -> None:
    if column_name not in _table_columns(conn, table_name):
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_def}")


def _migrate_users_table_if_needed(conn: sqlite3.Connection) -> None:
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
    if not row or not row["sql"]:
        return
    if "founder_director" in row["sql"]:
        return
    conn.execute("PRAGMA foreign_keys = OFF;")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN (
                'super_admin','founder_director','editor','reviewer','editorial_reviewer',
                'researcher','field_surveyor','sports_researcher','political_researcher',
                'cultural_researcher','contributor'
            )),
            full_name TEXT NOT NULL,
            bio TEXT DEFAULT '',
            assigned_departments TEXT DEFAULT '',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        INSERT INTO users_new (id, username, email, password_hash, role, full_name, bio, is_active, created_at)
        SELECT id, username, email, password_hash, role, full_name, bio, is_active, created_at FROM users;
        DROP TABLE users;
        ALTER TABLE users_new RENAME TO users;
        """
    )
    conn.execute("PRAGMA foreign_keys = ON;")


def _migrate_contributions_table_if_needed(conn: sqlite3.Connection) -> None:
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='contributions'").fetchone()
    if not row or not row["sql"]:
        return
    if "tracking_code" in _table_columns(conn, "contributions") and "building" in row["sql"]:
        return
    conn.execute("PRAGMA foreign_keys = OFF;")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS contributions_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tracking_code TEXT UNIQUE DEFAULT '',
            contributor_name TEXT DEFAULT 'Anonymous Contributor',
            contributor_email TEXT DEFAULT '',
            department_slug TEXT DEFAULT 'dept-01-lyari-history',
            contribution_type TEXT NOT NULL CHECK(contribution_type IN (
                'photo','memory','document','correction','research',
                'story','building','road_chowk','football','culture','writers_artists','community_problem','solution'
            )),
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            location_text TEXT DEFAULT '',
            approximate_date TEXT DEFAULT '',
            source_info TEXT DEFAULT '',
            file_path TEXT DEFAULT '',
            consent_given INTEGER NOT NULL DEFAULT 0,
            copyright_declared INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','editorial_review','correction_requested','approved','rejected','archived')),
            reviewer_notes TEXT DEFAULT '',
            reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL,
            reviewed_at TEXT DEFAULT ''
        );
        INSERT INTO contributions_new (
            id, contributor_name, contributor_email, contribution_type, title, description,
            location_text, approximate_date, source_info, file_path, consent_given,
            copyright_declared, status, reviewer_notes, reviewed_by, created_at, reviewed_at
        )
        SELECT
            id, contributor_name, contributor_email, contribution_type, title, description,
            location_text, approximate_date, source_info, file_path, consent_given,
            copyright_declared, status, reviewer_notes, reviewed_by, created_at, reviewed_at
        FROM contributions;
        DROP TABLE contributions;
        ALTER TABLE contributions_new RENAME TO contributions;
        """
    )
    conn.execute("PRAGMA foreign_keys = ON;")
    # Backfill tracking codes for legacy rows
    for r in conn.execute("SELECT id FROM contributions WHERE tracking_code IS NULL OR tracking_code = ''").fetchall():
        conn.execute("UPDATE contributions SET tracking_code=? WHERE id=?", (f"LH-CON-{r['id']:04d}", r["id"]))


def init_db() -> None:
    UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
    for sub in ("photos", "audio", "video", "documents", "contributions", "buildings", "roads", "comparisons", "cases"):
        (UPLOAD_ROOT / sub).mkdir(parents=True, exist_ok=True)

    conn = get_db()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS languages (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            native_name TEXT NOT NULL,
            direction TEXT NOT NULL DEFAULT 'ltr',
            is_active INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS site_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN (
                'super_admin','founder_director','editor','reviewer','editorial_reviewer',
                'researcher','field_surveyor','sports_researcher','political_researcher',
                'cultural_researcher','contributor'
            )),
            full_name TEXT NOT NULL,
            bio TEXT DEFAULT '',
            assigned_departments TEXT DEFAULT '',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT UNIQUE NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            name_en TEXT NOT NULL,
            name_ur TEXT DEFAULT '',
            name_bal TEXT DEFAULT '',
            description_en TEXT NOT NULL DEFAULT '',
            description_ur TEXT DEFAULT '',
            description_bal TEXT DEFAULT '',
            lead_role TEXT DEFAULT '',
            icon TEXT DEFAULT 'archive',
            is_public INTEGER NOT NULL DEFAULT 1,
            sort_order INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS team_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            display_name TEXT NOT NULL,
            role_title TEXT NOT NULL,
            team_group TEXT NOT NULL,
            aliases TEXT DEFAULT '',
            assigned_departments TEXT DEFAULT '',
            official_email TEXT DEFAULT '',
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            sort_order INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            name_en TEXT NOT NULL,
            name_ur TEXT DEFAULT '',
            name_bal TEXT DEFAULT '',
            description_en TEXT DEFAULT '',
            description_ur TEXT DEFAULT '',
            description_bal TEXT DEFAULT '',
            icon TEXT DEFAULT 'archive',
            sort_order INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
            department_slug TEXT DEFAULT 'dept-01-lyari-history',
            author_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            author_name TEXT NOT NULL DEFAULT 'Archive Editorial Desk',
            primary_lang TEXT NOT NULL DEFAULT 'en' REFERENCES languages(code),
            historical_period TEXT DEFAULT '',
            year_start INTEGER,
            year_end INTEGER,
            featured_image TEXT DEFAULT '',
            verification_label TEXT NOT NULL DEFAULT 'unverified',
            status TEXT NOT NULL DEFAULT 'draft',
            is_featured INTEGER NOT NULL DEFAULT 0,
            is_demo INTEGER NOT NULL DEFAULT 0,
            views_count INTEGER NOT NULL DEFAULT 0,
            published_at TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS article_translations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
            lang_code TEXT NOT NULL REFERENCES languages(code),
            title TEXT NOT NULL,
            summary TEXT NOT NULL DEFAULT '',
            content TEXT NOT NULL DEFAULT '',
            review_status TEXT NOT NULL DEFAULT 'draft' CHECK(review_status IN ('draft', 'human_reviewed', 'published')),
            translator_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(article_id, lang_code)
        );

        CREATE TABLE IF NOT EXISTS article_relations (
            article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
            related_article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
            PRIMARY KEY (article_id, related_article_id)
        );

        CREATE TABLE IF NOT EXISTS personalities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            department_slug TEXT DEFAULT 'dept-01-lyari-history',
            name_en TEXT NOT NULL,
            name_ur TEXT DEFAULT '',
            name_bal TEXT DEFAULT '',
            role_en TEXT NOT NULL,
            role_ur TEXT DEFAULT '',
            role_bal TEXT DEFAULT '',
            birth_year TEXT DEFAULT '',
            death_year TEXT DEFAULT '',
            era TEXT DEFAULT '',
            biography_en TEXT NOT NULL DEFAULT '',
            biography_ur TEXT DEFAULT '',
            biography_bal TEXT DEFAULT '',
            portrait_url TEXT DEFAULT '',
            verification_label TEXT NOT NULL DEFAULT 'unverified',
            status TEXT NOT NULL DEFAULT 'draft',
            is_featured INTEGER NOT NULL DEFAULT 0,
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS places (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            department_slug TEXT DEFAULT 'dept-12-heritage-map',
            map_category TEXT DEFAULT 'cultural_place',
            name_en TEXT NOT NULL,
            name_ur TEXT DEFAULT '',
            name_bal TEXT DEFAULT '',
            area_en TEXT DEFAULT 'Lyari, Karachi',
            area_ur TEXT DEFAULT '',
            area_bal TEXT DEFAULT '',
            description_en TEXT NOT NULL DEFAULT '',
            description_ur TEXT DEFAULT '',
            description_bal TEXT DEFAULT '',
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            era TEXT DEFAULT '',
            image_url TEXT DEFAULT '',
            verification_label TEXT NOT NULL DEFAULT 'verified',
            status TEXT NOT NULL DEFAULT 'draft',
            is_featured INTEGER NOT NULL DEFAULT 0,
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            year INTEGER NOT NULL,
            date_label TEXT DEFAULT '',
            title_en TEXT NOT NULL,
            title_ur TEXT DEFAULT '',
            title_bal TEXT DEFAULT '',
            description_en TEXT NOT NULL DEFAULT '',
            description_ur TEXT DEFAULT '',
            description_bal TEXT DEFAULT '',
            period TEXT DEFAULT '',
            place_id INTEGER REFERENCES places(id) ON DELETE SET NULL,
            article_id INTEGER REFERENCES articles(id) ON DELETE SET NULL,
            verification_label TEXT NOT NULL DEFAULT 'unverified',
            status TEXT NOT NULL DEFAULT 'draft',
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS photos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title_en TEXT NOT NULL,
            title_ur TEXT DEFAULT '',
            title_bal TEXT DEFAULT '',
            caption_en TEXT NOT NULL DEFAULT '',
            caption_ur TEXT DEFAULT '',
            caption_bal TEXT DEFAULT '',
            year_taken TEXT DEFAULT '',
            location_text TEXT DEFAULT '',
            place_id INTEGER REFERENCES places(id) ON DELETE SET NULL,
            photographer TEXT DEFAULT 'Unattributed',
            historical_context_en TEXT DEFAULT '',
            historical_context_ur TEXT DEFAULT '',
            historical_context_bal TEXT DEFAULT '',
            image_url TEXT NOT NULL,
            verification_label TEXT NOT NULL DEFAULT 'unverified',
            status TEXT NOT NULL DEFAULT 'draft',
            is_featured INTEGER NOT NULL DEFAULT 0,
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS interviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            department_slug TEXT DEFAULT 'dept-10-oral-history',
            interviewee_name TEXT NOT NULL,
            interviewer_name TEXT DEFAULT 'Archive Oral History Team',
            recorded_date TEXT DEFAULT '',
            duration_label TEXT DEFAULT '',
            location_text TEXT DEFAULT 'Lyari, Karachi',
            language_spoken TEXT DEFAULT 'Balochi / Urdu',
            audio_url TEXT DEFAULT '',
            video_url TEXT DEFAULT '',
            consent_recorded INTEGER NOT NULL DEFAULT 1,
            consent_reference TEXT DEFAULT '',
            title_en TEXT NOT NULL,
            title_ur TEXT DEFAULT '',
            title_bal TEXT DEFAULT '',
            summary_en TEXT NOT NULL DEFAULT '',
            summary_ur TEXT DEFAULT '',
            summary_bal TEXT DEFAULT '',
            transcript_en TEXT DEFAULT '',
            transcript_ur TEXT DEFAULT '',
            transcript_bal TEXT DEFAULT '',
            verification_label TEXT NOT NULL DEFAULT 'oral_history',
            status TEXT NOT NULL DEFAULT 'draft',
            is_featured INTEGER NOT NULL DEFAULT 0,
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            department_slug TEXT DEFAULT 'dept-11-research-library',
            doc_type TEXT NOT NULL CHECK(doc_type IN ('book', 'poetry', 'newspaper', 'report', 'article', 'archive_doc', 'map', 'notification')),
            title_en TEXT NOT NULL,
            title_ur TEXT DEFAULT '',
            title_bal TEXT DEFAULT '',
            author_name TEXT DEFAULT '',
            publication_year TEXT DEFAULT '',
            publisher TEXT DEFAULT '',
            language_code TEXT DEFAULT 'en' REFERENCES languages(code),
            description_en TEXT NOT NULL DEFAULT '',
            description_ur TEXT DEFAULT '',
            description_bal TEXT DEFAULT '',
            file_url TEXT DEFAULT '',
            external_citation TEXT DEFAULT '',
            verification_label TEXT NOT NULL DEFAULT 'unverified',
            status TEXT NOT NULL DEFAULT 'draft',
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        -- Dept 02: Heritage Buildings Protection
        CREATE TABLE IF NOT EXISTS heritage_buildings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            name_en TEXT NOT NULL,
            name_ur TEXT DEFAULT '',
            name_bal TEXT DEFAULT '',
            location_text TEXT NOT NULL,
            architectural_era TEXT DEFAULT '',
            condition_status TEXT NOT NULL DEFAULT 'fair' CHECK(condition_status IN ('good', 'fair', 'deteriorating', 'endangered', 'critical')),
            risk_level TEXT NOT NULL DEFAULT 'medium' CHECK(risk_level IN ('low', 'medium', 'high', 'critical')),
            description_en TEXT NOT NULL DEFAULT '',
            description_ur TEXT DEFAULT '',
            description_bal TEXT DEFAULT '',
            condition_report TEXT DEFAULT '',
            reference_source TEXT DEFAULT '',
            image_url TEXT DEFAULT '',
            latitude REAL,
            longitude REAL,
            researcher_name TEXT DEFAULT '',
            verification_label TEXT NOT NULL DEFAULT 'unverified',
            status TEXT NOT NULL DEFAULT 'draft',
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- Dept 03: Historical Roads & Chowks
        CREATE TABLE IF NOT EXISTS historical_roads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            record_kind TEXT NOT NULL DEFAULT 'road' CHECK(record_kind IN ('road', 'chowk')),
            current_name_en TEXT NOT NULL,
            current_name_ur TEXT DEFAULT '',
            current_name_bal TEXT DEFAULT '',
            old_names TEXT NOT NULL DEFAULT '',
            naming_history_en TEXT NOT NULL DEFAULT '',
            naming_history_ur TEXT DEFAULT '',
            naming_history_bal TEXT DEFAULT '',
            era TEXT DEFAULT '',
            area_text TEXT DEFAULT 'Lyari, Karachi',
            reference_source TEXT DEFAULT '',
            image_url TEXT DEFAULT '',
            latitude REAL,
            longitude REAL,
            researcher_name TEXT DEFAULT '',
            verification_label TEXT NOT NULL DEFAULT 'unverified',
            status TEXT NOT NULL DEFAULT 'draft',
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- Dept 04: Football & Sports
        CREATE TABLE IF NOT EXISTS football_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            record_kind TEXT NOT NULL DEFAULT 'player' CHECK(record_kind IN ('player', 'club', 'tournament', 'ground')),
            name_en TEXT NOT NULL,
            name_ur TEXT DEFAULT '',
            name_bal TEXT DEFAULT '',
            sport_type TEXT DEFAULT 'Football',
            era TEXT DEFAULT '',
            club_or_ground TEXT DEFAULT '',
            achievements_en TEXT NOT NULL DEFAULT '',
            achievements_ur TEXT DEFAULT '',
            achievements_bal TEXT DEFAULT '',
            stats_summary TEXT DEFAULT '',
            reference_source TEXT DEFAULT '',
            image_url TEXT DEFAULT '',
            latitude REAL,
            longitude REAL,
            researcher_name TEXT DEFAULT 'Orangzaib Baloch',
            verification_label TEXT NOT NULL DEFAULT 'unverified',
            status TEXT NOT NULL DEFAULT 'draft',
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- Dept 05: Political Research
        CREATE TABLE IF NOT EXISTS political_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            record_kind TEXT NOT NULL DEFAULT 'movement' CHECK(record_kind IN ('party', 'personality', 'movement', 'policy')),
            title_en TEXT NOT NULL,
            title_ur TEXT DEFAULT '',
            title_bal TEXT DEFAULT '',
            era TEXT DEFAULT '',
            documented_facts_en TEXT NOT NULL DEFAULT '',
            documented_facts_ur TEXT DEFAULT '',
            documented_facts_bal TEXT DEFAULT '',
            attributed_claims TEXT DEFAULT '',
            reference_source TEXT DEFAULT '',
            researcher_name TEXT DEFAULT 'Orangzaib Baloch',
            verification_label TEXT NOT NULL DEFAULT 'partially_verified',
            status TEXT NOT NULL DEFAULT 'draft',
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- Dept 08: Community Problems & Solutions
        CREATE TABLE IF NOT EXISTS community_problems (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            title_en TEXT NOT NULL,
            title_ur TEXT DEFAULT '',
            title_bal TEXT DEFAULT '',
            location_text TEXT NOT NULL,
            problem_category TEXT DEFAULT 'Civic Infrastructure',
            description_en TEXT NOT NULL DEFAULT '',
            description_ur TEXT DEFAULT '',
            description_bal TEXT DEFAULT '',
            proposed_solution_en TEXT NOT NULL DEFAULT '',
            proposed_solution_ur TEXT DEFAULT '',
            proposed_solution_bal TEXT DEFAULT '',
            responsible_authority TEXT DEFAULT '',
            follow_up_status TEXT NOT NULL DEFAULT 'documented' CHECK(follow_up_status IN ('documented', 'submitted', 'in_progress', 'resolved')),
            evidence_url TEXT DEFAULT '',
            latitude REAL,
            longitude REAL,
            researcher_name TEXT DEFAULT '',
            verification_label TEXT NOT NULL DEFAULT 'partially_verified',
            status TEXT NOT NULL DEFAULT 'draft',
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- Dept 09: Old Lyari vs Modern Lyari
        CREATE TABLE IF NOT EXISTS photo_comparisons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            title_en TEXT NOT NULL,
            title_ur TEXT DEFAULT '',
            title_bal TEXT DEFAULT '',
            location_text TEXT NOT NULL,
            road_or_building TEXT DEFAULT '',
            old_year TEXT DEFAULT '',
            modern_year TEXT DEFAULT '',
            old_image_url TEXT NOT NULL,
            modern_image_url TEXT NOT NULL,
            description_en TEXT NOT NULL DEFAULT '',
            description_ur TEXT DEFAULT '',
            description_bal TEXT DEFAULT '',
            reference_source TEXT DEFAULT '',
            latitude REAL,
            longitude REAL,
            researcher_name TEXT DEFAULT '',
            verification_label TEXT NOT NULL DEFAULT 'unverified',
            status TEXT NOT NULL DEFAULT 'draft',
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- Dept 13: Government Heritage Protection & Action Desk
        CREATE TABLE IF NOT EXISTS protection_cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_code TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            building_id INTEGER REFERENCES heritage_buildings(id) ON DELETE SET NULL,
            target_authority TEXT NOT NULL,
            risk_level TEXT NOT NULL DEFAULT 'high' CHECK(risk_level IN ('low', 'medium', 'high', 'critical')),
            significance_summary TEXT NOT NULL DEFAULT '',
            condition_summary TEXT NOT NULL DEFAULT '',
            application_draft TEXT NOT NULL DEFAULT '',
            official_reference_no TEXT DEFAULT '',
            submission_date TEXT DEFAULT '',
            inspection_report TEXT DEFAULT '',
            response_status TEXT NOT NULL DEFAULT 'drafting' CHECK(response_status IN ('drafting', 'awaiting_approval', 'submitted', 'inspection_scheduled', 'response_received', 'closed')),
            follow_up_history TEXT DEFAULT '',
            evidence_url TEXT DEFAULT '',
            created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            approved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            is_confidential INTEGER NOT NULL DEFAULT 1,
            is_demo INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        -- 8-Stage Editorial Review History
        CREATE TABLE IF NOT EXISTS editorial_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL,
            entity_id INTEGER NOT NULL,
            from_status TEXT DEFAULT '',
            to_status TEXT NOT NULL,
            verification_label TEXT DEFAULT '',
            reviewer_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            reviewer_name TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS archive_references (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL,
            entity_id INTEGER NOT NULL,
            citation_title TEXT NOT NULL,
            author_or_source TEXT DEFAULT '',
            year TEXT DEFAULT '',
            url TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS contributions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tracking_code TEXT UNIQUE DEFAULT '',
            contributor_name TEXT DEFAULT 'Anonymous Contributor',
            contributor_email TEXT DEFAULT '',
            department_slug TEXT DEFAULT 'dept-01-lyari-history',
            contribution_type TEXT NOT NULL CHECK(contribution_type IN (
                'photo','memory','document','correction','research',
                'story','building','road_chowk','football','culture','writers_artists','community_problem','solution'
            )),
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            location_text TEXT DEFAULT '',
            approximate_date TEXT DEFAULT '',
            source_info TEXT DEFAULT '',
            file_path TEXT DEFAULT '',
            consent_given INTEGER NOT NULL DEFAULT 0,
            copyright_declared INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','editorial_review','correction_requested','approved','rejected','archived')),
            reviewer_notes TEXT DEFAULT '',
            reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL,
            reviewed_at TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS bookmarks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            entity_type TEXT NOT NULL,
            entity_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(user_id, entity_type, entity_id)
        );

        CREATE TABLE IF NOT EXISTS site_sections (
            section_key TEXT PRIMARY KEY,
            title_en TEXT NOT NULL,
            title_ur TEXT DEFAULT '',
            title_bal TEXT DEFAULT '',
            is_visible INTEGER NOT NULL DEFAULT 1,
            sort_order INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            username TEXT DEFAULT 'system',
            action TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            entity_id INTEGER,
            details TEXT DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS analytics_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL CHECK(event_type IN ('page_view', 'search', 'ai_query', 'article_view')),
            query_text TEXT DEFAULT '',
            entity_type TEXT DEFAULT '',
            entity_id INTEGER,
            lang_code TEXT DEFAULT 'en',
            created_at TEXT NOT NULL
        );
        """
    )

    # Upgrade legacy tables safely if database already existed
    _migrate_users_table_if_needed(conn)
    _migrate_contributions_table_if_needed(conn)
    _ensure_column(conn, "users", "assigned_departments", "TEXT DEFAULT ''")
    _ensure_column(conn, "articles", "department_slug", "TEXT DEFAULT 'dept-01-lyari-history'")
    _ensure_column(conn, "articles", "verification_label", "TEXT NOT NULL DEFAULT 'unverified'")
    _ensure_column(conn, "personalities", "department_slug", "TEXT DEFAULT 'dept-01-lyari-history'")
    _ensure_column(conn, "personalities", "verification_label", "TEXT NOT NULL DEFAULT 'unverified'")
    _ensure_column(conn, "places", "department_slug", "TEXT DEFAULT 'dept-12-heritage-map'")
    _ensure_column(conn, "places", "map_category", "TEXT DEFAULT 'cultural_place'")
    _ensure_column(conn, "places", "verification_label", "TEXT NOT NULL DEFAULT 'verified'")
    _ensure_column(conn, "events", "verification_label", "TEXT NOT NULL DEFAULT 'unverified'")
    _ensure_column(conn, "photos", "verification_label", "TEXT NOT NULL DEFAULT 'unverified'")
    _ensure_column(conn, "interviews", "department_slug", "TEXT DEFAULT 'dept-10-oral-history'")
    _ensure_column(conn, "interviews", "consent_recorded", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(conn, "interviews", "consent_reference", "TEXT DEFAULT ''")
    _ensure_column(conn, "interviews", "verification_label", "TEXT NOT NULL DEFAULT 'oral_history'")
    _ensure_column(conn, "documents", "department_slug", "TEXT DEFAULT 'dept-11-research-library'")
    _ensure_column(conn, "documents", "verification_label", "TEXT NOT NULL DEFAULT 'unverified'")

    conn.commit()
    conn.close()


def log_audit(conn: sqlite3.Connection, user_id, username: str, action: str, entity_type: str, entity_id=None, details: str = "") -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (user_id, username, action, entity_type, entity_id, details, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, username or "system", action, entity_type, entity_id, details, utc_now()),
    )


def log_editorial_review(
    conn: sqlite3.Connection,
    entity_type: str,
    entity_id: int,
    from_status: str,
    to_status: str,
    verification_label: str,
    reviewer_id,
    reviewer_name: str,
    notes: str = "",
) -> None:
    conn.execute(
        """
        INSERT INTO editorial_reviews (entity_type, entity_id, from_status, to_status, verification_label, reviewer_id, reviewer_name, notes, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (entity_type, entity_id, from_status or "", to_status, verification_label or "", reviewer_id, reviewer_name or "System", notes, utc_now()),
    )


def log_analytics(conn: sqlite3.Connection, event_type: str, query_text: str = "", entity_type: str = "", entity_id=None, lang_code: str = "en") -> None:
    conn.execute(
        """
        INSERT INTO analytics_events (event_type, query_text, entity_type, entity_id, lang_code, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (event_type, query_text[:300], entity_type, entity_id, lang_code, utc_now()),
    )
