import os
import secrets
import uuid
from pathlib import Path
from flask import (
    Flask,
    Response,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from db import (
    ALLOWED_DOC_EXT,
    ALLOWED_IMAGE_EXT,
    ALLOWED_MEDIA_EXT,
    ALLOWED_UPLOAD_EXT,
    UPLOAD_ROOT,
    VERIFICATION_LABELS,
    WORKFLOW_STATUSES,
    get_db,
    init_db,
    log_analytics,
    log_audit,
    log_editorial_review,
    utc_now,
)
from i18n import LANG_META, SUPPORTED_LANGS, get_strings, pick_localized
from seed import seed_database
from services import (
    ADMIN_ROLES,
    APPROVE_CASE_ROLES,
    DELETE_ROLES,
    PUBLISH_ROLES,
    SUPER_ADMIN_ONLY,
    VERIFICATION_BADGE_MAP,
    answer_heritage_question,
    current_user,
    get_article_localized,
    get_suggested_questions,
    login_required,
    role_required,
    search_archive,
    slugify,
)

app = Flask(__name__)
app.secret_key = os.environ.get("LYARI_SECRET_KEY", "lyari-heritage-dev-secret-key-change-in-prod")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16 MB upload cap

init_db()
seed_database()

GOV_AUTHORITIES = [
    "Sindh Culture, Tourism & Antiquities Department",
    "Auqaf Department",
    "Karachi Metropolitan Corporation",
    "Sindh Building Control Authority",
    "District Administration",
]


def get_lang() -> str:
    q_lang = request.args.get("lang")
    if q_lang in SUPPORTED_LANGS:
        session["lang"] = q_lang
    lang = session.get("lang", "en")
    return lang if lang in SUPPORTED_LANGS else "en"


def get_csrf_token() -> str:
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def verify_csrf() -> None:
    token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
    if not token or token != session.get("csrf_token"):
        abort(400, description="Invalid CSRF token.")


def save_uploaded_file(file_storage, subdir: str, allowed_exts: set) -> str:
    if not file_storage or not file_storage.filename:
        return ""
    filename = secure_filename(file_storage.filename)
    ext = Path(filename).suffix.lower()
    if ext not in allowed_exts:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(allowed_exts))}")
    unique_name = f"{uuid.uuid4().hex[:12]}_{filename}"
    target_dir = UPLOAD_ROOT / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    file_storage.save(str(target_dir / unique_name))
    return f"/uploads/{subdir}/{unique_name}"


def parse_optional_coords(lat_raw: str, lng_raw: str):
    lat_s = (lat_raw or "").strip()
    lng_s = (lng_raw or "").strip()
    if not lat_s or not lng_s:
        return None, None
    lat = float(lat_s)
    lng = float(lng_s)
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError("Coordinates out of geographic range.")
    return lat, lng


@app.context_processor
def inject_globals():
    lang = get_lang()
    user = current_user()
    conn = get_db()
    settings_rows = conn.execute("SELECT setting_key, setting_value FROM site_settings").fetchall()
    conn.close()
    site_settings = {r["setting_key"]: r["setting_value"] for r in settings_rows}
    return {
        "lang": lang,
        "lang_meta": LANG_META[lang],
        "all_langs": LANG_META,
        "t": get_strings(lang),
        "user": user,
        "is_admin": bool(user and user["role"] in ADMIN_ROLES),
        "can_publish": bool(user and user["role"] in PUBLISH_ROLES),
        "is_super_admin": bool(user and user["role"] in SUPER_ADMIN_ONLY),
        "csrf_token": get_csrf_token(),
        "pick_localized": pick_localized,
        "site_settings": site_settings,
        "ver_badges": VERIFICATION_BADGE_MAP,
        "workflow_statuses": WORKFLOW_STATUSES,
        "verification_labels": VERIFICATION_LABELS,
        "show_demo_creds": os.environ.get("LYARI_HIDE_DEMO_CREDS", "0") != "1",
    }


@app.route("/uploads/<subdir>/<path:filename>")
def serve_upload(subdir, filename):
    allowed_dirs = ("photos", "audio", "video", "documents", "contributions", "buildings", "roads", "comparisons", "cases")
    if subdir not in allowed_dirs:
        abort(404)
    if subdir in ("cases", "contributions"):
        # Protect confidential action-desk files; contributions allowed for admins or direct review
        if subdir == "cases":
            user = current_user()
            if not user or user["role"] not in ADMIN_ROLES:
                abort(403)
    return send_from_directory(str(UPLOAD_ROOT / subdir), filename)


@app.route("/set-lang/<lang_code>")
def set_lang(lang_code):
    if lang_code in SUPPORTED_LANGS:
        session["lang"] = lang_code
    next_url = request.referrer or url_for("home")
    return redirect(next_url)


# ---------------------------------------------------------------------------
# PUBLIC HERITAGE ROUTES
# ---------------------------------------------------------------------------

@app.route("/")
def home():
    lang = get_lang()
    conn = get_db()
    log_analytics(conn, "page_view", entity_type="home", lang_code=lang)
    conn.commit()

    sections_rows = conn.execute("SELECT * FROM site_sections ORDER BY sort_order ASC").fetchall()
    sections = {r["section_key"]: r for r in sections_rows}

    feat_rows = conn.execute("SELECT * FROM articles WHERE status='published' ORDER BY is_featured DESC, published_at DESC LIMIT 4").fetchall()
    featured_articles = []
    for r in feat_rows:
        loc = get_article_localized(conn, r, lang)
        cat = conn.execute("SELECT * FROM categories WHERE id=?", (r["category_id"],)).fetchone()
        loc["category_name"] = pick_localized(cat, "name", lang)[0] if cat else "Archive"
        featured_articles.append(loc)

    categories = conn.execute("SELECT * FROM categories ORDER BY sort_order ASC").fetchall()
    departments = conn.execute("SELECT * FROM departments ORDER BY sort_order ASC").fetchall()
    personalities = conn.execute("SELECT * FROM personalities WHERE status='published' ORDER BY is_featured DESC, id ASC LIMIT 4").fetchall()
    places = conn.execute("SELECT * FROM places WHERE status='published' ORDER BY is_featured DESC, id ASC").fetchall()
    photos = conn.execute("SELECT * FROM photos WHERE status='published' ORDER BY is_featured DESC, id ASC LIMIT 4").fetchall()
    interviews = conn.execute("SELECT * FROM interviews WHERE status='published' ORDER BY is_featured DESC, id ASC LIMIT 2").fetchall()
    events = conn.execute("SELECT * FROM events WHERE status='published' ORDER BY year ASC LIMIT 6").fetchall()
    latest_rows = conn.execute("SELECT * FROM articles WHERE status='published' ORDER BY created_at DESC LIMIT 4").fetchall()
    latest_articles = [get_article_localized(conn, r, lang) for r in latest_rows]
    comparisons = conn.execute("SELECT * FROM photo_comparisons WHERE status='published' ORDER BY id ASC LIMIT 2").fetchall()
    conn.close()

    map_places = [
        {
            "id": p["id"],
            "slug": p["slug"],
            "name": pick_localized(p, "name", lang)[0],
            "area": pick_localized(p, "area", lang)[0],
            "description": pick_localized(p, "description", lang)[0],
            "lat": p["latitude"],
            "lng": p["longitude"],
            "era": p["era"],
            "image": p["image_url"],
            "category": p["map_category"] if "map_category" in p.keys() else "cultural_place",
            "url": f"/places#{p['slug']}",
        }
        for p in places
    ]

    return render_template(
        "home.html",
        sections=sections,
        featured_articles=featured_articles,
        categories=categories,
        departments=departments,
        personalities=personalities,
        places=places[:4],
        map_places=map_places,
        photos=photos,
        interviews=interviews,
        events=events,
        latest_articles=latest_articles,
        comparisons=comparisons,
        suggested_questions=get_suggested_questions(lang),
        meta_title="LYARI HERITAGE – Digital Museum & Cultural Archive",
        meta_desc="Free multilingual digital museum preserving Lyari's history, heritage buildings, roads, football legacy, oral histories, and landmarks.",
    )


@app.route("/explore")
def explore_page():
    return redirect(url_for("search_page"))


@app.route("/about")
def about_page():
    conn = get_db()
    depts = conn.execute("SELECT * FROM departments ORDER BY sort_order ASC").fetchall()
    team_count = conn.execute("SELECT COUNT(*) FROM team_members WHERE is_active=1").fetchone()[0]
    conn.close()
    return render_template(
        "about.html",
        departments=depts,
        team_count=team_count,
        meta_title="About LYARI HERITAGE – Digital Museum",
        meta_desc="Founded by Mehir Ghar Lyari and administered by Orangzaib Baloch to preserve Lyari's history and cultural heritage.",
    )


@app.route("/team")
def team_page():
    conn = get_db()
    members = conn.execute("SELECT * FROM team_members WHERE is_active=1 ORDER BY sort_order ASC, id ASC").fetchall()
    conn.close()
    return render_template(
        "team.html",
        members=members,
        meta_title="Our Team & Governance – LYARI HERITAGE",
        meta_desc="Organizational structure, founder organization Mehir Ghar Lyari, Super Admin Orangzaib Baloch, and heritage research team.",
    )


# ---------------------------------------------------------------------------
# ALL 13 INDEPENDENT RESEARCH DEPARTMENTS
# ---------------------------------------------------------------------------

def _get_department_counts(conn) -> dict:
    return {
        "dept-01-lyari-history": conn.execute("SELECT COUNT(*) FROM articles WHERE status='published'").fetchone()[0]
        + conn.execute("SELECT COUNT(*) FROM events WHERE status='published'").fetchone()[0],
        "dept-02-heritage-buildings": conn.execute("SELECT COUNT(*) FROM heritage_buildings WHERE status='published'").fetchone()[0],
        "dept-03-historical-roads": conn.execute("SELECT COUNT(*) FROM historical_roads WHERE status='published'").fetchone()[0],
        "dept-04-football-sports": conn.execute("SELECT COUNT(*) FROM football_profiles WHERE status='published'").fetchone()[0],
        "dept-05-political-research": conn.execute("SELECT COUNT(*) FROM political_records WHERE status='published'").fetchone()[0],
        "dept-06-culture": conn.execute("SELECT COUNT(*) FROM articles WHERE status='published' AND department_slug='dept-06-culture'").fetchone()[0]
        + conn.execute("SELECT COUNT(*) FROM photos WHERE status='published'").fetchone()[0],
        "dept-07-writers-poets-artists": conn.execute("SELECT COUNT(*) FROM personalities WHERE status='published'").fetchone()[0]
        + conn.execute("SELECT COUNT(*) FROM articles WHERE status='published' AND department_slug='dept-07-writers-poets-artists'").fetchone()[0],
        "dept-08-community-problems": conn.execute("SELECT COUNT(*) FROM community_problems WHERE status='published'").fetchone()[0],
        "dept-09-old-vs-modern": conn.execute("SELECT COUNT(*) FROM photo_comparisons WHERE status='published'").fetchone()[0],
        "dept-10-oral-history": conn.execute("SELECT COUNT(*) FROM interviews WHERE status='published'").fetchone()[0],
        "dept-11-research-library": conn.execute("SELECT COUNT(*) FROM documents WHERE status='published'").fetchone()[0],
        "dept-12-heritage-map": conn.execute("SELECT COUNT(*) FROM places WHERE status='published'").fetchone()[0],
        "dept-13-government-protection": conn.execute("SELECT COUNT(*) FROM protection_cases").fetchone()[0],
    }


@app.route("/departments")
def departments_page():
    conn = get_db()
    depts = conn.execute("SELECT * FROM departments ORDER BY sort_order ASC").fetchall()
    counts = _get_department_counts(conn)
    team = conn.execute("SELECT * FROM team_members WHERE is_active=1 ORDER BY sort_order ASC").fetchall()
    conn.close()
    return render_template(
        "departments.html",
        departments=depts,
        dept_counts=counts,
        team_members=team,
        meta_title="13 Research Departments – LYARI HERITAGE",
        meta_desc="Explore all 13 independent heritage research, preservation, and civic documentation departments of Lyari Heritage.",
    )


@app.route("/departments/<dept_slug>")
def department_detail(dept_slug):
    lang = get_lang()
    q = request.args.get("q", "").strip().lower()
    ver_filter = request.args.get("verification", "all").strip()

    conn = get_db()
    dept = conn.execute("SELECT * FROM departments WHERE slug = ?", (dept_slug,)).fetchone()
    if not dept:
        conn.close()
        abort(404)

    user = current_user()
    if dept_slug == "dept-13-government-protection" and not (user and user["role"] in ADMIN_ROLES):
        conn.close()
        return redirect(url_for("login", next=request.path))

    assigned_team = conn.execute(
        "SELECT * FROM team_members WHERE is_active=1 AND (assigned_departments LIKE ? OR assigned_departments LIKE '%All 13%') ORDER BY sort_order ASC",
        (f"%{dept['code'][-2:]}%",),
    ).fetchall()

    records = {}
    if dept_slug == "dept-01-lyari-history":
        rows = conn.execute("SELECT * FROM articles WHERE status='published' ORDER BY is_featured DESC, id ASC").fetchall()
        records["articles"] = [get_article_localized(conn, r, lang) for r in rows]
        records["events"] = conn.execute("SELECT * FROM events WHERE status='published' ORDER BY year ASC").fetchall()
        records["personalities"] = conn.execute("SELECT * FROM personalities WHERE status='published' ORDER BY id ASC").fetchall()
    elif dept_slug == "dept-02-heritage-buildings":
        rows = conn.execute("SELECT * FROM heritage_buildings WHERE status='published' ORDER BY id DESC").fetchall()
        records["buildings"] = [r for r in rows if (not q or q in (r["name_en"] + r["location_text"] + r["description_en"]).lower()) and (ver_filter == "all" or r["verification_label"] == ver_filter)]
    elif dept_slug == "dept-03-historical-roads":
        rows = conn.execute("SELECT * FROM historical_roads WHERE status='published' ORDER BY id DESC").fetchall()
        records["roads"] = [r for r in rows if (not q or q in (r["current_name_en"] + r["old_names"] + r["naming_history_en"]).lower()) and (ver_filter == "all" or r["verification_label"] == ver_filter)]
    elif dept_slug == "dept-04-football-sports":
        rows = conn.execute("SELECT * FROM football_profiles WHERE status='published' ORDER BY id DESC").fetchall()
        records["sports"] = [r for r in rows if (not q or q in (r["name_en"] + r["sport_type"] + r["club_or_ground"] + r["achievements_en"]).lower()) and (ver_filter == "all" or r["verification_label"] == ver_filter)]
    elif dept_slug == "dept-05-political-research":
        rows = conn.execute("SELECT * FROM political_records WHERE status='published' ORDER BY id DESC").fetchall()
        records["political"] = [r for r in rows if (not q or q in (r["title_en"] + r["documented_facts_en"] + r["era"]).lower()) and (ver_filter == "all" or r["verification_label"] == ver_filter)]
    elif dept_slug == "dept-06-culture":
        rows = conn.execute("SELECT * FROM articles WHERE status='published' AND department_slug='dept-06-culture'").fetchall()
        records["articles"] = [get_article_localized(conn, r, lang) for r in rows]
        records["photos"] = conn.execute("SELECT * FROM photos WHERE status='published' ORDER BY id DESC").fetchall()
    elif dept_slug == "dept-07-writers-poets-artists":
        records["personalities"] = conn.execute("SELECT * FROM personalities WHERE status='published' ORDER BY id ASC").fetchall()
        rows = conn.execute("SELECT * FROM articles WHERE status='published' AND department_slug='dept-07-writers-poets-artists'").fetchall()
        records["articles"] = [get_article_localized(conn, r, lang) for r in rows]
        records["documents"] = conn.execute("SELECT * FROM documents WHERE status='published' AND doc_type='poetry'").fetchall()
    elif dept_slug == "dept-08-community-problems":
        rows = conn.execute("SELECT * FROM community_problems WHERE status='published' ORDER BY id DESC").fetchall()
        records["problems"] = [r for r in rows if (not q or q in (r["title_en"] + r["location_text"] + r["description_en"]).lower()) and (ver_filter == "all" or r["verification_label"] == ver_filter)]
    elif dept_slug == "dept-09-old-vs-modern":
        records["comparisons"] = conn.execute("SELECT * FROM photo_comparisons WHERE status='published' ORDER BY id DESC").fetchall()
    elif dept_slug == "dept-10-oral-history":
        records["interviews"] = conn.execute("SELECT * FROM interviews WHERE status='published' ORDER BY id DESC").fetchall()
    elif dept_slug == "dept-11-research-library":
        records["documents"] = conn.execute("SELECT * FROM documents WHERE status='published' ORDER BY id DESC").fetchall()
        records["references"] = conn.execute("SELECT * FROM archive_references ORDER BY id DESC LIMIT 20").fetchall()
    elif dept_slug == "dept-12-heritage-map":
        places = conn.execute("SELECT * FROM places WHERE status='published' ORDER BY id ASC").fetchall()
        records["places"] = places
    elif dept_slug == "dept-13-government-protection":
        records["cases"] = conn.execute("SELECT * FROM protection_cases ORDER BY id DESC").fetchall()

    conn.close()
    return render_template(
        "department_detail.html",
        dept=dept,
        assigned_team=assigned_team,
        records=records,
        q=q,
        ver_filter=ver_filter,
        meta_title=f"{dept['code']}: {pick_localized(dept, 'name', lang)[0]} – LYARI HERITAGE",
        meta_desc=pick_localized(dept, "description", lang)[0],
    )


@app.route("/old-vs-modern")
def old_vs_modern_page():
    lang = get_lang()
    conn = get_db()
    comparisons = conn.execute("SELECT * FROM photo_comparisons WHERE status='published' ORDER BY id DESC").fetchall()
    conn.close()
    return render_template(
        "old_vs_modern.html",
        comparisons=comparisons,
        meta_title="Old Lyari vs Modern Lyari – LYARI HERITAGE",
        meta_desc="Interactive before-and-after historical photograph comparisons across Lyari's streets, chowks, and landmarks.",
    )


@app.route("/history")
def history_page():
    lang = get_lang()
    cat_slug = request.args.get("category", "")
    conn = get_db()
    categories = conn.execute("SELECT * FROM categories ORDER BY sort_order ASC").fetchall()
    sql = "SELECT a.*, c.slug AS cat_slug FROM articles a LEFT JOIN categories c ON a.category_id = c.id WHERE a.status='published'"
    params = []
    if cat_slug:
        sql += " AND c.slug = ?"
        params.append(cat_slug)
    sql += " ORDER BY a.is_featured DESC, a.published_at DESC"
    rows = conn.execute(sql, params).fetchall()
    articles = []
    for r in rows:
        loc = get_article_localized(conn, r, lang)
        cat = conn.execute("SELECT * FROM categories WHERE id=?", (r["category_id"],)).fetchone()
        loc["category_name"] = pick_localized(cat, "name", lang)[0] if cat else "History"
        articles.append(loc)
    conn.close()
    return render_template(
        "history.html",
        articles=articles,
        categories=categories,
        active_cat=cat_slug,
        meta_title="History of Lyari – LYARI HERITAGE",
        meta_desc="Explore documented history, settlements, and historical eras of Lyari, Karachi.",
    )


@app.route("/articles/<slug>")
def article_detail(slug):
    lang = get_lang()
    conn = get_db()
    row = conn.execute("SELECT * FROM articles WHERE slug = ?", (slug,)).fetchone()
    if not row:
        conn.close()
        abort(404)
    user = current_user()
    if row["status"] != "published" and not (user and user["role"] in ADMIN_ROLES):
        conn.close()
        abort(404)

    conn.execute("UPDATE articles SET views_count = views_count + 1 WHERE id = ?", (row["id"],))
    log_analytics(conn, "article_view", entity_type="article", entity_id=row["id"], lang_code=lang)
    conn.commit()

    article = get_article_localized(conn, row, lang)
    cat = conn.execute("SELECT * FROM categories WHERE id=?", (row["category_id"],)).fetchone()
    article["category_name"] = pick_localized(cat, "name", lang)[0] if cat else "Archive"

    refs = conn.execute(
        "SELECT * FROM archive_references WHERE entity_type='article' AND entity_id=? ORDER BY id ASC",
        (row["id"],),
    ).fetchall()
    reviews = conn.execute(
        "SELECT * FROM editorial_reviews WHERE entity_type='article' AND entity_id=? ORDER BY id DESC LIMIT 10",
        (row["id"],),
    ).fetchall()
    rel_rows = conn.execute(
        """
        SELECT a.* FROM articles a
        JOIN article_relations ar ON a.id = ar.related_article_id
        WHERE ar.article_id = ? AND a.status = 'published'
        """,
        (row["id"],),
    ).fetchall()
    related = [get_article_localized(conn, r, lang) for r in rel_rows]

    is_bookmarked = False
    if user:
        bm = conn.execute(
            "SELECT id FROM bookmarks WHERE user_id=? AND entity_type='article' AND entity_id=?",
            (user["id"], row["id"]),
        ).fetchone()
        is_bookmarked = bool(bm)
    conn.close()

    return render_template(
        "article_detail.html",
        article=article,
        references=refs,
        reviews=reviews,
        related=related,
        is_bookmarked=is_bookmarked,
        meta_title=f"{article['title']} – LYARI HERITAGE",
        meta_desc=article["summary"][:160],
    )


@app.route("/personalities")
def personalities_page():
    conn = get_db()
    items = conn.execute("SELECT * FROM personalities WHERE status='published' ORDER BY is_featured DESC, id ASC").fetchall()
    bookmarked_ids = set()
    user = current_user()
    if user:
        bookmarked_ids = {
            r["entity_id"]
            for r in conn.execute("SELECT entity_id FROM bookmarks WHERE user_id=? AND entity_type='personality'", (user["id"],)).fetchall()
        }
    conn.close()
    return render_template(
        "personalities.html",
        personalities=items,
        bookmarked_ids=bookmarked_ids,
        meta_title="Personalities of Lyari – LYARI HERITAGE",
        meta_desc="Poets, writers, musicians, footballers, boxers, educators, and social workers of Lyari.",
    )


@app.route("/culture")
def culture_page():
    lang = get_lang()
    conn = get_db()
    rows = conn.execute(
        """
        SELECT a.* FROM articles a
        JOIN categories c ON a.category_id = c.id
        WHERE a.status='published' AND c.slug IN ('culture-traditions', 'sports-legacy', 'literature-press')
        ORDER BY a.is_featured DESC
        """
    ).fetchall()
    articles = [get_article_localized(conn, r, lang) for r in rows]
    interviews = conn.execute("SELECT * FROM interviews WHERE status='published' ORDER BY id ASC").fetchall()
    conn.close()
    return render_template(
        "culture.html",
        articles=articles,
        interviews=interviews,
        meta_title="Culture & Traditions of Lyari – LYARI HERITAGE",
        meta_desc="Balochi culture, music, Lewa & Chaap dance, crafts, cuisine, and communal traditions.",
    )


@app.route("/places")
def places_page():
    conn = get_db()
    places = conn.execute("SELECT * FROM places WHERE status='published' ORDER BY is_featured DESC, id ASC").fetchall()
    conn.close()
    return render_template(
        "places.html",
        places=places,
        meta_title="Historical Places of Lyari – LYARI HERITAGE",
        meta_desc="Explore Baloch Chowk, Chakiwara, Denso Road, Baghdadi, Kalakot, and documented heritage landmarks.",
    )


@app.route("/photos")
def photos_page():
    conn = get_db()
    photos = conn.execute("SELECT * FROM photos WHERE status='published' ORDER BY is_featured DESC, id ASC").fetchall()
    conn.close()
    return render_template(
        "photos.html",
        photos=photos,
        meta_title="Digital Photo Archive – LYARI HERITAGE",
        meta_desc="Historical photographs, captions, locations, photographers, and archival context of Lyari.",
    )


@app.route("/oral-history")
def oral_history_page():
    conn = get_db()
    interviews = conn.execute("SELECT * FROM interviews WHERE status='published' ORDER BY is_featured DESC, id ASC").fetchall()
    conn.close()
    return render_template(
        "oral_history.html",
        interviews=interviews,
        meta_title="Oral History & Interviews – LYARI HERITAGE",
        meta_desc="Recorded interviews, multilingual transcripts, consent records, and elders' memories of Lyari.",
    )


@app.route("/literature")
@app.route("/research-library")
def literature_page():
    doc_type = request.args.get("type", "all")
    conn = get_db()
    if doc_type != "all":
        docs = conn.execute("SELECT * FROM documents WHERE status='published' AND doc_type=? ORDER BY id ASC", (doc_type,)).fetchall()
    else:
        docs = conn.execute("SELECT * FROM documents WHERE status='published' ORDER BY id ASC").fetchall()
    refs = conn.execute("SELECT * FROM archive_references ORDER BY id DESC LIMIT 20").fetchall()
    conn.close()
    return render_template(
        "literature.html",
        documents=docs,
        references=refs,
        active_type=doc_type,
        meta_title="Literature & Research Library – LYARI HERITAGE",
        meta_desc="Books, poetry, newspapers, citations, and public heritage research documents.",
    )


@app.route("/timeline")
def timeline_page():
    conn = get_db()
    events = conn.execute(
        """
        SELECT e.*, p.name_en AS place_en, p.name_ur AS place_ur, p.name_bal AS place_bal, a.slug AS article_slug
        FROM events e
        LEFT JOIN places p ON e.place_id = p.id
        LEFT JOIN articles a ON e.article_id = a.id
        WHERE e.status='published'
        ORDER BY e.year ASC
        """
    ).fetchall()
    conn.close()
    return render_template(
        "timeline.html",
        events=events,
        meta_title="Historical Timeline – LYARI HERITAGE",
        meta_desc="Chronological timeline of Lyari's documented heritage events.",
    )


@app.route("/map")
def map_page():
    lang = get_lang()
    cat_filter = request.args.get("category", "all").strip()
    conn = get_db()
    map_markers = []

    for p in conn.execute("SELECT * FROM places WHERE status='published' AND latitude IS NOT NULL AND longitude IS NOT NULL ORDER BY id ASC").fetchall():
        mcat = p["map_category"] if "map_category" in p.keys() and p["map_category"] else "cultural_place"
        map_markers.append({
            "id": p["id"],
            "slug": p["slug"],
            "name": pick_localized(p, "name", lang)[0],
            "area": pick_localized(p, "area", lang)[0],
            "description": pick_localized(p, "description", lang)[0],
            "lat": p["latitude"],
            "lng": p["longitude"],
            "era": p["era"],
            "image": p["image_url"],
            "category": mcat,
            "url": f"/places#{p['slug']}",
        })

    for b in conn.execute("SELECT * FROM heritage_buildings WHERE status='published' AND latitude IS NOT NULL AND longitude IS NOT NULL").fetchall():
        map_markers.append({
            "id": b["id"],
            "slug": b["slug"],
            "name": pick_localized(b, "name", lang)[0],
            "area": b["location_text"],
            "description": pick_localized(b, "description", lang)[0],
            "lat": b["latitude"],
            "lng": b["longitude"],
            "era": f"{b['architectural_era']} • Risk: {b['risk_level']}",
            "image": b["image_url"],
            "category": "building",
            "url": f"/departments/dept-02-heritage-buildings#{b['slug']}",
        })

    for rd in conn.execute("SELECT * FROM historical_roads WHERE status='published' AND latitude IS NOT NULL AND longitude IS NOT NULL").fetchall():
        map_markers.append({
            "id": rd["id"],
            "slug": rd["slug"],
            "name": pick_localized(rd, "current_name", lang)[0],
            "area": rd["area_text"],
            "description": f"Old names: {rd['old_names']} — {pick_localized(rd, 'naming_history', lang)[0]}",
            "lat": rd["latitude"],
            "lng": rd["longitude"],
            "era": rd["era"],
            "image": rd["image_url"],
            "category": rd["record_kind"],
            "url": f"/departments/dept-03-historical-roads#{rd['slug']}",
        })

    for sp in conn.execute("SELECT * FROM football_profiles WHERE status='published' AND latitude IS NOT NULL AND longitude IS NOT NULL").fetchall():
        map_markers.append({
            "id": sp["id"],
            "slug": sp["slug"],
            "name": pick_localized(sp, "name", lang)[0],
            "area": sp["club_or_ground"],
            "description": pick_localized(sp, "achievements", lang)[0],
            "lat": sp["latitude"],
            "lng": sp["longitude"],
            "era": sp["era"],
            "image": sp["image_url"],
            "category": "football_ground",
            "url": f"/departments/dept-04-football-sports#{sp['slug']}",
        })

    for pr in conn.execute("SELECT * FROM community_problems WHERE status='published' AND latitude IS NOT NULL AND longitude IS NOT NULL").fetchall():
        map_markers.append({
            "id": pr["id"],
            "slug": pr["slug"],
            "name": pick_localized(pr, "title", lang)[0],
            "area": pr["location_text"],
            "description": pick_localized(pr, "description", lang)[0],
            "lat": pr["latitude"],
            "lng": pr["longitude"],
            "era": pr["follow_up_status"],
            "image": pr["evidence_url"],
            "category": "community_problem",
            "url": f"/departments/dept-08-community-problems#{pr['slug']}",
        })

    conn.close()
    if cat_filter != "all":
        filtered_markers = [m for m in map_markers if m["category"] == cat_filter]
    else:
        filtered_markers = map_markers

    return render_template(
        "map.html",
        map_places=filtered_markers,
        all_markers_count=len(map_markers),
        cat_filter=cat_filter,
        meta_title="Interactive Heritage Map – LYARI HERITAGE",
        meta_desc="Interactive map of documented historical buildings, roads, chowks, football grounds, cultural places, and civic issues in Lyari.",
    )


@app.route("/search")
def search_page():
    lang = get_lang()
    q = request.args.get("q", "").strip()
    cat = request.args.get("category", "").strip()
    ctype = request.args.get("type", "all").strip()
    loc = request.args.get("location", "").strip()
    yr = request.args.get("year", "").strip()
    lfilter = request.args.get("lang_filter", "all").strip()

    conn = get_db()
    categories = conn.execute("SELECT * FROM categories ORDER BY sort_order ASC").fetchall()
    if q or cat or loc or yr or ctype != "all" or lfilter != "all":
        log_analytics(conn, "search", query_text=q or f"filter:{ctype}/{cat}/{yr}", lang_code=lang)
        conn.commit()
    conn.close()

    results = search_archive(
        query=q,
        category_slug=cat,
        content_type=ctype,
        location_q=loc,
        year_q=yr,
        lang_filter=lfilter,
        ui_lang=lang,
    )
    return render_template(
        "search.html",
        results=results,
        categories=categories,
        q=q,
        cat=cat,
        ctype=ctype,
        loc=loc,
        yr=yr,
        lfilter=lfilter,
        meta_title="Explore & Advanced Search – LYARI HERITAGE",
        meta_desc="Search Lyari Heritage across all departments by keyword, category, place, year, language, and record type.",
    )


@app.route("/assistant")
def assistant_page():
    lang = get_lang()
    q = request.args.get("q", "").strip()
    response_data = None
    if q:
        conn = get_db()
        log_analytics(conn, "ai_query", query_text=q, lang_code=lang)
        conn.commit()
        conn.close()
        response_data = answer_heritage_question(q, lang)
    return render_template(
        "assistant.html",
        question=q,
        response_data=response_data,
        suggested_questions=get_suggested_questions(lang),
        llm_configured=bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("OPENAI_API_KEY")),
        meta_title="AI Heritage Research Assistant – LYARI HERITAGE",
        meta_desc="Ask questions in English, Urdu, or Balochi grounded strictly in published archive records.",
    )


@app.route("/api/assistant", methods=["POST"])
def api_assistant():
    verify_csrf()
    data = request.get_json(silent=True) or {}
    q = (data.get("question") or "").strip()
    lang = data.get("lang") if data.get("lang") in SUPPORTED_LANGS else get_lang()
    conn = get_db()
    log_analytics(conn, "ai_query", query_text=q, lang_code=lang)
    conn.commit()
    conn.close()
    return jsonify(answer_heritage_question(q, lang))


# ---------------------------------------------------------------------------
# PUBLIC CONTRIBUTION & TRACKING
# ---------------------------------------------------------------------------

VALID_CONTRIB_TYPES = (
    "photo", "memory", "document", "correction", "research",
    "story", "building", "road_chowk", "football", "culture",
    "writers_artists", "community_problem", "solution",
)


@app.route("/contribute", methods=["GET", "POST"])
def contribute_page():
    if request.method == "POST":
        verify_csrf()
        ctype = request.form.get("contribution_type", "memory")
        if ctype not in VALID_CONTRIB_TYPES:
            ctype = "memory"
        dept_slug = (request.form.get("department_slug") or "dept-01-lyari-history").strip()
        title = (request.form.get("title") or "").strip()
        description = (request.form.get("description") or "").strip()
        name = (request.form.get("contributor_name") or "").strip() or "Anonymous Contributor"
        email = (request.form.get("contributor_email") or "").strip()
        location_text = (request.form.get("location_text") or "").strip()
        approx_date = (request.form.get("approximate_date") or "").strip()
        source_info = (request.form.get("source_info") or "").strip()
        consent = 1 if request.form.get("consent_given") == "on" else 0
        copyright_ok = 1 if request.form.get("copyright_declared") == "on" else 0

        if not title or not description or not consent or not copyright_ok:
            flash("Please provide a title, description, informed consent, and copyright declaration.", "error")
            return redirect(url_for("contribute_page"))

        file_path = ""
        up_file = request.files.get("attachment")
        if up_file and up_file.filename:
            try:
                file_path = save_uploaded_file(up_file, "contributions", ALLOWED_UPLOAD_EXT)
            except ValueError as exc:
                flash(str(exc), "error")
                return redirect(url_for("contribute_page"))

        tracking_code = f"LH-CON-{uuid.uuid4().hex[:6].upper()}"
        conn = get_db()
        conn.execute(
            """
            INSERT INTO contributions (tracking_code, contributor_name, contributor_email, department_slug, contribution_type, title, description, location_text, approximate_date, source_info, file_path, consent_given, copyright_declared, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (tracking_code, name, email, dept_slug, ctype, title, description, location_text, approx_date, source_info, file_path, consent, copyright_ok, utc_now()),
        )
        conn.commit()
        conn.close()
        flash(f"Thank you! Your contribution is 'Pending Review' and stays private until editorial approval. Tracking Code: {tracking_code}", "success")
        return redirect(url_for("contribute_track_page", code=tracking_code))

    conn = get_db()
    depts = conn.execute("SELECT slug, code, name_en FROM departments ORDER BY sort_order ASC").fetchall()
    conn.close()
    return render_template(
        "contribute.html",
        departments=depts,
        meta_title="Contribute to the Archive – LYARI HERITAGE",
        meta_desc="Submit historical stories, photographs, documents, building surveys, road history, or community solutions for editorial review.",
    )


@app.route("/contribute/track")
def contribute_track_page():
    code = (request.args.get("code") or "").strip().upper()
    record = None
    if code:
        conn = get_db()
        record = conn.execute(
            "SELECT tracking_code, contribution_type, department_slug, title, status, reviewer_notes, created_at, reviewed_at FROM contributions WHERE tracking_code = ?",
            (code,),
        ).fetchone()
        conn.close()
    return render_template(
        "contribute_track.html",
        code=code,
        record=record,
        meta_title="Track Contribution Status – LYARI HERITAGE",
    )


# ---------------------------------------------------------------------------
# AUTHENTICATION & BOOKMARKS
# ---------------------------------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        verify_csrf()
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username = ? AND is_active = 1", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            log_audit(conn, user["id"], user["username"], "login", "user", user["id"], f"Role: {user['role']}")
            conn.commit()
            conn.close()
            next_url = request.args.get("next") or request.form.get("next") or (url_for("admin_dashboard") if user["role"] in ADMIN_ROLES else url_for("home"))
            return redirect(next_url)
        conn.close()
        flash("Invalid username or password.", "error")
    return render_template("login.html", next_url=request.args.get("next", ""), meta_title="Team & Admin Login – LYARI HERITAGE")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        verify_csrf()
        username = slugify(request.form.get("username") or "").replace("-", "_")
        email = (request.form.get("email") or "").strip().lower()
        full_name = (request.form.get("full_name") or "").strip()
        password = request.form.get("password") or ""
        if not username or not email or not full_name or len(password) < 6:
            flash("All fields are required and password must be at least 6 characters.", "error")
            return redirect(url_for("register"))
        conn = get_db()
        exists = conn.execute("SELECT id FROM users WHERE username=? OR email=?", (username, email)).fetchone()
        if exists:
            conn.close()
            flash("Username or email is already registered.", "error")
            return redirect(url_for("register"))
        conn.execute(
            """
            INSERT INTO users (username, email, password_hash, role, full_name, bio, assigned_departments, is_active, created_at)
            VALUES (?, ?, ?, 'contributor', ?, '', '', 1, ?)
            """,
            (username, email, generate_password_hash(password), full_name, utc_now()),
        )
        new_user = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
        session["user_id"] = new_user["id"]
        conn.commit()
        conn.close()
        flash("Researcher account created! You can now bookmark records across the archive.", "success")
        return redirect(url_for("home"))
    return render_template("register.html", meta_title="Create Researcher Account – LYARI HERITAGE")


@app.route("/logout", methods=["POST"])
def logout():
    verify_csrf()
    session.pop("user_id", None)
    return redirect(url_for("home"))


@app.route("/bookmarks")
@login_required
def bookmarks_page():
    lang = get_lang()
    user = current_user()
    conn = get_db()
    rows = conn.execute("SELECT * FROM bookmarks WHERE user_id=? ORDER BY created_at DESC", (user["id"],)).fetchall()
    saved_items = []
    for bm in rows:
        etype, eid = bm["entity_type"], bm["entity_id"]
        if etype == "article":
            r = conn.execute("SELECT * FROM articles WHERE id=?", (eid,)).fetchone()
            if r:
                loc = get_article_localized(conn, r, lang)
                saved_items.append({"type": "Article", "entity_type": "article", "entity_id": eid, "title": loc["title"], "url": f"/articles/{r['slug']}"})
        elif etype == "personality":
            r = conn.execute("SELECT * FROM personalities WHERE id=?", (eid,)).fetchone()
            if r:
                saved_items.append({"type": "Personality", "entity_type": "personality", "entity_id": eid, "title": pick_localized(r, "name", lang)[0], "url": f"/personalities#{r['slug']}"})
        elif etype == "place":
            r = conn.execute("SELECT * FROM places WHERE id=?", (eid,)).fetchone()
            if r:
                saved_items.append({"type": "Place", "entity_type": "place", "entity_id": eid, "title": pick_localized(r, "name", lang)[0], "url": f"/places#{r['slug']}"})
    conn.close()
    return render_template("bookmarks.html", saved_items=saved_items, meta_title="My Bookmarks – LYARI HERITAGE")


@app.route("/api/bookmarks", methods=["POST"])
def toggle_bookmark():
    verify_csrf()
    user = current_user()
    if not user:
        return jsonify({"error": "Authentication required"}), 401
    data = request.get_json(silent=True) or {}
    etype = data.get("entity_type")
    eid = int(data.get("entity_id") or 0)
    if etype not in ("article", "personality", "place", "photo", "interview", "document", "building", "road", "sports") or eid <= 0:
        return jsonify({"error": "Invalid bookmark target"}), 400
    conn = get_db()
    existing = conn.execute(
        "SELECT id FROM bookmarks WHERE user_id=? AND entity_type=? AND entity_id=?",
        (user["id"], etype, eid),
    ).fetchone()
    if existing:
        conn.execute("DELETE FROM bookmarks WHERE id=?", (existing["id"],))
        bookmarked = False
    else:
        conn.execute(
            "INSERT INTO bookmarks (user_id, entity_type, entity_id, created_at) VALUES (?, ?, ?, ?)",
            (user["id"], etype, eid, utc_now()),
        )
        bookmarked = True
    conn.commit()
    conn.close()
    return jsonify({"bookmarked": bookmarked})


# ---------------------------------------------------------------------------
# GOVERNANCE, POLICIES & SEO
# ---------------------------------------------------------------------------

@app.route("/policies/<policy_name>")
def policy_page(policy_name):
    valid = ("privacy", "terms", "copyright", "correction")
    if policy_name not in valid:
        abort(404)
    return render_template("policy.html", policy_name=policy_name, meta_title=f"{policy_name.title()} Policy – LYARI HERITAGE")


@app.route("/sitemap.xml")
def sitemap_xml():
    base = request.url_root.rstrip("/")
    conn = get_db()
    articles = conn.execute("SELECT slug, updated_at FROM articles WHERE status='published'").fetchall()
    depts = conn.execute("SELECT slug FROM departments WHERE is_public=1").fetchall()
    conn.close()
    static_paths = [
        "/", "/departments", "/history", "/personalities", "/culture", "/places",
        "/photos", "/oral-history", "/literature", "/timeline", "/map",
        "/old-vs-modern", "/team", "/about", "/search", "/assistant", "/contribute",
    ]
    urls = [f"<url><loc>{base}{p}</loc></url>" for p in static_paths]
    for d in depts:
        urls.append(f"<url><loc>{base}/departments/{d['slug']}</loc></url>")
    for a in articles:
        urls.append(f"<url><loc>{base}/articles/{a['slug']}</loc><lastmod>{a['updated_at'][:10]}</lastmod></url>")
    xml = '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(urls) + "</urlset>"
    return Response(xml, mimetype="application/xml")


@app.route("/robots.txt")
def robots_txt():
    base = request.url_root.rstrip("/")
    content = f"User-agent: *\nDisallow: /admin\nDisallow: /action-desk\nDisallow: /api/\nSitemap: {base}/sitemap.xml\n"
    return Response(content, mimetype="text/plain")


# ---------------------------------------------------------------------------
# GOVERNMENT HERITAGE PROTECTION & ACTION DESK (DEPT 13 — CONFIDENTIAL)
# ---------------------------------------------------------------------------

@app.route("/action-desk")
@role_required(*ADMIN_ROLES)
def action_desk_page():
    conn = get_db()
    cases = conn.execute(
        """
        SELECT pc.*, hb.name_en AS building_name
        FROM protection_cases pc
        LEFT JOIN heritage_buildings hb ON pc.building_id = hb.id
        ORDER BY pc.id DESC
        """
    ).fetchall()
    buildings = conn.execute("SELECT id, name_en, location_text, risk_level FROM heritage_buildings ORDER BY id DESC").fetchall()
    conn.close()
    user = current_user()
    return render_template(
        "action_desk.html",
        cases=cases,
        buildings=buildings,
        authorities=GOV_AUTHORITIES,
        can_approve_case=(user["role"] in APPROVE_CASE_ROLES),
        meta_title="Dept 13: Government Heritage Protection & Action Desk – LYARI HERITAGE",
    )


@app.route("/admin/protection-cases/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_protection_case():
    verify_csrf()
    user = current_user()
    title = (request.form.get("title") or "").strip()
    authority = (request.form.get("target_authority") or "").strip()
    if not title or authority not in GOV_AUTHORITIES:
        flash("Case title and a valid government authority are required.", "error")
        return redirect(url_for("action_desk_page"))

    risk_level = request.form.get("risk_level", "high")
    if risk_level not in ("low", "medium", "high", "critical"):
        risk_level = "high"

    resp_status = request.form.get("response_status", "drafting")
    valid_resp = ("drafting", "awaiting_approval", "submitted", "inspection_scheduled", "response_received", "closed")
    if resp_status not in valid_resp:
        resp_status = "drafting"
    if resp_status in ("submitted", "inspection_scheduled", "response_received", "closed") and user["role"] not in APPROVE_CASE_ROLES:
        abort(403)

    evidence_url = (request.form.get("evidence_url") or "").strip()
    up_ev = request.files.get("evidence_file")
    if up_ev and up_ev.filename:
        try:
            evidence_url = save_uploaded_file(up_ev, "cases", ALLOWED_UPLOAD_EXT)
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("action_desk_page"))

    now = utc_now()
    case_code = (request.form.get("case_code") or "").strip() or f"LH-PROT-2026-{uuid.uuid4().hex[:4].upper()}"
    building_id = request.form.get("building_id") or None
    approved_by = user["id"] if (resp_status in ("submitted", "inspection_scheduled", "response_received", "closed") and user["role"] in APPROVE_CASE_ROLES) else None

    conn = get_db()
    cur = conn.execute(
        """
        INSERT INTO protection_cases (
            case_code, title, building_id, target_authority, risk_level,
            significance_summary, condition_summary, application_draft,
            official_reference_no, submission_date, inspection_report,
            response_status, follow_up_history, evidence_url,
            created_by, approved_by, is_confidential, is_demo, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
        """,
        (
            case_code, title, building_id, authority, risk_level,
            request.form.get("significance_summary", ""),
            request.form.get("condition_summary", ""),
            request.form.get("application_draft", ""),
            request.form.get("official_reference_no", ""),
            request.form.get("submission_date", ""),
            request.form.get("inspection_report", ""),
            resp_status,
            request.form.get("follow_up_history", f"[{now}] Created by {user['full_name']}"),
            evidence_url,
            user["id"],
            approved_by,
            1 if request.form.get("is_demo") == "on" else 0,
            now,
            now,
        ),
    )
    log_audit(conn, user["id"], user["username"], "create_protection_case", "protection_case", cur.lastrowid, f"{case_code}: {authority}")
    conn.commit()
    conn.close()
    flash(f"Protection case {case_code} saved.", "success")
    return redirect(url_for("action_desk_page"))


@app.route("/admin/protection-cases/<int:cid>/pdf")
@role_required(*ADMIN_ROLES)
def action_desk_case_pdf_view(cid):
    conn = get_db()
    case = conn.execute(
        """
        SELECT pc.*, hb.name_en AS building_name, hb.location_text AS building_location
        FROM protection_cases pc
        LEFT JOIN heritage_buildings hb ON pc.building_id = hb.id
        WHERE pc.id = ?
        """,
        (cid,),
    ).fetchone()
    conn.close()
    if not case:
        abort(404)
    return render_template("action_desk_dossier.html", case=case, meta_title=f"Dossier {case['case_code']} – LYARI HERITAGE")


# ---------------------------------------------------------------------------
# SECURE ROLE-BASED ADMIN CMS DASHBOARD (SUPER ADMIN & TEAM)
# ---------------------------------------------------------------------------

@app.route("/admin")
@role_required(*ADMIN_ROLES)
def admin_dashboard():
    conn = get_db()
    stats = {
        "articles": conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0],
        "published_articles": conn.execute("SELECT COUNT(*) FROM articles WHERE status='published'").fetchone()[0],
        "departments": conn.execute("SELECT COUNT(*) FROM departments").fetchone()[0],
        "team_members": conn.execute("SELECT COUNT(*) FROM team_members WHERE is_active=1").fetchone()[0],
        "buildings": conn.execute("SELECT COUNT(*) FROM heritage_buildings").fetchone()[0],
        "roads": conn.execute("SELECT COUNT(*) FROM historical_roads").fetchone()[0],
        "sports": conn.execute("SELECT COUNT(*) FROM football_profiles").fetchone()[0],
        "political": conn.execute("SELECT COUNT(*) FROM political_records").fetchone()[0],
        "problems": conn.execute("SELECT COUNT(*) FROM community_problems").fetchone()[0],
        "comparisons": conn.execute("SELECT COUNT(*) FROM photo_comparisons").fetchone()[0],
        "personalities": conn.execute("SELECT COUNT(*) FROM personalities").fetchone()[0],
        "places": conn.execute("SELECT COUNT(*) FROM places").fetchone()[0],
        "photos": conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0],
        "interviews": conn.execute("SELECT COUNT(*) FROM interviews").fetchone()[0],
        "events": conn.execute("SELECT COUNT(*) FROM events").fetchone()[0],
        "documents": conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0],
        "pending_contributions": conn.execute("SELECT COUNT(*) FROM contributions WHERE status='pending'").fetchone()[0],
        "pending_reviews": conn.execute(
            """
            SELECT (
                (SELECT COUNT(*) FROM articles WHERE status IN ('submitted','pending_review','editorial_review','resubmitted')) +
                (SELECT COUNT(*) FROM heritage_buildings WHERE status IN ('submitted','pending_review','editorial_review','resubmitted')) +
                (SELECT COUNT(*) FROM historical_roads WHERE status IN ('submitted','pending_review','editorial_review','resubmitted')) +
                (SELECT COUNT(*) FROM football_profiles WHERE status IN ('submitted','pending_review','editorial_review','resubmitted')) +
                (SELECT COUNT(*) FROM political_records WHERE status IN ('submitted','pending_review','editorial_review','resubmitted')) +
                (SELECT COUNT(*) FROM community_problems WHERE status IN ('submitted','pending_review','editorial_review','resubmitted')) +
                (SELECT COUNT(*) FROM photo_comparisons WHERE status IN ('submitted','pending_review','editorial_review','resubmitted'))
            )
            """
        ).fetchone()[0],
        "active_cases": conn.execute("SELECT COUNT(*) FROM protection_cases WHERE response_status != 'closed'").fetchone()[0],
        "total_views": conn.execute("SELECT COUNT(*) FROM analytics_events WHERE event_type IN ('page_view', 'article_view')").fetchone()[0],
        "total_searches": conn.execute("SELECT COUNT(*) FROM analytics_events WHERE event_type='search'").fetchone()[0],
        "total_ai_queries": conn.execute("SELECT COUNT(*) FROM analytics_events WHERE event_type='ai_query'").fetchone()[0],
    }
    stats["total_records"] = (
        stats["articles"] + stats["personalities"] + stats["places"] + stats["photos"]
        + stats["interviews"] + stats["events"] + stats["documents"] + stats["buildings"]
        + stats["roads"] + stats["sports"] + stats["political"] + stats["problems"] + stats["comparisons"]
    )

    popular_articles = conn.execute(
        """
        SELECT a.id, a.slug, a.views_count, a.status, COALESCE(at.title, a.slug) AS title
        FROM articles a
        LEFT JOIN article_translations at ON a.id = at.article_id AND at.lang_code = 'en'
        ORDER BY a.views_count DESC LIMIT 5
        """
    ).fetchall()

    recent_searches = conn.execute(
        """
        SELECT query_text, COUNT(*) AS cnt, MAX(created_at) AS last_seen
        FROM analytics_events
        WHERE event_type IN ('search', 'ai_query') AND query_text != ''
        GROUP BY query_text
        ORDER BY cnt DESC, last_seen DESC
        LIMIT 8
        """
    ).fetchall()

    articles = conn.execute(
        """
        SELECT a.*, c.name_en AS category_name,
               (SELECT title FROM article_translations WHERE article_id=a.id AND lang_code='en') AS title_en,
               (SELECT COUNT(*) FROM article_translations WHERE article_id=a.id AND review_status IN ('human_reviewed','published')) AS trans_count
        FROM articles a
        LEFT JOIN categories c ON a.category_id = c.id
        ORDER BY a.updated_at DESC
        """
    ).fetchall()

    departments = conn.execute("SELECT * FROM departments ORDER BY sort_order ASC").fetchall()
    dept_counts = _get_department_counts(conn)
    categories = conn.execute("SELECT * FROM categories ORDER BY sort_order ASC").fetchall()
    personalities = conn.execute("SELECT * FROM personalities ORDER BY id DESC").fetchall()
    places = conn.execute("SELECT * FROM places ORDER BY id DESC").fetchall()
    events = conn.execute("SELECT * FROM events ORDER BY year ASC").fetchall()
    photos = conn.execute("SELECT * FROM photos ORDER BY id DESC").fetchall()
    interviews = conn.execute("SELECT * FROM interviews ORDER BY id DESC").fetchall()
    documents = conn.execute("SELECT * FROM documents ORDER BY id DESC").fetchall()
    buildings = conn.execute("SELECT * FROM heritage_buildings ORDER BY id DESC").fetchall()
    roads = conn.execute("SELECT * FROM historical_roads ORDER BY id DESC").fetchall()
    sports = conn.execute("SELECT * FROM football_profiles ORDER BY id DESC").fetchall()
    political = conn.execute("SELECT * FROM political_records ORDER BY id DESC").fetchall()
    problems = conn.execute("SELECT * FROM community_problems ORDER BY id DESC").fetchall()
    comparisons = conn.execute("SELECT * FROM photo_comparisons ORDER BY id DESC").fetchall()
    protection_cases = conn.execute("SELECT * FROM protection_cases ORDER BY id DESC").fetchall()
    team_members = conn.execute("SELECT * FROM team_members ORDER BY sort_order ASC, id ASC").fetchall()
    contributions = conn.execute("SELECT * FROM contributions ORDER BY CASE WHEN status='pending' THEN 0 ELSE 1 END, created_at DESC").fetchall()
    references = conn.execute("SELECT * FROM archive_references ORDER BY id DESC LIMIT 30").fetchall()
    sections = conn.execute("SELECT * FROM site_sections ORDER BY sort_order ASC").fetchall()
    editorial_reviews = conn.execute("SELECT * FROM editorial_reviews ORDER BY id DESC LIMIT 20").fetchall()
    audit_logs = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 25").fetchall()
    conn.close()

    user = current_user()
    return render_template(
        "admin_dashboard.html",
        stats=stats,
        popular_articles=popular_articles,
        recent_searches=recent_searches,
        articles=articles,
        departments=departments,
        dept_counts=dept_counts,
        categories=categories,
        personalities=personalities,
        places=places,
        events=events,
        photos=photos,
        interviews=interviews,
        documents=documents,
        buildings=buildings,
        roads=roads,
        sports=sports,
        political=political,
        problems=problems,
        comparisons=comparisons,
        protection_cases=protection_cases,
        team_members=team_members,
        contributions=contributions,
        references=references,
        sections=sections,
        editorial_reviews=editorial_reviews,
        audit_logs=audit_logs,
        can_delete=(user["role"] in DELETE_ROLES),
        is_super_admin=(user["role"] in SUPER_ADMIN_ONLY),
        meta_title="Super Admin & Team CMS – LYARI HERITAGE",
    )


@app.route("/admin/articles/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_article():
    verify_csrf()
    user = current_user()
    article_id = request.form.get("article_id")
    title_en = (request.form.get("title_en") or "").strip()
    if not title_en:
        flash("English title is required to create or update an article.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-articles")

    slug = slugify(request.form.get("slug") or title_en)
    category_id = request.form.get("category_id") or None
    department_slug = request.form.get("department_slug") or "dept-01-lyari-history"
    author_name = (request.form.get("author_name") or user["full_name"]).strip()
    period = (request.form.get("historical_period") or "").strip()
    year_start = request.form.get("year_start") or None
    year_end = request.form.get("year_end") or None
    verification_label = request.form.get("verification_label", "unverified")
    if verification_label not in VERIFICATION_LABELS:
        verification_label = "unverified"
    status = request.form.get("status", "draft")
    if status not in WORKFLOW_STATUSES:
        status = "draft"
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)
    is_featured = 1 if request.form.get("is_featured") == "on" else 0
    is_demo = 1 if request.form.get("is_demo") == "on" else 0

    featured_image = (request.form.get("featured_image_url") or "").strip()
    up_img = request.files.get("featured_image_file")
    if up_img and up_img.filename:
        try:
            featured_image = save_uploaded_file(up_img, "photos", ALLOWED_IMAGE_EXT)
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("admin_dashboard") + "#tab-articles")

    now = utc_now()
    conn = get_db()
    if article_id:
        aid = int(article_id)
        existing = conn.execute("SELECT featured_image, published_at, status FROM articles WHERE id=?", (aid,)).fetchone()
        if not existing:
            conn.close()
            abort(404)
        if not featured_image:
            featured_image = existing["featured_image"]
        pub_at = existing["published_at"] or (now if status == "published" else "")
        conn.execute(
            """
            UPDATE articles SET slug=?, category_id=?, department_slug=?, author_name=?, historical_period=?, year_start=?, year_end=?,
            featured_image=?, verification_label=?, status=?, is_featured=?, is_demo=?, published_at=?, updated_at=?
            WHERE id=?
            """,
            (slug, category_id, department_slug, author_name, period, year_start, year_end, featured_image, verification_label, status, is_featured, is_demo, pub_at, now, aid),
        )
        log_editorial_review(conn, "article", aid, existing["status"], status, verification_label, user["id"], user["full_name"], "Article updated")
        action = "update_article"
    else:
        pub_at = now if status == "published" else ""
        if conn.execute("SELECT id FROM articles WHERE slug=?", (slug,)).fetchone():
            slug = f"{slug}-{uuid.uuid4().hex[:5]}"
        cur = conn.execute(
            """
            INSERT INTO articles (slug, category_id, department_slug, author_id, author_name, primary_lang, historical_period, year_start, year_end, featured_image, verification_label, status, is_featured, is_demo, published_at, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'en', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (slug, category_id, department_slug, user["id"], author_name, period, year_start, year_end, featured_image or "/static/images/hero-lyari.jpg", verification_label, status, is_featured, is_demo, pub_at, now, now),
        )
        aid = cur.lastrowid
        log_editorial_review(conn, "article", aid, "", status, verification_label, user["id"], user["full_name"], "Article created")
        action = "create_article"

    for lcode in SUPPORTED_LANGS:
        t_title = (request.form.get(f"title_{lcode}") or "").strip()
        t_summary = (request.form.get(f"summary_{lcode}") or "").strip()
        t_content = (request.form.get(f"content_{lcode}") or "").strip()
        r_status = request.form.get(f"review_status_{lcode}", "human_reviewed" if t_title else "draft")
        if r_status not in ("draft", "human_reviewed", "published"):
            r_status = "draft"
        if t_title:
            conn.execute(
                """
                INSERT INTO article_translations (article_id, lang_code, title, summary, content, review_status, translator_id, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(article_id, lang_code) DO UPDATE SET
                    title=excluded.title, summary=excluded.summary, content=excluded.content,
                    review_status=excluded.review_status, translator_id=excluded.translator_id, updated_at=excluded.updated_at
                """,
                (aid, lcode, t_title, t_summary, t_content, r_status, user["id"], now),
            )

    log_audit(conn, user["id"], user["username"], action, "article", aid, f"Slug: {slug}, Status: {status}")
    conn.commit()
    conn.close()
    flash("Article and multilingual translations saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-articles")


@app.route("/admin/articles/<int:article_id>/edit-data")
@role_required(*ADMIN_ROLES)
def admin_article_data(article_id):
    conn = get_db()
    art = conn.execute("SELECT * FROM articles WHERE id=?", (article_id,)).fetchone()
    if not art:
        conn.close()
        abort(404)
    trans = conn.execute("SELECT * FROM article_translations WHERE article_id=?", (article_id,)).fetchall()
    conn.close()
    return jsonify({
        "article": dict(art),
        "translations": {t["lang_code"]: dict(t) for t in trans},
    })


@app.route("/admin/articles/<int:article_id>/delete", methods=["POST"])
@role_required(*DELETE_ROLES)
def admin_delete_article(article_id):
    verify_csrf()
    user = current_user()
    conn = get_db()
    conn.execute("DELETE FROM articles WHERE id=?", (article_id,))
    log_audit(conn, user["id"], user["username"], "delete_article", "article", article_id, "Deleted by super_admin")
    conn.commit()
    conn.close()
    flash("Article deleted.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-articles")


@app.route("/admin/buildings/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_building():
    verify_csrf()
    user = current_user()
    name_en = (request.form.get("name_en") or "").strip()
    location_text = (request.form.get("location_text") or "").strip()
    if not name_en or not location_text:
        flash("Building name and location are required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-departments")

    try:
        lat, lng = parse_optional_coords(request.form.get("latitude"), request.form.get("longitude"))
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("admin_dashboard") + "#tab-departments")

    status = request.form.get("status", "submitted")
    if status not in WORKFLOW_STATUSES:
        status = "draft"
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)

    image_url = (request.form.get("image_url") or "").strip() or "/static/images/archive-square.jpg"
    up_img = request.files.get("building_file")
    if up_img and up_img.filename:
        try:
            image_url = save_uploaded_file(up_img, "buildings", ALLOWED_IMAGE_EXT)
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("admin_dashboard") + "#tab-departments")

    slug = slugify(name_en)
    now = utc_now()
    conn = get_db()
    if conn.execute("SELECT id FROM heritage_buildings WHERE slug=?", (slug,)).fetchone():
        slug = f"{slug}-{uuid.uuid4().hex[:5]}"
    cur = conn.execute(
        """
        INSERT INTO heritage_buildings (
            slug, name_en, name_ur, name_bal, location_text, architectural_era,
            condition_status, risk_level, description_en, description_ur, description_bal,
            condition_report, reference_source, image_url, latitude, longitude,
            researcher_name, verification_label, status, is_demo, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            slug, name_en, request.form.get("name_ur", ""), request.form.get("name_bal", ""),
            location_text, request.form.get("architectural_era", ""),
            request.form.get("condition_status", "fair"),
            request.form.get("risk_level", "medium"),
            request.form.get("description_en", ""), request.form.get("description_ur", ""), request.form.get("description_bal", ""),
            request.form.get("condition_report", ""), request.form.get("reference_source", ""),
            image_url, lat, lng, user["full_name"],
            request.form.get("verification_label", "unverified"),
            status, 1 if request.form.get("is_demo") == "on" else 0, now, now,
        ),
    )
    log_audit(conn, user["id"], user["username"], "create_building", "building", cur.lastrowid, name_en)
    conn.commit()
    conn.close()
    flash("Heritage building record saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-departments")


@app.route("/admin/roads/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_road():
    verify_csrf()
    user = current_user()
    name_en = (request.form.get("current_name_en") or "").strip()
    if not name_en:
        flash("Current road or chowk name is required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-departments")
    try:
        lat, lng = parse_optional_coords(request.form.get("latitude"), request.form.get("longitude"))
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("admin_dashboard") + "#tab-departments")

    status = request.form.get("status", "submitted")
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)
    kind = request.form.get("record_kind", "road")
    if kind not in ("road", "chowk"):
        kind = "road"

    image_url = (request.form.get("image_url") or "").strip() or "/static/images/hero-lyari.jpg"
    up_img = request.files.get("road_file")
    if up_img and up_img.filename:
        try:
            image_url = save_uploaded_file(up_img, "roads", ALLOWED_IMAGE_EXT)
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("admin_dashboard") + "#tab-departments")

    slug = slugify(name_en)
    now = utc_now()
    conn = get_db()
    if conn.execute("SELECT id FROM historical_roads WHERE slug=?", (slug,)).fetchone():
        slug = f"{slug}-{uuid.uuid4().hex[:5]}"
    cur = conn.execute(
        """
        INSERT INTO historical_roads (
            slug, record_kind, current_name_en, current_name_ur, current_name_bal, old_names,
            naming_history_en, naming_history_ur, naming_history_bal, era, area_text,
            reference_source, image_url, latitude, longitude, researcher_name,
            verification_label, status, is_demo, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            slug, kind, name_en, request.form.get("current_name_ur", ""), request.form.get("current_name_bal", ""),
            request.form.get("old_names", ""),
            request.form.get("naming_history_en", ""), request.form.get("naming_history_ur", ""), request.form.get("naming_history_bal", ""),
            request.form.get("era", ""), request.form.get("area_text", "Lyari, Karachi"),
            request.form.get("reference_source", ""), image_url, lat, lng, user["full_name"],
            request.form.get("verification_label", "unverified"), status,
            1 if request.form.get("is_demo") == "on" else 0, now, now,
        ),
    )
    log_audit(conn, user["id"], user["username"], "create_road", "road", cur.lastrowid, name_en)
    conn.commit()
    conn.close()
    flash("Historical road / chowk record saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-departments")


@app.route("/admin/sports/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_sports():
    verify_csrf()
    user = current_user()
    name_en = (request.form.get("name_en") or "").strip()
    if not name_en:
        flash("Player, club, or ground name is required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-departments")
    try:
        lat, lng = parse_optional_coords(request.form.get("latitude"), request.form.get("longitude"))
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("admin_dashboard") + "#tab-departments")

    status = request.form.get("status", "submitted")
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)
    kind = request.form.get("record_kind", "player")
    if kind not in ("player", "club", "tournament", "ground"):
        kind = "player"

    slug = slugify(name_en)
    now = utc_now()
    conn = get_db()
    if conn.execute("SELECT id FROM football_profiles WHERE slug=?", (slug,)).fetchone():
        slug = f"{slug}-{uuid.uuid4().hex[:5]}"
    cur = conn.execute(
        """
        INSERT INTO football_profiles (
            slug, record_kind, name_en, name_ur, name_bal, sport_type, era, club_or_ground,
            achievements_en, achievements_ur, achievements_bal, stats_summary, reference_source,
            image_url, latitude, longitude, researcher_name, verification_label, status, is_demo, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            slug, kind, name_en, request.form.get("name_ur", ""), request.form.get("name_bal", ""),
            request.form.get("sport_type", "Football"), request.form.get("era", ""), request.form.get("club_or_ground", ""),
            request.form.get("achievements_en", ""), request.form.get("achievements_ur", ""), request.form.get("achievements_bal", ""),
            request.form.get("stats_summary", ""), request.form.get("reference_source", ""),
            request.form.get("image_url", "/static/images/archive-football.jpg"), lat, lng,
            user["full_name"], request.form.get("verification_label", "unverified"), status,
            1 if request.form.get("is_demo") == "on" else 0, now, now,
        ),
    )
    log_audit(conn, user["id"], user["username"], "create_sports", "sports", cur.lastrowid, name_en)
    conn.commit()
    conn.close()
    flash("Football / sports archive record saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-departments")


@app.route("/admin/political/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_political():
    verify_csrf()
    user = current_user()
    title_en = (request.form.get("title_en") or "").strip()
    if not title_en:
        flash("Title is required for political research records.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-departments")
    status = request.form.get("status", "submitted")
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)
    kind = request.form.get("record_kind", "movement")
    if kind not in ("party", "personality", "movement", "policy"):
        kind = "movement"

    slug = slugify(title_en)
    now = utc_now()
    conn = get_db()
    if conn.execute("SELECT id FROM political_records WHERE slug=?", (slug,)).fetchone():
        slug = f"{slug}-{uuid.uuid4().hex[:5]}"
    cur = conn.execute(
        """
        INSERT INTO political_records (
            slug, record_kind, title_en, title_ur, title_bal, era,
            documented_facts_en, documented_facts_ur, documented_facts_bal,
            attributed_claims, reference_source, researcher_name, verification_label, status, is_demo, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            slug, kind, title_en, request.form.get("title_ur", ""), request.form.get("title_bal", ""),
            request.form.get("era", ""),
            request.form.get("documented_facts_en", ""), request.form.get("documented_facts_ur", ""), request.form.get("documented_facts_bal", ""),
            request.form.get("attributed_claims", ""), request.form.get("reference_source", ""),
            user["full_name"], request.form.get("verification_label", "partially_verified"),
            status, 1 if request.form.get("is_demo") == "on" else 0, now, now,
        ),
    )
    log_audit(conn, user["id"], user["username"], "create_political", "political", cur.lastrowid, title_en)
    conn.commit()
    conn.close()
    flash("Political research record saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-departments")


@app.route("/admin/problems/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_problem():
    verify_csrf()
    user = current_user()
    title_en = (request.form.get("title_en") or "").strip()
    location_text = (request.form.get("location_text") or "").strip()
    if not title_en or not location_text:
        flash("Issue title and location are required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-departments")
    try:
        lat, lng = parse_optional_coords(request.form.get("latitude"), request.form.get("longitude"))
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("admin_dashboard") + "#tab-departments")

    status = request.form.get("status", "submitted")
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)
    slug = slugify(title_en)
    now = utc_now()
    conn = get_db()
    if conn.execute("SELECT id FROM community_problems WHERE slug=?", (slug,)).fetchone():
        slug = f"{slug}-{uuid.uuid4().hex[:5]}"
    cur = conn.execute(
        """
        INSERT INTO community_problems (
            slug, title_en, title_ur, title_bal, location_text, problem_category,
            description_en, description_ur, description_bal,
            proposed_solution_en, proposed_solution_ur, proposed_solution_bal,
            responsible_authority, follow_up_status, evidence_url, latitude, longitude,
            researcher_name, verification_label, status, is_demo, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            slug, title_en, request.form.get("title_ur", ""), request.form.get("title_bal", ""),
            location_text, request.form.get("problem_category", "Civic Infrastructure"),
            request.form.get("description_en", ""), request.form.get("description_ur", ""), request.form.get("description_bal", ""),
            request.form.get("proposed_solution_en", ""), request.form.get("proposed_solution_ur", ""), request.form.get("proposed_solution_bal", ""),
            request.form.get("responsible_authority", ""), request.form.get("follow_up_status", "documented"),
            request.form.get("evidence_url", "/static/images/archive-square.jpg"), lat, lng,
            user["full_name"], request.form.get("verification_label", "partially_verified"),
            status, 1 if request.form.get("is_demo") == "on" else 0, now, now,
        ),
    )
    log_audit(conn, user["id"], user["username"], "create_problem", "problem", cur.lastrowid, title_en)
    conn.commit()
    conn.close()
    flash("Community problem & solution record saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-departments")


@app.route("/admin/comparisons/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_comparison():
    verify_csrf()
    user = current_user()
    title_en = (request.form.get("title_en") or "").strip()
    location_text = (request.form.get("location_text") or "").strip()
    old_image_url = (request.form.get("old_image_url") or "").strip()
    modern_image_url = (request.form.get("modern_image_url") or "").strip()
    try:
        if request.files.get("old_image_file") and request.files["old_image_file"].filename:
            old_image_url = save_uploaded_file(request.files["old_image_file"], "comparisons", ALLOWED_IMAGE_EXT)
        if request.files.get("modern_image_file") and request.files["modern_image_file"].filename:
            modern_image_url = save_uploaded_file(request.files["modern_image_file"], "comparisons", ALLOWED_IMAGE_EXT)
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("admin_dashboard") + "#tab-departments")

    if not title_en or not location_text or not old_image_url or not modern_image_url:
        flash("Title, location, old photo, and modern photo are required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-departments")

    status = request.form.get("status", "submitted")
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)
    slug = slugify(title_en)
    now = utc_now()
    conn = get_db()
    if conn.execute("SELECT id FROM photo_comparisons WHERE slug=?", (slug,)).fetchone():
        slug = f"{slug}-{uuid.uuid4().hex[:5]}"
    cur = conn.execute(
        """
        INSERT INTO photo_comparisons (
            slug, title_en, title_ur, title_bal, location_text, road_or_building,
            old_year, modern_year, old_image_url, modern_image_url,
            description_en, description_ur, description_bal, reference_source,
            researcher_name, verification_label, status, is_demo, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            slug, title_en, request.form.get("title_ur", ""), request.form.get("title_bal", ""),
            location_text, request.form.get("road_or_building", ""),
            request.form.get("old_year", ""), request.form.get("modern_year", ""),
            old_image_url, modern_image_url,
            request.form.get("description_en", ""), request.form.get("description_ur", ""), request.form.get("description_bal", ""),
            request.form.get("reference_source", ""), user["full_name"],
            request.form.get("verification_label", "unverified"), status,
            1 if request.form.get("is_demo") == "on" else 0, now, now,
        ),
    )
    log_audit(conn, user["id"], user["username"], "create_comparison", "comparison", cur.lastrowid, title_en)
    conn.commit()
    conn.close()
    flash("Old vs Modern Lyari comparison saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-departments")


@app.route("/admin/team/save", methods=["POST"])
@role_required(*SUPER_ADMIN_ONLY)
def admin_save_team_member():
    verify_csrf()
    user = current_user()
    mid = request.form.get("member_id")
    display_name = (request.form.get("display_name") or "").strip()
    role_title = (request.form.get("role_title") or "").strip()
    if not display_name or not role_title:
        flash("Member name and role title are required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-team")

    conn = get_db()
    if mid:
        conn.execute(
            """
            UPDATE team_members SET display_name=?, role_title=?, team_group=?, aliases=?, assigned_departments=?, official_email=?
            WHERE id=?
            """,
            (
                display_name,
                role_title,
                request.form.get("team_group", "Heritage Research Team"),
                request.form.get("aliases", ""),
                request.form.get("assigned_departments", ""),
                request.form.get("official_email", ""),
                int(mid),
            ),
        )
        log_audit(conn, user["id"], user["username"], "update_team_member", "team_member", int(mid), display_name)
    else:
        cur = conn.execute(
            """
            INSERT INTO team_members (display_name, role_title, team_group, aliases, assigned_departments, official_email, is_active, sort_order, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, 20, ?)
            """,
            (
                display_name,
                role_title,
                request.form.get("team_group", "Heritage Research Team"),
                request.form.get("aliases", ""),
                request.form.get("assigned_departments", ""),
                request.form.get("official_email", ""),
                utc_now(),
            ),
        )
        log_audit(conn, user["id"], user["username"], "create_team_member", "team_member", cur.lastrowid, display_name)
    conn.commit()
    conn.close()
    flash("Team member record saved (spelling preserved).", "success")
    return redirect(url_for("admin_dashboard") + "#tab-team")


@app.route("/admin/settings/save", methods=["POST"])
@role_required(*SUPER_ADMIN_ONLY)
def admin_save_settings():
    verify_csrf()
    user = current_user()
    now = utc_now()
    conn = get_db()
    for key in ("project_name", "tagline", "founder_organization", "project_director", "super_admin_name", "official_email"):
        val = (request.form.get(key) or "").strip()
        if val:
            conn.execute(
                "INSERT INTO site_settings (setting_key, setting_value, updated_at) VALUES (?, ?, ?) ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value, updated_at=excluded.updated_at",
                (key, val, now),
            )
    log_audit(conn, user["id"], user["username"], "update_site_settings", "site_settings", None, "Settings updated by Super Admin")
    conn.commit()
    conn.close()
    flash("Website settings updated.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-settings")


@app.route("/admin/personalities/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_personality():
    verify_csrf()
    user = current_user()
    name_en = (request.form.get("name_en") or "").strip()
    role_en = (request.form.get("role_en") or "").strip()
    if not name_en or not role_en:
        flash("Name and role (English) are required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-personalities")
    slug = slugify(name_en)
    portrait_url = (request.form.get("portrait_url") or "").strip() or "/static/images/archive-manuscripts.jpg"
    up_img = request.files.get("portrait_file")
    if up_img and up_img.filename:
        try:
            portrait_url = save_uploaded_file(up_img, "photos", ALLOWED_IMAGE_EXT)
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("admin_dashboard") + "#tab-personalities")

    status = request.form.get("status", "published")
    if status not in WORKFLOW_STATUSES:
        status = "draft"
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)
    is_demo = 1 if request.form.get("is_demo") == "on" else 0
    conn = get_db()
    if conn.execute("SELECT id FROM personalities WHERE slug=?", (slug,)).fetchone():
        slug = f"{slug}-{uuid.uuid4().hex[:5]}"
    cur = conn.execute(
        """
        INSERT INTO personalities (slug, department_slug, name_en, name_ur, name_bal, role_en, role_ur, role_bal, birth_year, death_year, era, biography_en, biography_ur, biography_bal, portrait_url, verification_label, status, is_featured, is_demo, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (
            slug, request.form.get("department_slug", "dept-07-writers-poets-artists"),
            name_en, request.form.get("name_ur", ""), request.form.get("name_bal", ""),
            role_en, request.form.get("role_ur", ""), request.form.get("role_bal", ""),
            request.form.get("birth_year", ""), request.form.get("death_year", ""), request.form.get("era", ""),
            request.form.get("biography_en", ""), request.form.get("biography_ur", ""), request.form.get("biography_bal", ""),
            portrait_url, request.form.get("verification_label", "unverified"), status, is_demo, utc_now(),
        ),
    )
    log_audit(conn, user["id"], user["username"], "create_personality", "personality", cur.lastrowid, name_en)
    conn.commit()
    conn.close()
    flash("Personality record saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-personalities")


@app.route("/admin/places/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_place():
    verify_csrf()
    user = current_user()
    name_en = (request.form.get("name_en") or "").strip()
    try:
        lat = float(request.form.get("latitude") or 24.8685)
        lng = float(request.form.get("longitude") or 66.9930)
    except ValueError:
        flash("Latitude and longitude must be valid numbers.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-places")
    if not name_en:
        flash("Place name is required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-places")
    status = request.form.get("status", "published")
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)
    slug = slugify(name_en)
    conn = get_db()
    if conn.execute("SELECT id FROM places WHERE slug=?", (slug,)).fetchone():
        slug = f"{slug}-{uuid.uuid4().hex[:5]}"
    cur = conn.execute(
        """
        INSERT INTO places (slug, map_category, name_en, name_ur, name_bal, area_en, area_ur, area_bal, description_en, description_ur, description_bal, latitude, longitude, era, image_url, verification_label, status, is_featured, is_demo, created_at)
        VALUES (?, ?, ?, ?, ?, ?, '', '', ?, ?, ?, ?, ?, ?, '/static/images/archive-square.jpg', ?, ?, 1, ?, ?)
        """,
        (
            slug, request.form.get("map_category", "cultural_place"),
            name_en, request.form.get("name_ur", ""), request.form.get("name_bal", ""),
            request.form.get("area_en", "Lyari, Karachi"),
            request.form.get("description_en", ""), request.form.get("description_ur", ""), request.form.get("description_bal", ""),
            lat, lng, request.form.get("era", ""),
            request.form.get("verification_label", "verified"),
            status,
            1 if request.form.get("is_demo") == "on" else 0,
            utc_now(),
        ),
    )
    log_audit(conn, user["id"], user["username"], "create_place", "place", cur.lastrowid, f"{name_en} ({lat}, {lng})")
    conn.commit()
    conn.close()
    flash("Historical place and coordinates saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-places")


@app.route("/admin/events/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_event():
    verify_csrf()
    user = current_user()
    try:
        year = int(request.form.get("year") or 0)
    except ValueError:
        year = 0
    title_en = (request.form.get("title_en") or "").strip()
    if year <= 0 or not title_en:
        flash("Valid year and English title are required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-timeline")
    status = request.form.get("status", "published")
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)
    conn = get_db()
    cur = conn.execute(
        """
        INSERT INTO events (year, date_label, title_en, title_ur, title_bal, description_en, description_ur, description_bal, period, place_id, verification_label, status, is_demo, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            year, request.form.get("date_label", str(year)),
            title_en, request.form.get("title_ur", ""), request.form.get("title_bal", ""),
            request.form.get("description_en", ""), request.form.get("description_ur", ""), request.form.get("description_bal", ""),
            request.form.get("period", ""), request.form.get("place_id") or None,
            request.form.get("verification_label", "unverified"),
            status,
            1 if request.form.get("is_demo") == "on" else 0,
            utc_now(),
        ),
    )
    log_audit(conn, user["id"], user["username"], "create_event", "event", cur.lastrowid, f"{year}: {title_en}")
    conn.commit()
    conn.close()
    flash("Timeline entry saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-timeline")


@app.route("/admin/photos/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_photo():
    verify_csrf()
    user = current_user()
    title_en = (request.form.get("title_en") or "").strip()
    image_url = (request.form.get("image_url") or "").strip()
    up_img = request.files.get("photo_file")
    if up_img and up_img.filename:
        try:
            image_url = save_uploaded_file(up_img, "photos", ALLOWED_IMAGE_EXT)
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("admin_dashboard") + "#tab-media")
    if not title_en or not image_url:
        flash("Photo title and image file or URL are required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-media")
    status = request.form.get("status", "published")
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)
    conn = get_db()
    cur = conn.execute(
        """
        INSERT INTO photos (title_en, title_ur, title_bal, caption_en, caption_ur, caption_bal, year_taken, location_text, photographer, historical_context_en, image_url, verification_label, status, is_featured, is_demo, created_at)
        VALUES (?, ?, ?, ?, '', '', ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (
            title_en, request.form.get("title_ur", ""), request.form.get("title_bal", ""),
            request.form.get("caption_en", ""), request.form.get("year_taken", ""),
            request.form.get("location_text", ""), request.form.get("photographer", "Unattributed"),
            request.form.get("historical_context_en", ""), image_url,
            request.form.get("verification_label", "unverified"),
            status,
            1 if request.form.get("is_demo") == "on" else 0,
            utc_now(),
        ),
    )
    log_audit(conn, user["id"], user["username"], "upload_photo", "photo", cur.lastrowid, title_en)
    conn.commit()
    conn.close()
    flash("Photograph archived.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-media")


@app.route("/admin/interviews/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_interview():
    verify_csrf()
    user = current_user()
    title_en = (request.form.get("title_en") or "").strip()
    interviewee = (request.form.get("interviewee_name") or "").strip()
    if not title_en or not interviewee:
        flash("Interview title and interviewee name are required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-oral")
    audio_url = (request.form.get("audio_url") or "").strip()
    video_url = (request.form.get("video_url") or "").strip()
    try:
        if request.files.get("audio_file") and request.files["audio_file"].filename:
            audio_url = save_uploaded_file(request.files["audio_file"], "audio", ALLOWED_MEDIA_EXT)
        if request.files.get("video_file") and request.files["video_file"].filename:
            video_url = save_uploaded_file(request.files["video_file"], "video", ALLOWED_MEDIA_EXT)
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("admin_dashboard") + "#tab-oral")

    status = request.form.get("status", "published")
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)
    slug = slugify(title_en)
    conn = get_db()
    if conn.execute("SELECT id FROM interviews WHERE slug=?", (slug,)).fetchone():
        slug = f"{slug}-{uuid.uuid4().hex[:5]}"
    cur = conn.execute(
        """
        INSERT INTO interviews (slug, interviewee_name, interviewer_name, recorded_date, duration_label, location_text, language_spoken, audio_url, video_url, consent_recorded, consent_reference, title_en, title_ur, title_bal, summary_en, summary_ur, summary_bal, transcript_en, transcript_ur, transcript_bal, verification_label, status, is_featured, is_demo, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', '', ?, ?, ?, 'oral_history', ?, 1, ?, ?)
        """,
        (
            slug, interviewee, request.form.get("interviewer_name", user["full_name"]),
            request.form.get("recorded_date", ""), request.form.get("duration_label", ""),
            request.form.get("location_text", "Lyari, Karachi"), request.form.get("language_spoken", "Balochi / Urdu"),
            audio_url, video_url,
            1 if request.form.get("consent_recorded") == "on" else 0,
            request.form.get("consent_reference", ""),
            title_en, request.form.get("title_ur", ""), request.form.get("title_bal", ""),
            request.form.get("summary_en", ""), request.form.get("transcript_en", ""),
            request.form.get("transcript_ur", ""), request.form.get("transcript_bal", ""),
            status,
            1 if request.form.get("is_demo") == "on" else 0,
            utc_now(),
        ),
    )
    log_audit(conn, user["id"], user["username"], "create_interview", "interview", cur.lastrowid, title_en)
    conn.commit()
    conn.close()
    flash("Oral history interview and transcript saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-oral")


@app.route("/admin/documents/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_document():
    verify_csrf()
    user = current_user()
    title_en = (request.form.get("title_en") or "").strip()
    doc_type = request.form.get("doc_type", "report")
    if doc_type not in ("book", "poetry", "newspaper", "report", "article", "archive_doc", "map", "notification"):
        doc_type = "report"
    if not title_en:
        flash("Document title is required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-media")
    file_url = (request.form.get("file_url") or "").strip()
    up_doc = request.files.get("doc_file")
    if up_doc and up_doc.filename:
        try:
            file_url = save_uploaded_file(up_doc, "documents", ALLOWED_DOC_EXT)
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("admin_dashboard") + "#tab-media")
    status = request.form.get("status", "published")
    if status in ("approved", "published") and user["role"] not in PUBLISH_ROLES:
        abort(403)
    slug = slugify(title_en)
    conn = get_db()
    if conn.execute("SELECT id FROM documents WHERE slug=?", (slug,)).fetchone():
        slug = f"{slug}-{uuid.uuid4().hex[:5]}"
    cur = conn.execute(
        """
        INSERT INTO documents (slug, doc_type, title_en, title_ur, title_bal, author_name, publication_year, publisher, language_code, description_en, file_url, external_citation, verification_label, status, is_demo, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            slug, doc_type, title_en, request.form.get("title_ur", ""), request.form.get("title_bal", ""),
            request.form.get("author_name", ""), request.form.get("publication_year", ""),
            request.form.get("publisher", ""), request.form.get("language_code", "en"),
            request.form.get("description_en", ""), file_url, request.form.get("external_citation", ""),
            request.form.get("verification_label", "unverified"),
            status,
            1 if request.form.get("is_demo") == "on" else 0,
            utc_now(),
        ),
    )
    log_audit(conn, user["id"], user["username"], "upload_document", "document", cur.lastrowid, title_en)
    conn.commit()
    conn.close()
    flash("Research document saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-media")


@app.route("/admin/references/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_reference():
    verify_csrf()
    user = current_user()
    etype = request.form.get("entity_type", "article")
    try:
        eid = int(request.form.get("entity_id") or 1)
    except ValueError:
        eid = 1
    ctitle = (request.form.get("citation_title") or "").strip()
    if not ctitle:
        flash("Citation title is required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-references")
    conn = get_db()
    conn.execute(
        """
        INSERT INTO archive_references (entity_type, entity_id, citation_title, author_or_source, year, url, notes, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (etype, eid, ctitle, request.form.get("author_or_source", ""), request.form.get("year", ""), request.form.get("url", ""), request.form.get("notes", ""), utc_now()),
    )
    log_audit(conn, user["id"], user["username"], "add_reference", etype, eid, ctitle)
    conn.commit()
    conn.close()
    flash("Citation reference added.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-references")


@app.route("/admin/contributions/<int:cid>/review", methods=["POST"])
@role_required(*PUBLISH_ROLES)
def admin_review_contribution(cid):
    verify_csrf()
    user = current_user()
    decision = request.form.get("decision", "pending")
    if decision not in ("pending", "editorial_review", "correction_requested", "approved", "rejected", "archived"):
        decision = "pending"
    notes = (request.form.get("reviewer_notes") or "").strip()
    conn = get_db()
    conn.execute(
        "UPDATE contributions SET status=?, reviewer_notes=?, reviewed_by=?, reviewed_at=? WHERE id=?",
        (decision, notes, user["id"], utc_now(), cid),
    )
    log_audit(conn, user["id"], user["username"], f"contribution_{decision}", "contribution", cid, notes)
    conn.commit()
    conn.close()
    flash(f"Contribution #{cid} marked as {decision}.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-contributions")


@app.route("/admin/categories/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_category():
    verify_csrf()
    user = current_user()
    name_en = (request.form.get("name_en") or "").strip()
    if not name_en:
        flash("Category English name is required.", "error")
        return redirect(url_for("admin_dashboard") + "#tab-settings")
    slug = slugify(name_en)
    conn = get_db()
    conn.execute(
        """
        INSERT OR IGNORE INTO categories (slug, name_en, name_ur, name_bal, description_en, sort_order)
        VALUES (?, ?, ?, ?, ?, 10)
        """,
        (slug, name_en, request.form.get("name_ur", ""), request.form.get("name_bal", ""), request.form.get("description_en", "")),
    )
    log_audit(conn, user["id"], user["username"], "create_category", "category", None, name_en)
    conn.commit()
    conn.close()
    flash("Category saved.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-settings")


@app.route("/admin/sections/save", methods=["POST"])
@role_required(*ADMIN_ROLES)
def admin_save_sections():
    verify_csrf()
    user = current_user()
    conn = get_db()
    rows = conn.execute("SELECT section_key FROM site_sections").fetchall()
    for r in rows:
        key = r["section_key"]
        vis = 1 if request.form.get(f"visible_{key}") == "on" else 0
        try:
            order = int(request.form.get(f"order_{key}") or 1)
        except ValueError:
            order = 1
        conn.execute("UPDATE site_sections SET is_visible=?, sort_order=? WHERE section_key=?", (vis, order, key))
    log_audit(conn, user["id"], user["username"], "update_sections", "site_sections", None, "Homepage visibility updated")
    conn.commit()
    conn.close()
    flash("Homepage sections configuration updated.", "success")
    return redirect(url_for("admin_dashboard") + "#tab-settings")


@app.route("/admin/entity/<etype>/<int:eid>/status", methods=["POST"])
@role_required(*PUBLISH_ROLES)
def admin_change_status(etype, eid):
    verify_csrf()
    user = current_user()
    allowed_tables = {
        "article": "articles",
        "personality": "personalities",
        "place": "places",
        "event": "events",
        "photo": "photos",
        "interview": "interviews",
        "document": "documents",
        "building": "heritage_buildings",
        "road": "historical_roads",
        "sports": "football_profiles",
        "political": "political_records",
        "problem": "community_problems",
        "comparison": "photo_comparisons",
    }
    table = allowed_tables.get(etype)
    if not table:
        abort(400)
    new_status = request.form.get("status", "draft")
    if new_status not in WORKFLOW_STATUSES:
        abort(400)
    new_ver = request.form.get("verification_label")
    review_notes = (request.form.get("review_notes") or "").strip()

    conn = get_db()
    prev = conn.execute(f"SELECT status, verification_label FROM {table} WHERE id=?", (eid,)).fetchone()
    if not prev:
        conn.close()
        abort(404)
    final_ver = new_ver if new_ver in VERIFICATION_LABELS else prev["verification_label"]
    conn.execute(f"UPDATE {table} SET status=?, verification_label=? WHERE id=?", (new_status, final_ver, eid))
    log_editorial_review(conn, etype, eid, prev["status"], new_status, final_ver, user["id"], user["full_name"], review_notes)
    log_audit(conn, user["id"], user["username"], "change_status", etype, eid, f"Status -> {new_status}, Verification -> {final_ver}")
    conn.commit()
    conn.close()
    flash(f"Updated {etype} #{eid}: {new_status} ({final_ver}).", "success")
    return redirect(request.referrer or url_for("admin_dashboard"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5050))
    host = os.environ.get("HOST", "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
    debug = os.environ.get("FLASK_DEBUG", "1" if not os.environ.get("PORT") else "0") == "1"
    app.run(host=host, port=port, debug=debug)
