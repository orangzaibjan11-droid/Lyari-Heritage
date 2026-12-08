import os
import re
from functools import wraps
from flask import session, redirect, url_for, abort, request
from db import get_db
from i18n import pick_localized, get_strings

ADMIN_ROLES = {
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
}
PUBLISH_ROLES = {"super_admin", "founder_director", "editor", "reviewer", "editorial_reviewer"}
APPROVE_CASE_ROLES = {"super_admin", "founder_director"}
DELETE_ROLES = {"super_admin"}
SUPER_ADMIN_ONLY = {"super_admin"}

VERIFICATION_BADGE_MAP = {
    "verified": ("Verified", "badge-verified"),
    "partially_verified": ("Partially Verified", "badge-navy"),
    "oral_history": ("Oral History", "badge-gold"),
    "disputed": ("Disputed", "badge-warn"),
    "unverified": ("Unverified", "badge-muted"),
}


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    user = conn.execute(
        "SELECT id, username, email, role, full_name, bio, assigned_departments, is_active FROM users WHERE id = ? AND is_active = 1",
        (uid,),
    ).fetchone()
    conn.close()
    return user


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def role_required(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                return redirect(url_for("login", next=request.path))
            if user["role"] not in roles:
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def slugify(text: str) -> str:
    s = re.sub(r"[^\w\s-]", "", (text or "").lower()).strip()
    s = re.sub(r"[-\s]+", "-", s)
    return s or "record"


def tokenize_query(text: str) -> list[str]:
    """Extract meaningful multilingual tokens (Latin + Arabic/Urdu/Balochi scripts)."""
    raw_tokens = re.findall(r"[\w\u0600-\u06FF]{2,}", (text or "").lower())
    stop_words = {
        "what", "who", "where", "when", "why", "how", "tell", "about", "know", "does",
        "the", "and", "for", "with", "from", "this", "that", "into", "in", "on", "at",
        "of", "to", "is", "are", "was", "were", "by", "me", "my", "lyari", "karachi",
        "کیا", "کون", "کہاں", "کب", "کیوں", "کیسے", "بتائیں", "بارے", "میں", "کے", "کا", "کی", "اور", "لیاری",
        "چے", "کئے", "کجا", "کدی", "چوں", "باروا", "ءِ", "ءُ", "ءَ",
    }
    filtered = [t for t in raw_tokens if t not in stop_words]
    return filtered if filtered else raw_tokens


def get_article_localized(conn, article_row, lang: str) -> dict:
    trans_rows = conn.execute(
        "SELECT * FROM article_translations WHERE article_id = ?",
        (article_row["id"],),
    ).fetchall()
    by_lang = {r["lang_code"]: r for r in trans_rows}
    chosen = by_lang.get(lang)
    used_lang = lang
    is_human_translated = False
    if chosen and chosen["review_status"] in ("human_reviewed", "published") and chosen["title"].strip():
        is_human_translated = True
    else:
        for fb in ("en", "ur", "bal"):
            if fb in by_lang and by_lang[fb]["title"].strip():
                chosen = by_lang[fb]
                used_lang = fb
                break
    return {
        "id": article_row["id"],
        "slug": article_row["slug"],
        "category_id": article_row["category_id"],
        "department_slug": article_row["department_slug"] if "department_slug" in article_row.keys() else "dept-01-lyari-history",
        "author_name": article_row["author_name"],
        "historical_period": article_row["historical_period"],
        "year_start": article_row["year_start"],
        "year_end": article_row["year_end"],
        "featured_image": article_row["featured_image"],
        "verification_label": article_row["verification_label"] if "verification_label" in article_row.keys() else "unverified",
        "status": article_row["status"],
        "is_featured": article_row["is_featured"],
        "is_demo": article_row["is_demo"],
        "views_count": article_row["views_count"],
        "published_at": article_row["published_at"],
        "title": chosen["title"] if chosen else article_row["slug"],
        "summary": chosen["summary"] if chosen else "",
        "content": chosen["content"] if chosen else "",
        "used_lang": used_lang,
        "is_human_translated": is_human_translated,
        "available_langs": [k for k, v in by_lang.items() if v["title"].strip()],
    }


def search_archive(
    query: str = "",
    category_slug: str = "",
    content_type: str = "all",
    location_q: str = "",
    year_q: str = "",
    lang_filter: str = "all",
    ui_lang: str = "en",
) -> list[dict]:
    """
    Search strictly across published archive records across all public departments.
    Never exposes private contributions or confidential Government Protection cases.
    """
    conn = get_db()
    results = []
    q_lower = (query or "").strip().lower()
    loc_lower = (location_q or "").strip().lower()
    year_str = (year_q or "").strip()

    def matches_text(*fields) -> bool:
        haystack = " ".join(str(f or "") for f in fields).lower()
        if q_lower and q_lower not in haystack:
            tokens = tokenize_query(q_lower)
            if not tokens or not any(tok in haystack for tok in tokens):
                return False
        if loc_lower and loc_lower not in haystack:
            return False
        if year_str and year_str not in haystack:
            return False
        return True

    # 1. Articles
    if content_type in ("all", "article"):
        sql = """
            SELECT a.*, c.slug AS cat_slug, c.name_en AS cat_en, c.name_ur AS cat_ur, c.name_bal AS cat_bal
            FROM articles a
            LEFT JOIN categories c ON a.category_id = c.id
            WHERE a.status = 'published'
        """
        params = []
        if category_slug:
            sql += " AND c.slug = ?"
            params.append(category_slug)
        for row in conn.execute(sql, params).fetchall():
            trans = conn.execute("SELECT * FROM article_translations WHERE article_id = ?", (row["id"],)).fetchall()
            if lang_filter != "all" and not any(t["lang_code"] == lang_filter and t["title"].strip() for t in trans):
                continue
            loc_art = get_article_localized(conn, row, ui_lang)
            all_text = [row["historical_period"], row["year_start"], row["year_end"], row["author_name"], row["cat_en"], row["cat_ur"], row["cat_bal"]]
            for t in trans:
                all_text.extend([t["title"], t["summary"], t["content"]])
            if matches_text(*all_text):
                cat_label, _, _ = pick_localized(row, "cat", ui_lang)
                results.append({
                    "type": "article",
                    "type_label": "Article",
                    "id": row["id"],
                    "title": loc_art["title"],
                    "summary": loc_art["summary"],
                    "url": f"/articles/{row['slug']}",
                    "meta": f"{cat_label or 'History'} • {row['historical_period']}",
                    "image": row["featured_image"],
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": loc_art["used_lang"],
                    "is_human_translated": loc_art["is_human_translated"],
                    "verification_label": loc_art["verification_label"],
                })

    # 2. Personalities
    if content_type in ("all", "personality") and not category_slug:
        for row in conn.execute("SELECT * FROM personalities WHERE status = 'published'").fetchall():
            if lang_filter == "ur" and not row["name_ur"].strip():
                continue
            if lang_filter == "bal" and not row["name_bal"].strip():
                continue
            if matches_text(row["name_en"], row["name_ur"], row["name_bal"], row["role_en"], row["role_ur"], row["role_bal"], row["biography_en"], row["biography_ur"], row["biography_bal"], row["era"]):
                name, ul, ht = pick_localized(row, "name", ui_lang)
                role, _, _ = pick_localized(row, "role", ui_lang)
                bio, _, _ = pick_localized(row, "biography", ui_lang)
                results.append({
                    "type": "personality",
                    "type_label": "Personality",
                    "id": row["id"],
                    "title": name,
                    "summary": bio[:200],
                    "url": f"/personalities#{row['slug']}",
                    "meta": f"{role} • {row['era']}",
                    "image": row["portrait_url"],
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": ul,
                    "is_human_translated": ht,
                    "verification_label": row["verification_label"],
                })

    # 3. Places
    if content_type in ("all", "place") and not category_slug:
        for row in conn.execute("SELECT * FROM places WHERE status = 'published'").fetchall():
            if lang_filter == "ur" and not row["name_ur"].strip():
                continue
            if lang_filter == "bal" and not row["name_bal"].strip():
                continue
            if matches_text(row["name_en"], row["name_ur"], row["name_bal"], row["area_en"], row["area_ur"], row["area_bal"], row["description_en"], row["description_ur"], row["description_bal"], row["era"]):
                name, ul, ht = pick_localized(row, "name", ui_lang)
                desc, _, _ = pick_localized(row, "description", ui_lang)
                area, _, _ = pick_localized(row, "area", ui_lang)
                results.append({
                    "type": "place",
                    "type_label": "Historical Place",
                    "id": row["id"],
                    "title": name,
                    "summary": desc[:200],
                    "url": f"/places#{row['slug']}",
                    "meta": f"{area} • {row['era']}",
                    "image": row["image_url"],
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": ul,
                    "is_human_translated": ht,
                    "verification_label": row["verification_label"],
                })

    # 4. Events
    if content_type in ("all", "event") and not category_slug:
        for row in conn.execute("SELECT * FROM events WHERE status = 'published' ORDER BY year ASC").fetchall():
            if matches_text(row["year"], row["date_label"], row["title_en"], row["title_ur"], row["title_bal"], row["description_en"], row["description_ur"], row["description_bal"], row["period"]):
                title, ul, ht = pick_localized(row, "title", ui_lang)
                desc, _, _ = pick_localized(row, "description", ui_lang)
                results.append({
                    "type": "event",
                    "type_label": "Timeline Event",
                    "id": row["id"],
                    "title": f"{row['year']} — {title}",
                    "summary": desc[:200],
                    "url": f"/timeline#event-{row['id']}",
                    "meta": row["date_label"] or str(row["year"]),
                    "image": "",
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": ul,
                    "is_human_translated": ht,
                    "verification_label": row["verification_label"],
                })

    # 5. Photos
    if content_type in ("all", "photo") and not category_slug:
        for row in conn.execute("SELECT * FROM photos WHERE status = 'published'").fetchall():
            if matches_text(row["title_en"], row["title_ur"], row["title_bal"], row["caption_en"], row["caption_ur"], row["caption_bal"], row["location_text"], row["year_taken"], row["photographer"], row["historical_context_en"]):
                title, ul, ht = pick_localized(row, "title", ui_lang)
                cap, _, _ = pick_localized(row, "caption", ui_lang)
                results.append({
                    "type": "photo",
                    "type_label": "Photo Archive",
                    "id": row["id"],
                    "title": title,
                    "summary": cap[:200],
                    "url": f"/photos#photo-{row['id']}",
                    "meta": f"{row['location_text']} • {row['year_taken']}",
                    "image": row["image_url"],
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": ul,
                    "is_human_translated": ht,
                    "verification_label": row["verification_label"],
                })

    # 6. Interviews
    if content_type in ("all", "interview") and not category_slug:
        for row in conn.execute("SELECT * FROM interviews WHERE status = 'published'").fetchall():
            if matches_text(row["interviewee_name"], row["location_text"], row["title_en"], row["title_ur"], row["title_bal"], row["summary_en"], row["summary_ur"], row["summary_bal"], row["transcript_en"], row["transcript_ur"], row["transcript_bal"]):
                title, ul, ht = pick_localized(row, "title", ui_lang)
                summ, _, _ = pick_localized(row, "summary", ui_lang)
                results.append({
                    "type": "interview",
                    "type_label": "Oral History",
                    "id": row["id"],
                    "title": title,
                    "summary": summ[:200],
                    "url": f"/oral-history#{row['slug']}",
                    "meta": f"{row['interviewee_name']} • {row['location_text']}",
                    "image": "",
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": ul,
                    "is_human_translated": ht,
                    "verification_label": row["verification_label"],
                })

    # 7. Documents
    if content_type in ("all", "document") and not category_slug:
        for row in conn.execute("SELECT * FROM documents WHERE status = 'published'").fetchall():
            if lang_filter != "all" and row["language_code"] != lang_filter:
                continue
            if matches_text(row["title_en"], row["title_ur"], row["title_bal"], row["author_name"], row["publication_year"], row["publisher"], row["description_en"], row["description_ur"], row["description_bal"], row["external_citation"]):
                title, ul, ht = pick_localized(row, "title", ui_lang)
                desc, _, _ = pick_localized(row, "description", ui_lang)
                results.append({
                    "type": "document",
                    "type_label": "Research Library",
                    "id": row["id"],
                    "title": title,
                    "summary": desc[:200],
                    "url": f"/literature#{row['slug']}",
                    "meta": f"{row['author_name']} • {row['publication_year']}",
                    "image": "",
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": ul,
                    "is_human_translated": ht,
                    "verification_label": row["verification_label"],
                })

    # 8. Heritage Buildings (Dept 02)
    if content_type in ("all", "building") and not category_slug:
        for row in conn.execute("SELECT * FROM heritage_buildings WHERE status = 'published'").fetchall():
            if matches_text(row["name_en"], row["name_ur"], row["name_bal"], row["location_text"], row["architectural_era"], row["description_en"], row["description_ur"], row["description_bal"], row["condition_report"]):
                name, ul, ht = pick_localized(row, "name", ui_lang)
                desc, _, _ = pick_localized(row, "description", ui_lang)
                results.append({
                    "type": "building",
                    "type_label": "Heritage Building",
                    "id": row["id"],
                    "title": name,
                    "summary": desc[:200],
                    "url": f"/departments/dept-02-heritage-buildings#{row['slug']}",
                    "meta": f"{row['location_text']} • Risk: {row['risk_level']}",
                    "image": row["image_url"],
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": ul,
                    "is_human_translated": ht,
                    "verification_label": row["verification_label"],
                })

    # 9. Historical Roads & Chowks (Dept 03)
    if content_type in ("all", "road") and not category_slug:
        for row in conn.execute("SELECT * FROM historical_roads WHERE status = 'published'").fetchall():
            if matches_text(row["current_name_en"], row["current_name_ur"], row["current_name_bal"], row["old_names"], row["area_text"], row["naming_history_en"], row["naming_history_ur"], row["naming_history_bal"], row["era"]):
                name, ul, ht = pick_localized(row, "current_name", ui_lang)
                hist, _, _ = pick_localized(row, "naming_history", ui_lang)
                results.append({
                    "type": "road",
                    "type_label": f"Historical {row['record_kind'].title()}",
                    "id": row["id"],
                    "title": name,
                    "summary": hist[:200],
                    "url": f"/departments/dept-03-historical-roads#{row['slug']}",
                    "meta": f"Old names: {row['old_names']}",
                    "image": row["image_url"],
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": ul,
                    "is_human_translated": ht,
                    "verification_label": row["verification_label"],
                })

    # 10. Football & Sports (Dept 04)
    if content_type in ("all", "sports") and not category_slug:
        for row in conn.execute("SELECT * FROM football_profiles WHERE status = 'published'").fetchall():
            if matches_text(row["name_en"], row["name_ur"], row["name_bal"], row["sport_type"], row["club_or_ground"], row["achievements_en"], row["achievements_ur"], row["achievements_bal"], row["era"]):
                name, ul, ht = pick_localized(row, "name", ui_lang)
                ach, _, _ = pick_localized(row, "achievements", ui_lang)
                results.append({
                    "type": "sports",
                    "type_label": f"Sports ({row['record_kind'].title()})",
                    "id": row["id"],
                    "title": name,
                    "summary": ach[:200],
                    "url": f"/departments/dept-04-football-sports#{row['slug']}",
                    "meta": f"{row['sport_type']} • {row['club_or_ground']}",
                    "image": row["image_url"],
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": ul,
                    "is_human_translated": ht,
                    "verification_label": row["verification_label"],
                })

    # 11. Political Research (Dept 05)
    if content_type in ("all", "political") and not category_slug:
        for row in conn.execute("SELECT * FROM political_records WHERE status = 'published'").fetchall():
            if matches_text(row["title_en"], row["title_ur"], row["title_bal"], row["era"], row["documented_facts_en"], row["documented_facts_ur"], row["documented_facts_bal"]):
                title, ul, ht = pick_localized(row, "title", ui_lang)
                facts, _, _ = pick_localized(row, "documented_facts", ui_lang)
                results.append({
                    "type": "political",
                    "type_label": "Political Research",
                    "id": row["id"],
                    "title": title,
                    "summary": facts[:200],
                    "url": f"/departments/dept-05-political-research#{row['slug']}",
                    "meta": f"{row['record_kind'].title()} • {row['era']}",
                    "image": "",
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": ul,
                    "is_human_translated": ht,
                    "verification_label": row["verification_label"],
                })

    # 12. Community Problems & Solutions (Dept 08)
    if content_type in ("all", "problem") and not category_slug:
        for row in conn.execute("SELECT * FROM community_problems WHERE status = 'published'").fetchall():
            if matches_text(row["title_en"], row["title_ur"], row["title_bal"], row["location_text"], row["description_en"], row["proposed_solution_en"], row["responsible_authority"]):
                title, ul, ht = pick_localized(row, "title", ui_lang)
                desc, _, _ = pick_localized(row, "description", ui_lang)
                results.append({
                    "type": "problem",
                    "type_label": "Community Issue",
                    "id": row["id"],
                    "title": title,
                    "summary": desc[:200],
                    "url": f"/departments/dept-08-community-problems#{row['slug']}",
                    "meta": f"{row['location_text']} • {row['follow_up_status']}",
                    "image": row["evidence_url"],
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": ul,
                    "is_human_translated": ht,
                    "verification_label": row["verification_label"],
                })

    # 13. Old vs Modern Comparisons (Dept 09)
    if content_type in ("all", "comparison") and not category_slug:
        for row in conn.execute("SELECT * FROM photo_comparisons WHERE status = 'published'").fetchall():
            if matches_text(row["title_en"], row["title_ur"], row["title_bal"], row["location_text"], row["road_or_building"], row["description_en"]):
                title, ul, ht = pick_localized(row, "title", ui_lang)
                desc, _, _ = pick_localized(row, "description", ui_lang)
                results.append({
                    "type": "comparison",
                    "type_label": "Old vs Modern Lyari",
                    "id": row["id"],
                    "title": title,
                    "summary": desc[:200],
                    "url": f"/old-vs-modern#{row['slug']}",
                    "meta": f"{row['location_text']} • {row['old_year']} vs {row['modern_year']}",
                    "image": row["old_image_url"],
                    "is_demo": bool(row["is_demo"]),
                    "used_lang": ul,
                    "is_human_translated": ht,
                    "verification_label": row["verification_label"],
                })

    conn.close()
    return results


def answer_heritage_question(question: str, ui_lang: str = "en") -> dict:
    """
    Strictly grounded AI Heritage Research Assistant.
    Searches ONLY published public archive records across departments.
    Never accesses private submissions or confidential Government Action Desk cases.
    Distinguishes documented facts from oral history and disputed/demo records.
    """
    strings = get_strings(ui_lang)
    q = (question or "").strip()
    if not q:
        return {
            "found": False,
            "answer": strings["ai_no_data"],
            "sources": [],
            "related_articles": [],
            "suggested_questions": get_suggested_questions(ui_lang),
            "llm_configured": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("OPENAI_API_KEY")),
        }

    tokens = tokenize_query(q)
    conn = get_db()
    scored_records = []

    def score_text(*fields) -> int:
        text = " ".join(str(f or "") for f in fields).lower()
        score = 0
        if q.lower() in text:
            score += 6
        matched_tokens = 0
        for t in tokens:
            if re.search(r"[a-z0-9]", t):
                if re.search(rf"\b{re.escape(t)}\b", text):
                    matched_tokens += 1
                    score += 2
            else:
                if t in text:
                    matched_tokens += 1
                    score += 2
        if score < 6 and len(tokens) >= 3 and matched_tokens < 2:
            return 0
        return score

    # Search published Articles
    for art in conn.execute("SELECT * FROM articles WHERE status = 'published'").fetchall():
        trans = conn.execute("SELECT * FROM article_translations WHERE article_id = ?", (art["id"],)).fetchall()
        texts = [art["historical_period"], art["author_name"]]
        for tr in trans:
            texts.extend([tr["title"], tr["summary"], tr["content"]])
        sc = score_text(*texts)
        if sc >= 2:
            loc = get_article_localized(conn, art, ui_lang)
            scored_records.append((
                sc,
                {
                    "type": "article",
                    "title": loc["title"],
                    "snippet": loc["summary"] or loc["content"][:240],
                    "url": f"/articles/{art['slug']}",
                    "is_demo": bool(art["is_demo"]),
                    "verification_label": loc["verification_label"],
                },
            ))

    # Search published Places
    for p in conn.execute("SELECT * FROM places WHERE status = 'published'").fetchall():
        sc = score_text(p["name_en"], p["name_ur"], p["name_bal"], p["area_en"], p["description_en"], p["description_ur"], p["description_bal"], p["era"])
        if sc >= 2:
            name, _, _ = pick_localized(p, "name", ui_lang)
            desc, _, _ = pick_localized(p, "description", ui_lang)
            scored_records.append((
                sc,
                {
                    "type": "place",
                    "title": name,
                    "snippet": desc,
                    "url": f"/places#{p['slug']}",
                    "is_demo": bool(p["is_demo"]),
                    "verification_label": p["verification_label"],
                },
            ))

    # Search published Personalities
    for per in conn.execute("SELECT * FROM personalities WHERE status = 'published'").fetchall():
        sc = score_text(per["name_en"], per["name_ur"], per["name_bal"], per["role_en"], per["role_ur"], per["role_bal"], per["biography_en"], per["biography_ur"], per["biography_bal"])
        if sc >= 2:
            name, _, _ = pick_localized(per, "name", ui_lang)
            bio, _, _ = pick_localized(per, "biography", ui_lang)
            scored_records.append((
                sc,
                {
                    "type": "personality",
                    "title": name,
                    "snippet": bio,
                    "url": f"/personalities#{per['slug']}",
                    "is_demo": bool(per["is_demo"]),
                    "verification_label": per["verification_label"],
                },
            ))

    # Search published Interviews
    for iv in conn.execute("SELECT * FROM interviews WHERE status = 'published'").fetchall():
        sc = score_text(iv["interviewee_name"], iv["location_text"], iv["title_en"], iv["title_ur"], iv["title_bal"], iv["summary_en"], iv["summary_ur"], iv["summary_bal"], iv["transcript_en"], iv["transcript_ur"], iv["transcript_bal"])
        if sc >= 2:
            title, _, _ = pick_localized(iv, "title", ui_lang)
            summ, _, _ = pick_localized(iv, "summary", ui_lang)
            scored_records.append((
                sc,
                {
                    "type": "interview",
                    "title": title,
                    "snippet": summ,
                    "url": f"/oral-history#{iv['slug']}",
                    "is_demo": bool(iv["is_demo"]),
                    "verification_label": "oral_history",
                },
            ))

    # Search published Timeline Events & Documents
    for ev in conn.execute("SELECT * FROM events WHERE status = 'published'").fetchall():
        sc = score_text(ev["year"], ev["title_en"], ev["title_ur"], ev["title_bal"], ev["description_en"], ev["description_ur"], ev["description_bal"])
        if sc >= 2:
            title, _, _ = pick_localized(ev, "title", ui_lang)
            desc, _, _ = pick_localized(ev, "description", ui_lang)
            scored_records.append((
                sc,
                {
                    "type": "event",
                    "title": f"{ev['year']}: {title}",
                    "snippet": desc,
                    "url": f"/timeline#event-{ev['id']}",
                    "is_demo": bool(ev["is_demo"]),
                    "verification_label": ev["verification_label"],
                },
            ))

    for doc in conn.execute("SELECT * FROM documents WHERE status = 'published'").fetchall():
        sc = score_text(doc["title_en"], doc["title_ur"], doc["title_bal"], doc["author_name"], doc["description_en"], doc["description_ur"], doc["description_bal"])
        if sc >= 2:
            title, _, _ = pick_localized(doc, "title", ui_lang)
            desc, _, _ = pick_localized(doc, "description", ui_lang)
            scored_records.append((
                sc,
                {
                    "type": "document",
                    "title": title,
                    "snippet": desc,
                    "url": f"/literature#{doc['slug']}",
                    "is_demo": bool(doc["is_demo"]),
                    "verification_label": doc["verification_label"],
                },
            ))

    # Search published Dept 02 Buildings, Dept 03 Roads, Dept 04 Sports, Dept 05 Political
    for b in conn.execute("SELECT * FROM heritage_buildings WHERE status = 'published'").fetchall():
        sc = score_text(b["name_en"], b["name_ur"], b["name_bal"], b["location_text"], b["description_en"], b["condition_report"])
        if sc >= 2:
            name, _, _ = pick_localized(b, "name", ui_lang)
            desc, _, _ = pick_localized(b, "description", ui_lang)
            scored_records.append((
                sc,
                {
                    "type": "building",
                    "title": name,
                    "snippet": desc,
                    "url": f"/departments/dept-02-heritage-buildings#{b['slug']}",
                    "is_demo": bool(b["is_demo"]),
                    "verification_label": b["verification_label"],
                },
            ))

    for rd in conn.execute("SELECT * FROM historical_roads WHERE status = 'published'").fetchall():
        sc = score_text(rd["current_name_en"], rd["current_name_ur"], rd["old_names"], rd["area_text"], rd["naming_history_en"])
        if sc >= 2:
            name, _, _ = pick_localized(rd, "current_name", ui_lang)
            hist, _, _ = pick_localized(rd, "naming_history", ui_lang)
            scored_records.append((
                sc,
                {
                    "type": "road",
                    "title": name,
                    "snippet": f"Old names: {rd['old_names']} — {hist}",
                    "url": f"/departments/dept-03-historical-roads#{rd['slug']}",
                    "is_demo": bool(rd["is_demo"]),
                    "verification_label": rd["verification_label"],
                },
            ))

    for sp in conn.execute("SELECT * FROM football_profiles WHERE status = 'published'").fetchall():
        sc = score_text(sp["name_en"], sp["name_ur"], sp["sport_type"], sp["club_or_ground"], sp["achievements_en"])
        if sc >= 2:
            name, _, _ = pick_localized(sp, "name", ui_lang)
            ach, _, _ = pick_localized(sp, "achievements", ui_lang)
            scored_records.append((
                sc,
                {
                    "type": "sports",
                    "title": name,
                    "snippet": ach,
                    "url": f"/departments/dept-04-football-sports#{sp['slug']}",
                    "is_demo": bool(sp["is_demo"]),
                    "verification_label": sp["verification_label"],
                },
            ))

    for pol in conn.execute("SELECT * FROM political_records WHERE status = 'published'").fetchall():
        sc = score_text(pol["title_en"], pol["title_ur"], pol["documented_facts_en"], pol["attributed_claims"])
        if sc >= 2:
            title, _, _ = pick_localized(pol, "title", ui_lang)
            facts, _, _ = pick_localized(pol, "documented_facts", ui_lang)
            scored_records.append((
                sc,
                {
                    "type": "political",
                    "title": title,
                    "snippet": facts,
                    "url": f"/departments/dept-05-political-research#{pol['slug']}",
                    "is_demo": bool(pol["is_demo"]),
                    "verification_label": pol["verification_label"],
                },
            ))

    scored_records.sort(key=lambda item: item[0], reverse=True)
    top_matches = [item[1] for item in scored_records[:5]]

    related_articles = []
    for art in conn.execute("SELECT * FROM articles WHERE status = 'published' ORDER BY is_featured DESC, views_count DESC LIMIT 3").fetchall():
        loc = get_article_localized(conn, art, ui_lang)
        related_articles.append({"title": loc["title"], "url": f"/articles/{art['slug']}"})
    conn.close()

    if not top_matches:
        return {
            "found": False,
            "answer": strings["ai_no_data"],
            "sources": [],
            "related_articles": related_articles,
            "suggested_questions": get_suggested_questions(ui_lang),
            "llm_configured": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("OPENAI_API_KEY")),
        }

    if ui_lang == "ur":
        intro = "لیاری ہیریٹیج کے شائع شدہ اور منظور شدہ آرکائیو ریکارڈز کی بنیاد پر دستیاب معلومات درج ذیل ہیں:\n\n"
    elif ui_lang == "bal":
        intro = "لیاری میراث ءِ شنگ بوتگیں ءُ منّ اتگیں آرکائیو ریکارڈانی بنیاد ءَ دست کپتگیں حال اے وڑ انت:\n\n"
    else:
        intro = "Based strictly on published records in the Lyari Heritage archive (verification status noted per record):\n\n"

    bullets = []
    for m in top_matches:
        ver_key = f"ver_{m.get('verification_label', 'unverified')}"
        ver_label = strings.get(ver_key, m.get("verification_label", "unverified"))
        demo_tag = f" | {strings['demo_badge']}" if m["is_demo"] else ""
        bullets.append(f"• {m['title']} [{ver_label}{demo_tag}]: {m['snippet']}")

    return {
        "found": True,
        "answer": intro + "\n\n".join(bullets),
        "sources": [{"title": m["title"], "url": m["url"], "type": m["type"], "is_demo": m["is_demo"], "verification_label": m["verification_label"]} for m in top_matches],
        "related_articles": related_articles,
        "suggested_questions": get_suggested_questions(ui_lang),
        "llm_configured": bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("OPENAI_API_KEY")),
    }


def get_suggested_questions(lang: str) -> list[str]:
    if lang == "ur":
        return [
            "لیاری کے ابتدائی ساحلی محلے کیسے آباد ہوئے؟",
            "بلوچ چوک اور چاکیواڑہ روڈ کی تاریخی اہمیت کیا ہے؟",
            "ڈینسو روڈ کی تاریخی عمارات اور تحفظ پر کیا ریکارڈ ہے؟",
            "لیاری میں فٹ بال اور باکسنگ کی تاریخ پر کیا ریکارڈ موجود ہے؟",
        ]
    if lang == "bal":
        return [
            "لیاری ءِ اولی میتگ چوں آباد بوتگ انت؟",
            "بلوچ چوک ءُ چاکیواڑہ ءِ باروا چے ریکارڈ ہست؟",
            "لیاری ءَ بلوچی ساز، لیوا ءُ چاپ ءِ دودمان چے انت؟",
            "لیاری ءَ فٹ بال ءُ باکسنگ ءِ باروا چے حال دست کپ ایت؟",
        ]
    return [
        "What do archive records say about Lyari's coastal roots and early neighborhoods?",
        "Tell me about Baloch Chowk, Chakiwara Road, and Denso Road.",
        "What heritage buildings and preservation records exist in the archive?",
        "How are grassroots football and boxing documented in the archive?",
    ]
