from werkzeug.security import generate_password_hash
from db import get_db, init_db, utc_now


def seed_database(force: bool = False) -> None:
    init_db()
    conn = get_db()
    now = utc_now()

    # 1. Languages
    languages = [
        ("en", "English", "English", "ltr", 1),
        ("ur", "Urdu", "اردو", "rtl", 1),
        ("bal", "Balochi", "بلوچی", "rtl", 1),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO languages (code, name, native_name, direction, is_active) VALUES (?, ?, ?, ?, ?)",
        languages,
    )

    # 2. Site Settings
    settings = [
        ("project_name", "LYARI HERITAGE", now),
        ("tagline", "Every Street Has a Story. Every Building Has a History. Every Talent Deserves Recognition.", now),
        ("founder_organization", "Mehir Ghar Lyari", now),
        ("project_director", "Mehir Ghar Lyari", now),
        ("super_admin_name", "Orangzaib Baloch", now),
        ("official_email", "orangzaibjan11@gmail.com", now),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO site_settings (setting_key, setting_value, updated_at) VALUES (?, ?, ?)",
        settings,
    )

    # 3. Users (RBAC — Development accounts only; remove or rotate via env in production)
    users = [
        ("admin", "admin@lyariheritage.org", generate_password_hash("Admin@Lyari2026"), "super_admin", "Orangzaib Baloch (Super Admin)", "Super Admin — LYARI HERITAGE.", "all", 1, now),
        ("orangzaib", "orangzaibjan11@gmail.com", generate_password_hash("Admin@Lyari2026"), "super_admin", "Orangzaib Baloch", "Super Admin, Sports Researcher, and Political Researcher.", "all", 1, now),
        ("mehirghar", "director@mehirghar.org", generate_password_hash("Director@Lyari2026"), "founder_director", "Mehir Ghar Lyari", "Founder Organization & Project Director.", "all", 1, now),
        ("editor", "editor@lyariheritage.org", generate_password_hash("Editor@Lyari2026"), "editor", "Senior Multilingual Editor (Demo)", "Manages English, Urdu, and Balochi editorial records.", "all", 1, now),
        ("reviewer", "reviewer@lyariheritage.org", generate_password_hash("Reviewer@Lyari2026"), "editorial_reviewer", "Amjid Bulaidi (Editorial Reviewer)", "Editorial Reviewer.", "dept-01-lyari-history,dept-02-heritage-buildings,dept-05-political-research", 1, now),
        ("surveyor", "surveyor@lyariheritage.org", generate_password_hash("Survey@Lyari2026"), "field_surveyor", "Fahim Shad (Field Surveyor)", "Field Surveyor.", "dept-02-heritage-buildings,dept-03-historical-roads,dept-08-community-problems", 1, now),
        ("cultural_lead", "culture@lyariheritage.org", generate_password_hash("Culture@Lyari2026"), "cultural_researcher", "Parveen Naaz (Cultural Researcher)", "Cultural Researcher.", "dept-06-culture,dept-07-writers-poets-artists", 1, now),
        ("researcher", "researcher@lyariheritage.org", generate_password_hash("Reader@Lyari2026"), "contributor", "Guest Researcher (Demo)", "Registered researcher account for bookmarks and submissions.", "", 1, now),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO users (username, email, password_hash, role, full_name, bio, assigned_departments, is_active, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        users,
    )

    editor_row = conn.execute("SELECT id FROM users WHERE username='editor'").fetchone()
    admin_row = conn.execute("SELECT id FROM users WHERE username='admin'").fetchone()
    editor_id = editor_row["id"] if editor_row else 1
    admin_id = admin_row["id"] if admin_row else 1

    # 4. All 13 Independent Research Departments
    departments = [
        ("DEPT-01", "dept-01-lyari-history", "Lyari History", "تاریخِ لیاری", "لیاری ءِ راجدپتر", "Historical articles, timelines, historical events, personalities, newspapers, historical documents, and oral history.", "تاریخی مضامین، ٹائم لائن، واقعات، شخصیات، اخبارات اور تاریخی دستاویزات۔", "راجدپتری نبشتانک، وھد ءِ لیک، شخصیت ءُ کوھنیں دستاویز۔", "Heritage Research Team", "landmark", 1, 1),
        ("DEPT-02", "dept-02-heritage-buildings", "Heritage Buildings Protection", "تاریخی عمارات کا تحفظ", "تاریخی ماڑیانی پہریزگ", "Old buildings, historical architecture, building photographs, condition reports, risk assessments, and preservation cases.", "قدیم عمارات، تاریخی فن تعمیر، تصاویر، حالت کی رپورٹس اور تحفظ کے کیسز۔", "کوھنیں ماڑی، گدان ءُ معماری، اکس، حال ءِ رپورٹ ءُ پہریزگ ءِ کیس۔", "Field Surveyor & Researchers", "building", 1, 2),
        ("DEPT-03", "dept-03-historical-roads", "Historical Roads & Chowks", "تاریخی سڑکیں اور چوک", "تاریخی سڑک ءُ چوک", "Old and current road names, historical chowks, naming history, historical photographs, and identity preservation.", "پرانے اور موجودہ سڑکوں کے نام، تاریخی چوک، ناموں کی تاریخ اور شناخت کا تحفظ۔", "سڑکانی کوھنیں ءُ نوکیں نام، چوک، نام ءِ راجدپتر ءُ پجار ءِ پہریزگ۔", "Field Surveyor & Researchers", "road", 1, 3),
        ("DEPT-04", "dept-04-football-sports", "Football & Sports", "فٹ بال اور کھیل", "فٹ بال ءُ لیب", "Legendary footballers, emerging players, clubs, tournaments, grounds, achievements, statistics, and football history.", "نامور فٹ بالرز، ابھرتے کھلاڑی، کلب، ٹورنامنٹس، میدان، اعداد و شمار اور کھیلوں کی تاریخ۔", "نامداریں فٹ بالر، نوکیں لیبی، کلب، ٹورنامنٹ، میدان ءُ شماریات۔", "Orangzaib Baloch (Sports Researcher)", "trophy", 1, 4),
        ("DEPT-05", "dept-05-political-research", "Political Research", "سیاسی تحقیق", "سیاسی پٹ ءُ پول", "Historical political parties, political personalities, movements, policies, historical documents, and neutral research.", "تاریخی سیاسی جماعتیں، سیاسی شخصیات، تحریکیں، پالیسیاں اور غیر جانبدار تحقیق۔", "راجدپتری سیاسی گل، شخصیت، تحریک، پالیسی ءُ بے نیمگیں پٹ ءُ پول۔", "Orangzaib Baloch (Political Researcher)", "scale", 1, 5),
        ("DEPT-06", "dept-06-culture", "Culture & Traditions", "ثقافت اور روایات", "دود ءُ ربیدگ", "Balochi, Lyari, and Karachi culture, music, dance, languages, art, food, festivals, and traditions.", "بلوچی، لیاری اور کراچی کی ثقافت، موسیقی، رقص، زبانیں، فن، پکوان اور تہوار۔", "بلوچی، لیاری ءُ کراچی ءِ دودمان، ساز ءُ زیمل، ناچ، زبان، ورگ ءُ مراگش۔", "Parveen Naaz (Cultural Researcher)", "sparkles", 1, 6),
        ("DEPT-07", "dept-07-writers-poets-artists", "Writers, Poets & Artists", "مصنفین، شعراء اور فنکار", "نبشتہ کار، شاعر ءُ ازمکار", "Writers, poets, books, musicians, artists, publications, interviews, and literary contributions.", "مصنفین، شعراء، کتابیں، موسیقار، فنکار، مطبوعات اور ادبی خدمات۔", "نبشتہ کار، شاعر، کتاب، سازندہ، ازمکار ءُ لبزانکی کار۔", "Cultural & Literary Researchers", "feather", 1, 7),
        ("DEPT-08", "dept-08-community-problems", "Community Problems & Solutions", "عوامی مسائل اور حل", "چاگردی جیڑہ ءُ حل", "Document community problems, locations, photographs, evidence, proposed solutions, responsible authorities, and follow-ups.", "سماجی مسائل، مقامات، تصاویر، شواہد، مجوزہ حل اور متعلقہ حکام تک پیروی۔", "میتگی جیڑہ، جاگہ، اکس، ثبوت، حل ءُ زمہ دار ادارہ۔", "Field Surveyor & Civic Team", "alert", 1, 8),
        ("DEPT-09", "dept-09-old-vs-modern", "Old Lyari vs Modern Lyari", "قدیم لیاری بمقابلہ جدید لیاری", "کوھنیں لیاری ءُ نوکیں لیاری", "Historical and modern photographs, before-and-after comparisons, historical maps, and location comparisons.", "قدیم و جدید تصاویر، پہلے اور بعد کا موازنہ، تاریخی نقشے اور مقامات کا تقابل۔", "کوھنیں ءُ نوکیں اکس، پیسر ءُ رند ءِ دیم پہ دیم چارگ ءُ نقشہ۔", "Archive Visual Team", "layers", 1, 9),
        ("DEPT-10", "dept-10-oral-history", "Oral History", "زبانی تاریخ", "زبان زدیں تاریخ", "Interview profiles, audio, video, transcripts, translations, and informed consent records.", "انٹرویو پروفائلز، آڈیو، ویڈیو، ٹرانسکرپٹس، تراجم اور اجازت نامے۔", "گپ ءُ تران، توار، تامر، نبشتانک، رجانک ءُ منّانک نامہ۔", "Oral History Team", "mic", 1, 10),
        ("DEPT-11", "dept-11-research-library", "Research Library", "تحقیقی کتب خانہ", "پٹ ءُ پولی کتابجاہ", "Books, newspapers, research papers, historical documents, maps, notifications, photographs, and PDFs.", "کتب، اخبارات، تحقیقی مقالے، تاریخی دستاویزات، نقشے، اعلامیے اور پی ڈی ایف۔", "کتاب، روتاک، پٹ ءُ پولی کاگد، نقشہ، جار ءُ پی ڈی ایف۔", "Library & Editorial Desk", "book", 1, 11),
        ("DEPT-12", "dept-12-heritage-map", "Interactive Heritage Map", "انٹرایکٹو ورثہ نقشہ", "میراث ءِ نقشہ", "Historical buildings, roads, chowks, football grounds, cultural locations, and community issues on an interactive map.", "انٹرایکٹو نقشے پر تاریخی عمارات، سڑکیں، چوک، فٹ بال گراؤنڈز اور ثقافتی مقامات۔", "تاریخی ماڑی، سڑک، چوک، فٹ بال میدان ءُ دودمانی جاگہ نقشہ ءِ سرا۔", "Field Surveyor & GIS Desk", "map-pin", 1, 12),
        ("DEPT-13", "dept-13-government-protection", "Government Protection & Action Desk", "حکومتی تحفظ و ایکشن ڈیسک", "سرکاری پہریزگ ءُ ایکشن ڈیسک", "Heritage protection cases, government applications, official correspondence, inspections, responses, and follow-ups.", "تاریخی ورثے کے تحفظ کے کیسز، سرکاری درخواستیں، خط و کتابت، معائنے اور فالو اپ۔", "میراث ءِ پہریزگ ءِ کیس، سرکاری عرضی، نمدی، معائنہ ءُ پسّو۔", "Super Admin & Project Director", "shield", 0, 13),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO departments (code, slug, name_en, name_ur, name_bal, description_en, description_ur, description_bal, lead_role, icon, is_public, sort_order)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        departments,
    )

    # 5. Team Members (Preserving exact spelling variations — no invented bios/photos/contact info)
    if conn.execute("SELECT COUNT(*) FROM team_members").fetchone()[0] == 0:
        team_members = [
            ("Mehir Ghar Lyari", "Founder Organization / Project Director", "Leadership", "", "All 13 Departments (Project Oversight & Institutional Collaboration)", "", None, 1, 1, now),
            ("Orangzaib Baloch", "Super Admin", "Leadership", "", "All 13 Departments, Sports Research (Dept 04), Political Research (Dept 05)", "orangzaibjan11@gmail.com", admin_id, 1, 2, now),
            ("Parveen Naaz", "Heritage Researcher & Cultural Researcher", "Heritage Research Team", "", "Dept 01 (Lyari History), Dept 06 (Culture), Dept 07 (Writers, Poets & Artists)", "", None, 1, 3, now),
            ("Fahaim Shad", "Heritage Researcher", "Heritage Research Team", "Spelling variant preserved separately from Fahim Shad", "Dept 01 (Lyari History), Dept 02 (Heritage Buildings)", "", None, 1, 4, now),
            ("Fahim Shad", "Field Surveyor", "Field Survey", "Spelling variant preserved separately from Fahaim Shad", "Dept 02 (Buildings), Dept 03 (Roads & Chowks), Dept 08 (Community Problems), Dept 12 (Map)", "", None, 1, 5, now),
            ("Zarkhan Baloch", "Heritage Researcher & Editorial Reviewer", "Heritage Research Team", "", "Dept 01 (Lyari History), Editorial Review Queue", "", None, 1, 6, now),
            ("Amjid Buladi", "Heritage Researcher", "Heritage Research Team", "Spelling variant preserved separately from Amjid Bulaidi", "Dept 01 (Lyari History), Dept 11 (Research Library)", "", None, 1, 7, now),
            ("Amjid Bulaidi", "Editorial Reviewer", "Editorial Review Board", "Spelling variant preserved separately from Amjid Buladi", "Editorial Verification & Publication Review", "", None, 1, 8, now),
            ("Nouroz Ghani", "Public Contributor", "Public Contributors", "", "Community Stories, Photographs & Oral Heritage Contributions", "", None, 1, 9, now),
            ("Naz Barakzai", "Public Contributor", "Public Contributors", "", "Community Stories, Cultural Documentation & Contributions", "", None, 1, 10, now),
        ]
        conn.executemany(
            """
            INSERT INTO team_members (display_name, role_title, team_group, aliases, assigned_departments, official_email, user_id, is_active, sort_order, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            team_members,
        )

    # 6. Categories
    categories = [
        ("history-origins", "History & Settlements", "تاریخ اور آبادکاری", "راجدپتر ءُ آبادی", "Origins, coastal neighborhoods, municipal milestones, and documented urban history of Lyari.", "لیاری کی ابتدا، ساحلی بستیاں، بلدیاتی تاریخ اور دستاویزی واقعات۔", "لیاری ءِ بنچک، زرءِ کش ءِ میتگ ءُ نبشتہ بوتگیں راجدپتر۔", "landmark", 1),
        ("culture-traditions", "Culture & Traditions", "ثقافت اور روایات", "دود ءُ ربیدگ", "Balochi music, Lewa & Chaap, embroidery, cuisine, festivals, and communal hospitality.", "بلوچی موسیقی، لیوا اور چاپ، کڑھائی، پکوان، تہوار اور روایتی مہمان نوازی۔", "بلوچی ساز ءُ زیمل، لیوا ءُ چاپ، دوچ ءُ ریشم، ورگ ءُ دودمانی مہر۔", "sparkles", 2),
        ("sports-legacy", "Football & Boxing", "فٹ بال اور باکسنگ", "فٹ بال ءُ باکسنگ", "Neighborhood football clubs, boxing gyms, and community sporting spirit in Lyari.", "لیاری کے مقامی فٹ بال کلب، باکسنگ جم اور کھیلوں کی روایت۔", "لیاری ءِ فٹ بال کلب، باکسنگ اکھاڑہ ءُ لیب ءِ دود۔", "trophy", 3),
        ("literature-press", "Literature & Press", "ادب اور صحافت", "لبزانک ءُ روتاک", "Balochi and Urdu poetry, literary circles, magazines, and historical newspapers.", "بلوچی و اردو شاعری، ادبی حلقے، رسائل اور تاریخی اخبارات۔", "بلوچی ءُ اردو شاعری، لبزانکی دیوان ءُ کوھنیں روتاک۔", "book", 4),
        ("social-history", "Education & Social Work", "تعلیم اور سماجی خدمات", "وانگ ءُ سماجی کار", "Schools, community libraries, welfare trusts, and civic solidarity.", "اسکول، عوامی کتب خانے، فلاحی ادارے اور سماجی یکجہتی۔", "وانگجاہ، لس کتابجاہ ءُ چاگردی کمک۔", "users", 5),
        ("architecture-places", "Neighborhoods & Architecture", "محلے اور فن تعمیر", "میتگ ءُ گدان", "Historic squares, wooden balconies, sandstone facades, and market lanes.", "تاریخی چوک، لکڑی کے جھروکے، پتھر کی عمارتیں اور بازار۔", "تاریخی چوک، دار ءِ بالکونی، سنگ ءِ ماڑی ءُ بازار۔", "map-pin", 6),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO categories (slug, name_en, name_ur, name_bal, description_en, description_ur, description_bal, icon, sort_order)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        categories,
    )

    cat_map = {r["slug"]: r["id"] for r in conn.execute("SELECT id, slug FROM categories").fetchall()}

    # 7. Places
    places = [
        (
            "baloch-chowk", "dept-03-historical-roads", "chowk",
            "Baloch Chowk", "بلوچ چوک", "بلوچ چوک",
            "Central Lyari, Karachi", "وسطی لیاری، کراچی", "میانی لیاری، کراچی",
            "[Demo Archive Entry] Baloch Chowk is one of Lyari's well-known civic intersections and social gathering points. Historically flanked by teahouses, small bookstalls, and neighborhood clubs, it serves as an everyday crossroads for residents, commuters, and cultural discussions.",
            "[ڈیمو آرکائیو اندراج] بلوچ چوک لیاری کے معروف سماجی اور شہری چوراہوں میں سے ایک ہے۔ چائے خانوں، کتابوں کے اسٹالز اور مقامی کلبوں سے گھرا یہ مقام مقامی باشندوں اور ثقافتی گفتگو کا اہم مرکز رہا ہے۔",
            "[ڈیمو آرکائیو] بلوچ چوک لیاری ءِ نامداریں چوک ءُ دیوان جاگہاں چہ یکے۔ چائے خانہ، کتابانی دکان ءُ کلبانی کر ءَ اے چوک مردمانی نندگ ءُ گپ ءُ تران ءِ بنجاھ اِنت۔",
            24.8692, 66.9946, "19th – 21st Century", "/static/images/archive-square.jpg", "partially_verified", "published", 1, 1, now
        ),
        (
            "chakiwara", "dept-03-historical-roads", "road",
            "Chakiwara", "چاکیواڑہ", "چاکیواڑہ",
            "Chakiwara Road, Lyari", "چاکیواڑہ روڈ، لیاری", "چاکیواڑہ روڈ، لیاری",
            "[Demo Archive Entry] Chakiwara is among Lyari's oldest residential and commercial quarters, known for its vibrant street markets, artisan workshops, historic mosques, and dense community ties stretching back generations.",
            "[ڈیمو آرکائیو اندراج] چاکیواڑہ لیاری کے قدیم ترین رہائشی اور تجارتی علاقوں میں شامل ہے، جو اپنے روایتی بازاروں، دستکاریوں اور صدیوں پرانی سماجی روایات کی وجہ سے جانا جاتا ہے۔",
            "[ڈیمو آرکائیو] چاکیواڑہ لیاری ءِ کوھنیں میتگ ءُ بازاراں چہ یکے کہ وتی دستکاری، دکان ءُ مردمانی ہمساھگی مہر ءِ سبب ءَ زانگ بیت۔",
            24.8664, 66.9968, "19th – 21st Century", "/static/images/hero-lyari.jpg", "partially_verified", "published", 1, 1, now
        ),
        (
            "denso-road", "dept-03-historical-roads", "road",
            "Denso Road (Lyari)", "ڈینسو روڈ (لیاری)", "ڈینسو روڈ (لیاری)",
            "Baghdadi / Denso Road Corridor", "بغدادی / ڈینسو روڈ", "بغدادی / ڈینسو روڈ",
            "[Demo Archive Entry] Denso Road connects historic commercial lanes near Baghdadi and Lea Market, preserving fragments of early twentieth-century stone facades, timber balconies, and neighborhood trade.",
            "[ڈیمو آرکائیو اندراج] ڈینسو روڈ بغدادی اور لی مارکیٹ کے قریب تاریخی تجارتی گزرگاہوں کو جوڑتی ہے جہاں بیسویں صدی کے اوائل کے پتھریلے طرز تعمیر کے آثار ملتے ہیں۔",
            "[ڈیمو آرکائیو] ڈینسو روڈ بغدادی ءُ لی مارکیٹ ءِ نزیک ءَ یک کوھنیں تجارتی راھے کہ آہودا سنگ ءُ دار ءِ کوھنیں ماڑیانی نشان پشت کپتگ انت۔",
            24.8618, 66.9951, "Early 20th Century", "/static/images/archive-square.jpg", "partially_verified", "published", 1, 1, now
        ),
        (
            "baghdadi-ground", "dept-04-football-sports", "football_ground",
            "Baghdadi & Kakri Ground Area", "بغدادی اور کاکری گراؤنڈ", "بغدادی ءُ کاکری گراؤنڈ",
            "Baghdadi, Lyari", "بغدادی، لیاری", "بغدادی، لیاری",
            "[Demo Archive Entry] Baghdadi and its neighboring grounds have long been synonymous with Lyari's grassroots football culture, hosting community tournaments and evening training sessions across generations.",
            "[ڈیمو آرکائیو اندراج] بغدادی اور اس کے متصل میدان طویل عرصے سے لیاری کے مقامی فٹ بال کلچر کی پہچان رہے ہیں، جہاں مقامی ٹورنامنٹس اور شام کی مشقیں ہوتی رہی ہیں۔",
            "[ڈیمو آرکائیو] بغدادی ءُ آئی ءِ میدان لیاری ءِ فٹ بال ءِ دود ءِ دل اَنت کہ ہمودا نسل در نسل لیب ءُ ٹورنامنٹ بوتگ انت۔",
            24.8648, 66.9895, "20th – 21st Century", "/static/images/archive-football.jpg", "partially_verified", "published", 1, 1, now
        ),
        (
            "kalakot-quarter", "dept-06-culture", "cultural_place",
            "Kalakot", "کلاکوٹ", "کلاکوٹ",
            "Northern Lyari", "شمالی لیاری", "شمال لیاری",
            "[Demo Archive Entry] Kalakot is a historic residential quarter along the Lyari riverbed corridor, featuring community boxing clubs, literary tea spots, and closely knit neighborhood lanes.",
            "[ڈیمو آرکائیو اندراج] کلاکوٹ لیاری ندی کے کنارے آباد ایک تاریخی محلہ ہے جو مقامی باکسنگ کلبوں، ادبی بیٹھکوں اور باہمی ربط رکھنے والی گلیوں کے لیے معروف ہے۔",
            "[ڈیمو آرکائیو] کلاکوٹ لیاری کور ءِ کش ءَ یک کوھنیں میتگے کہ ہمودا باکسنگ کلب ءُ لبزانکی دیوان نامدار انت۔",
            24.8732, 66.9912, "20th – 21st Century", "/static/images/hero-lyari.jpg", "partially_verified", "published", 0, 1, now
        ),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO places (slug, department_slug, map_category, name_en, name_ur, name_bal, area_en, area_ur, area_bal, description_en, description_ur, description_bal, latitude, longitude, era, image_url, verification_label, status, is_featured, is_demo, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        places,
    )
    place_map = {r["slug"]: r["id"] for r in conn.execute("SELECT id, slug FROM places").fetchall()}

    # 8. Articles + Human-Reviewed Translations
    articles_data = [
        {
            "slug": "origins-and-coastal-settlements-of-lyari",
            "category": "history-origins",
            "department_slug": "dept-01-lyari-history",
            "author_name": "Archive Editorial Desk (Demo)",
            "period": "18th – Early 20th Century",
            "year_start": 1720,
            "year_end": 1940,
            "image": "/static/images/hero-lyari.jpg",
            "verification_label": "partially_verified",
            "is_featured": 1,
            "translations": {
                "en": (
                    "Coastal Roots & Early Neighborhoods of Lyari (Demo Overview)",
                    "An introductory overview of Lyari's coastal geography along the Lyari River and how diverse fishing, trading, and artisan communities shaped its early quarters.",
                    "Located near Karachi's historic harbor and along the seasonal Lyari River, Lyari grew as one of the city's earliest inhabited zones. Long before modern municipal boundaries, coastal fishing settlements and overland trade routes brought Balochi, Sindhi, Kutchi, Makrani, and other communities together.\n\n[Demo Note] Specific municipal records, nineteenth-century census charts, and harbor gazetteers are being catalogued by archive contributors. Each neighborhood—from Chakiwara and Baghdadi to Kalakot and Khadda—retains distinct oral histories and architectural traces.",
                    "published"
                ),
                "ur": (
                    "لیاری کی ساحلی جڑیں اور ابتدائی بستیاں (ڈیمو جائزہ)",
                    "لیاری ندی اور کراچی کی قدیم بندرگاہ کے قریب آباد ہونے والی بستیوں اور متنوع برادریوں کا تعارفی جائزہ۔",
                    "کراچی کی تاریخی بندرگاہ اور موسمی لیاری ندی کے کنارے واقع لیاری شہر کے قدیم ترین آباد علاقوں میں سے ایک ہے۔ جدید بلدیاتی حدود سے پہلے ہی ماہی گیروں کی بستیوں اور تجارتی راستوں نے بلوچی، سندھی، کچھی، مکرانی اور دیگر برادریوں کو یہاں یکجا کیا۔\n\n[ڈیمو نوٹ] مخصوص بلدیاتی ریکارڈ اور انیسویں صدی کی دستاویزات کو آرکائیو کے محققین مرتب کر رہے ہیں۔",
                    "published"
                ),
                "bal": (
                    "لیاری ءِ زرءِ بنچک ءُ اولی میتگ (ڈیمو چمشانک)",
                    "لیاری کور ءُ کراچی ءِ بندر ءِ کش ءَ اولی میتگ ءُ جتا جتائیں برادریانی یاتانی بنچکی حال۔",
                    "کراچی ءِ کوھنیں بندر ءُ لیاری کور ءِ کش ءَ لیاری شہر ءِ دُرستاں چہ کوھنیں میتگاں چہ یکے۔ چہ نوکیں بلدیاتی حدّاں پیسر زر ءِ ماہیگ گر ءُ سوداگری راھاں بلوچی، سندھی، کچھی ءُ مکرانی مردماں اے جاگہ ءَ ہوار بستگ۔\n\n[ڈیمو حال] راستیں سرکاری دستاویز ءُ انیسویں صدی ءِ ریکارڈ آرکائیو ءِ کارکناں گیش ءُ گیوار کنگ ءَ انت۔",
                    "published"
                ),
            },
        },
        {
            "slug": "balochi-music-lewa-and-cultural-traditions",
            "category": "culture-traditions",
            "department_slug": "dept-06-culture",
            "author_name": "Parveen Naaz (Cultural Desk Demo)",
            "period": "Living Heritage",
            "year_start": 1900,
            "year_end": 2026,
            "image": "/static/images/archive-square.jpg",
            "verification_label": "partially_verified",
            "is_featured": 1,
            "translations": {
                "en": (
                    "Balochi Music, Lewa, Chaap & Everyday Traditions in Lyari (Demo Overview)",
                    "Exploring communal rhythms, traditional dress, Balochi poetry gatherings, and culinary heritage across Lyari's neighborhoods.",
                    "Cultural life in Lyari blends Balochi pastoral and coastal heritage with Karachi's urban crossroads. Traditional dances such as Chaap and rhythmic Lewa performances mark weddings, Eid celebrations, and neighborhood festivals.\n\n[Demo Note] Alongside music, intricate Balochi needlework (Doch), traditional hospitality around saffron and cardamom tea, and local coastal cuisine remain vital markers of identity. Detailed ethnomusicological recordings will be linked as verified contributions arrive.",
                    "published"
                ),
                "ur": (
                    "لیاری میں بلوچی موسیقی، لیوا، چاپ اور عوامی روایات (ڈیمو جائزہ)",
                    "لیاری کے محلوں میں اجتماعی تال، روایتی ملبوسات، بلوچی مشاعروں اور پکوان کی ثقافت کا تعارف۔",
                    "لیاری کی ثقافتی زندگی بلوچی ساحلی روایات اور کراچی کے شہری رنگوں کا حسین امتزاج ہے۔ شادیوں، عید اور علاقائی تقاریب میں چاپ اور لیوا کے رقص صدیوں سے عوامی خوشی کا اظہار ہیں۔\n\n[ڈیمو نوٹ] موسیقی کے ساتھ ساتھ باریک بلوچی کڑھائی (دوچ)، قہوہ خانوں کی مہمان نوازی اور ساحلی پکوان مقامی شناخت کا اہم حصہ ہیں۔",
                    "published"
                ),
                "bal": (
                    "لیاری ءَ بلوچی ساز، لیوا، چاپ ءُ دودمان (ڈیمو چمشانک)",
                    "لیاری ءِ میتگاں ساز ءُ زیمل، بلوچی دوچ، دیوان ءُ دودمانی ورگانی پجار۔",
                    "لیاری ءِ دودمانی زند بلوچی زر ءُ میدانی روایاتانی یک سوھبیں گندگے۔ چاپ ءُ لیوا ءِ ناچ ءُ ساز سور، عید ءُ میتگی مراگشاں زندگ انت۔\n\n[ڈیمو حال] ساز ءِ ہوار بلوچی دوچ، چاہ خانہانی مہمان داری ءُ زر ءِ ورگ لیاری ءِ پجار انت۔",
                    "published"
                ),
            },
        },
        {
            "slug": "grassroots-football-and-boxing-heritage",
            "category": "sports-legacy",
            "department_slug": "dept-04-football-sports",
            "author_name": "Orangzaib Baloch (Sports Desk Demo)",
            "period": "Mid-20th Century – Present",
            "year_start": 1950,
            "year_end": 2026,
            "image": "/static/images/archive-football.jpg",
            "verification_label": "partially_verified",
            "is_featured": 1,
            "translations": {
                "en": (
                    "Grassroots Football & Boxing Culture in Lyari (Demo Overview)",
                    "How neighborhood grounds, volunteer coaches, and youth clubs turned Lyari into a powerhouse of Pakistani football and boxing.",
                    "Walk through Lyari at dusk and open sandy grounds come alive with football matches and boxing training rings. For decades, neighborhood clubs nurtured young athletes with modest equipment and unwavering community support.\n\n[Demo Note] Verified match registers, club founding dates, and tournament trophies from local academies are actively solicited through our Public Contribution portal.",
                    "published"
                ),
                "ur": (
                    "لیاری میں فٹ بال اور باکسنگ کی عوامی روایت (ڈیمو جائزہ)",
                    "محلے کے میدانوں، رضاکار کوچز اور مقامی کلبوں نے لیاری کو کھیلوں کا گہوارہ کیسے بنایا۔",
                    "شام کے وقت لیاری کی گلیوں اور میدانوں میں فٹ بال اور باکسنگ کی سرگرمیاں زندگی کی علامت ہیں۔ دہائیوں سے مقامی کلبوں نے محدود وسائل کے باوجود باصلاحیت کھلاڑیوں کی تربیت کی ہے۔\n\n[ڈیمو نوٹ] مقامی کلبوں کے قیام کی مستند تاریخ اور ٹورنامنٹ ریکارڈ عوامی تعاون کے ذریعے جمع کیے جا رہے ہیں۔",
                    "published"
                ),
            },
        },
        {
            "slug": "literary-circles-poetry-and-community-press",
            "category": "literature-press",
            "department_slug": "dept-07-writers-poets-artists",
            "author_name": "Research Library Desk (Demo)",
            "period": "20th Century",
            "year_start": 1930,
            "year_end": 1995,
            "image": "/static/images/archive-manuscripts.jpg",
            "verification_label": "partially_verified",
            "is_featured": 0,
            "translations": {
                "en": (
                    "Literary Circles, Poetry & Community Press (Demo Overview)",
                    "Tracing Balochi and Urdu mushairas, neighborhood libraries, and small-press periodicals in Lyari.",
                    "Beyond sports and music, Lyari has nurtured a deep tradition of poetry, translation, and print culture. Tea stalls doubled as informal salons where poets, teachers, and journalists exchanged manuscripts and debated civic life.\n\n[Demo Note] Full bibliographic entries for historic periodicals and poetry collections are catalogued in the Research Library section.",
                    "published"
                ),
                "ur": (
                    "ادبی حلقے، شاعری اور مقامی صحافت (ڈیمو جائزہ)",
                    "لیاری میں بلوچی و اردو مشاعروں، عوامی کتب خانوں اور مقامی جرائد کی روایت۔",
                    "کھیل اور موسیقی کے ساتھ ساتھ لیاری میں شاعری، ترجمہ نگاری اور طباعت کی مضبوط روایت رہی ہے۔ چائے خانے ادبی نشستوں کا کام دیتے تھے جہاں شاعر اور صحافی اپنے مسودات کا تبادلہ کرتے تھے۔",
                    "published"
                ),
                "bal": (
                    "لبزانکی دیوان، شاعری ءُ روتاک (ڈیمو چمشانک)",
                    "لیاری ءَ بلوچی ءُ اردو مشاعرہ، کتابجاہ ءُ لبزانکی تاکبندانی روایت۔",
                    "لیب ءُ ساز ءَ ابید لیاری ءَ شاعری، رجانک ءُ کتاب چاپ ءِ مزنیں رواجے بوتگ۔ چاہ خانہ لبزانکی دیوانانی مرکز اتنت۔",
                    "published"
                ),
            },
        },
    ]

    article_ids = []
    for art in articles_data:
        conn.execute(
            """
            INSERT OR IGNORE INTO articles (slug, category_id, department_slug, author_id, author_name, primary_lang, historical_period, year_start, year_end, featured_image, verification_label, status, is_featured, is_demo, views_count, published_at, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'en', ?, ?, ?, ?, ?, 'published', ?, 1, 42, ?, ?, ?)
            """,
            (
                art["slug"], cat_map[art["category"]], art["department_slug"], editor_id, art["author_name"],
                art["period"], art["year_start"], art["year_end"], art["image"], art["verification_label"],
                art["is_featured"], now, now, now
            ),
        )
        aid = conn.execute("SELECT id FROM articles WHERE slug=?", (art["slug"],)).fetchone()["id"]
        article_ids.append(aid)
        for lcode, (title, summary, content, rstatus) in art["translations"].items():
            conn.execute(
                """
                INSERT OR IGNORE INTO article_translations (article_id, lang_code, title, summary, content, review_status, translator_id, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (aid, lcode, title, summary, content, rstatus, editor_id, now),
            )

    if len(article_ids) >= 2:
        conn.execute("INSERT OR IGNORE INTO article_relations (article_id, related_article_id) VALUES (?, ?)", (article_ids[0], article_ids[1]))
        conn.execute("INSERT OR IGNORE INTO article_relations (article_id, related_article_id) VALUES (?, ?)", (article_ids[1], article_ids[0]))
    if len(article_ids) >= 4:
        conn.execute("INSERT OR IGNORE INTO article_relations (article_id, related_article_id) VALUES (?, ?)", (article_ids[2], article_ids[3]))
        conn.execute("INSERT OR IGNORE INTO article_relations (article_id, related_article_id) VALUES (?, ?)", (article_ids[3], article_ids[2]))

    # 9. Personalities (Demo profiles)
    personalities = [
        (
            "demo-folk-poet-lyari", "dept-07-writers-poets-artists",
            "Ustad Karim Bakhsh (Demo Profile)", "استاد کریم بخش (ڈیمو پروفائل)", "استاد کریم بخش (ڈیمو پروفائل)",
            "Folk Poet & Lyricist (Illustrative Demo)", "لوک شاعر اور نغمہ نگار (نمونہ)", "شاعر ءُ گشندہ (نمونہ)",
            "Demo Era", "", "Mid-20th Century (Demo)",
            "[Sample Demo Record] Illustrative profile representing Lyari's generation of oral Balochi and Urdu poets who composed verses celebrating coastal life, community resilience, and neighborhood gatherings. Replace or link verified biographical records via Admin CMS.",
            "[نمونہ ڈیمو ریکارڈ] یہ مثالی پروفائل لیاری کے ان لوک شعراء کی نمائندگی کرتا ہے جنہوں نے ساحلی زندگی اور سماجی ہم آہنگی پر کلام کہا۔",
            "[نمونہ ڈیمو ریکارڈ] اے مثالی پروفائل لیاری ءِ آ شاعرانی نشان انت کہ زِر ءُ میتگی زند ءِ باروا شعر گشتگ انت۔",
            "/static/images/archive-manuscripts.jpg", "unverified", "published", 1, 1, now
        ),
        (
            "demo-football-captain-lyari", "dept-04-football-sports",
            "Coach Siddique Baloch (Demo Profile)", "کوچ صدیق بلوچ (ڈیمو پروفائل)", "کوچ صدیق بلوچ (ڈیمو پروفائل)",
            "Grassroots Football Mentor (Illustrative Demo)", "فٹ بال کوچ اور سرپرست (نمونہ)", "فٹ بال کوچ (نمونہ)",
            "Demo Era", "", "1960s – 1980s (Demo)",
            "[Sample Demo Record] Illustrative biographical entry demonstrating how Lyari's volunteer football coaches, captains, and club organizers are documented alongside verified match histories.",
            "[نمونہ ڈیمو ریکارڈ] یہ مثالی اندراج دکھاتا ہے کہ لیاری کے فٹ بال کوچز اور کھلاڑیوں کی خدمات کو کس طرح محفوظ کیا جائے گا۔",
            "[نمونہ ڈیمو ریکارڈ] اے مثالی ریکارڈ پیش داریت کہ لیاری ءِ فٹ بال کوچ ءُ لیبیانی کار چوں نبشتہ کنگ بنت۔",
            "/static/images/archive-football.jpg", "unverified", "published", 1, 1, now
        ),
        (
            "demo-educator-social-worker", "dept-01-lyari-history",
            "Bibi Zulekha (Demo Profile)", "بی بی زلیخا (ڈیمو پروفائل)", "بی بی زلیخا (ڈیمو پروفائل)",
            "Community Educator & Social Worker (Illustrative Demo)", "معلمہ اور سماجی کارکن (نمونہ)", "استاد ءُ سماجی کارندہ (نمونہ)",
            "Demo Era", "", "1970s – 2000s (Demo)",
            "[Sample Demo Record] Illustrative profile highlighting the vital role of women educators, literacy organizers, and neighborhood healthcare volunteers in Lyari.",
            "[نمونہ ڈیمو ریکارڈ] لیاری میں خواتین اساتذہ اور سماجی کارکنوں کی تعلیمی خدمات کو اجاگر کرنے والا مثالی ریکارڈ۔",
            "[نمونہ ڈیمو ریکارڈ] لیاری ءَ جنین استاد ءُ سماجی کارندہانی کرد ءَ پیش داروکیں مثالی ریکارڈ۔",
            "/static/images/hero-lyari.jpg", "unverified", "published", 1, 1, now
        ),
        (
            "demo-historian-chronicler", "dept-01-lyari-history",
            "Master Gulab Khan (Demo Profile)", "ماسٹر گلاب خان (ڈیمو پروفائل)", "ماسٹر گلاب خان (ڈیمو پروفائل)",
            "Neighborhood Historian & Archivist (Illustrative Demo)", "مقامی مؤرخ اور آرکائیوسٹ (نمونہ)", "میتگی راجدپتر زانت (نمونہ)",
            "Demo Era", "", "Late 20th Century (Demo)",
            "[Sample Demo Record] Illustrative entry representing local teachers and chroniclers who preserved handwritten diaries, photographs, and press clippings of Lyari.",
            "[نمونہ ڈیمو ریکارڈ] مقامی اساتذہ اور مؤرخین کی نمائندگی کرنے والا مثالی اندراج جنہوں نے لیاری کی تصاویر اور اخبارات محفوظ کیے۔",
            "[نمونہ ڈیمو ریکارڈ] آ استاد ءُ تاریخ زانتانی مثالی نشان کہ لیاری ءِ کوھنیں اکس ءُ روتاک اش پہریز کتگ انت۔",
            "/static/images/archive-square.jpg", "unverified", "published", 1, 1, now
        ),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO personalities (slug, department_slug, name_en, name_ur, name_bal, role_en, role_ur, role_bal, birth_year, death_year, era, biography_en, biography_ur, biography_bal, portrait_url, verification_label, status, is_featured, is_demo, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        personalities,
    )

    # 10. Timeline Events
    if conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0:
        events = [
            (1840, "c. 19th Century (Demo Marker)", "Early Coastal & Riverbed Quarters Take Shape (Demo)", "ساحلی اور لیاری ندی کی بستیوں کا فروغ (ڈیمو)", "لیاری کور ءُ زرءِ کش ءِ میتگانی آباد بوہگ (ڈیمو)", "[Demo Timeline Entry] Illustrative chronological marker for early 19th-century fishing and trade settlements near Karachi harbor.", "[ڈیمو ٹائم لائن] انیسویں صدی کی ابتدائی ساحلی آبادیوں کا مثالی تاریخی نشان۔", "[ڈیمو وھدءِ لیک] نوزدہمی کرن ءِ اولی میتگانی مثالی نشان۔", "19th Century", place_map["chakiwara"], article_ids[0], "unverified", "published", 1, now),
            (1925, "Early 20th Century (Demo Marker)", "Growth of Civic Markets & Stone Architecture (Demo)", "تجارتی بازار اور پتھر کا فن تعمیر (ڈیمو)", "بازار ءُ سنگ ءِ ماڑیانی دیمروی (ڈیمو)", "[Demo Timeline Entry] Illustrative marker highlighting early twentieth-century stone storefronts, timber balconies, and neighborhood trade around Denso Road and Baloch Chowk.", "[ڈیمو ٹائم لائن] بیسویں صدی کے اوائل میں تجارتی گزرگاہوں اور تعمیراتی ورثے کا نشان۔", "[ڈیمو وھدءِ لیک] بیستمی کرن ءِ بن ءَ دکان ءُ سنگ ءِ ماڑیانی نشان۔", "Early 20th Century", place_map["denso-road"], article_ids[0], "unverified", "published", 1, now),
            (1958, "Mid-20th Century (Demo Marker)", "Neighborhood Football Clubs & Literary Salons Flourish (Demo)", "فٹ بال کلبوں اور ادبی نشستوں کا عروج (ڈیمو)", "فٹ بال کلب ءُ لبزانکی دیوانانی رونق (ڈیمو)", "[Demo Timeline Entry] Illustrative marker representing the expansion of grassroots football tournaments, boxing gyms, and tea-stall literary circles.", "[ڈیمو ٹائم لائن] مقامی فٹ بال کلبوں، باکسنگ جم اور ادبی حلقوں کے فروغ کا مثالی اندراج۔", "[ڈیمو وھدءِ لیک] فٹ بال کلب ءُ لبزانکی دیوانانی دیمروی ءِ مثالی نشان۔", "Mid-20th Century", place_map["baghdadi-ground"], article_ids[2], "unverified", "published", 1, now),
            (2026, "2026 (Platform Launch)", "Launch of Lyari Heritage Digital Archive", "لیاری ہیریٹیج ڈیجیٹل آرکائیو کا آغاز", "لیاری میراث ڈیجیٹل آرکائیو ءِ بنگیج", "Establishment of the open, trilingual digital archive founded by Mehir Ghar Lyari to preserve primary documents, oral histories, and verified historical records of Lyari.", "مہر گھر لیاری کے تحت لیاری کی مستند دستاویزات، زبانی تاریخ اور ثقافتی ورثے کو محفوظ رکھنے کے لیے سہ لسانی ڈیجیٹل آرکائیو کا قیام۔", "مہر گھر لیاری ءِ بنچک ءَ لیاری ءِ راستیں دستاویز ءُ دودمانی میراث ءِ پہریزگ ءِ سئے زبانی آرکائیو ءِ بنگیج۔", "Contemporary", place_map["baloch-chowk"], article_ids[0], "verified", "published", 0, now),
        ]
        conn.executemany(
            """
            INSERT INTO events (year, date_label, title_en, title_ur, title_bal, description_en, description_ur, description_bal, period, place_id, article_id, verification_label, status, is_demo, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            events,
        )

    # 11. Digital Photo Archive
    if conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0] == 0:
        photos = [
            ("Historic Crossroads & Sandstone Facades (Demo)", "تاریخی چوک اور قدیم عمارتیں (ڈیمو)", "تاریخی چوک ءُ کوھنیں ماڑی (ڈیمو)", "Illustrative sepia archival visual depicting traditional sandstone street fronts and a corner tea house.", "روایتی پتھریلے طرز تعمیر اور چائے خانے کا مثالی آرکائیو منظر۔", "کوھنیں سنگ ءِ ماڑی ءُ چاہ خانہ ءِ مثالی اکس۔", "Demo Visual", "Baloch Chowk / Denso Road", place_map["baloch-chowk"], "Lyari Heritage Demo Studio", "[Demo Archive Photo] Illustrative visual placeholder until verified historical photographs are uploaded.", "[ڈیمو فوٹو] تصدیق شدہ تصاویر کی شمولیت تک مثالی تصویر۔", "[ڈیمو اکس] راستیں اکسانی آیگ ءَ تاں مثالی اکس۔", "/static/images/archive-square.jpg", "unverified", "published", 1, 1, now),
            ("Neighborhood Football Ground Match (Demo)", "محلے کے میدان میں فٹ بال میچ (ڈیمو)", "میتگی میدان ءَ فٹ بال لیب (ڈیمو)", "Illustrative documentary visual honoring Lyari's historic neighborhood football grounds and spectators.", "لیاری کے قدیم فٹ بال میدانوں اور شائقین کی عکاسی کرتا مثالی منظر۔", "لیاری ءِ کوھنیں فٹ بال میدان ءُ چاروکانی مثالی اکس۔", "Demo Visual", "Baghdadi Ground Area", place_map["baghdadi-ground"], "Lyari Heritage Demo Studio", "[Demo Archive Photo] Placeholder archival photograph representing grassroots football culture.", "[ڈیمو فوٹو] مقامی فٹ بال ثقافت کی نمائندگی کرنے والی مثالی تصویر۔", "[ڈیمو اکس] فٹ بال دودمان ءِ مثالی اکس۔", "/static/images/archive-football.jpg", "unverified", "published", 1, 1, now),
            ("Golden Hour Over Coastal Lanes (Demo)", "ساحلی گلیوں پر سنہری شام (ڈیمو)", "زرءِ کش ءِ گلیانی سنہری بیگاہ (ڈیمو)", "Illustrative heritage streetscape showing wooden balconies and weathered limestone walls.", "لکڑی کے جھروکوں اور قدیم دیواروں کا مثالی منظر۔", "دار ءِ بالکونی ءُ کوھنیں دیوالانی مثالی اکس۔", "Demo Visual", "Chakiwara Quarter", place_map["chakiwara"], "Lyari Heritage Demo Studio", "[Demo Archive Photo] Illustrative heritage streetscape created as a demo placeholder.", "[ڈیمو فوٹو] بطور نمونہ تیار کردہ مثالی تصویر۔", "[ڈیمو اکس] پہ نمونہ جوڑ کتگیں اکس۔", "/static/images/hero-lyari.jpg", "unverified", "published", 1, 1, now),
            ("Manuscripts & Literary Desk (Demo)", "مخطوطات اور ادبی میز (ڈیمو)", "کوھنیں نبشتانک ءُ کتاب (ڈیمو)", "Illustrative still-life of Urdu and Balochi manuscripts, leather-bound poetry volumes, and archival notes.", "اردو اور بلوچی مخطوطات، شعری مجموعوں اور آرکائیو نوٹس کا مثالی منظر۔", "اردو ءُ بلوچی دست نبشتانک ءُ شعری کتابانی مثالی اکس۔", "Demo Visual", "Research Library Collection", place_map["kalakot-quarter"], "Lyari Heritage Demo Studio", "[Demo Archive Photo] Represents the literature and rare manuscripts preservation program.", "[ڈیمو فوٹو] ادبی اور نایاب مخطوطات کے تحفظ کے پروگرام کی علامت۔", "[ڈیمو اکس] لبزانکی کتاب ءُ دستاویزانی پہریزگ ءِ نشان۔", "/static/images/archive-manuscripts.jpg", "unverified", "published", 1, 1, now),
        ]
        conn.executemany(
            """
            INSERT INTO photos (title_en, title_ur, title_bal, caption_en, caption_ur, caption_bal, year_taken, location_text, place_id, photographer, historical_context_en, historical_context_ur, historical_context_bal, image_url, verification_label, status, is_featured, is_demo, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            photos,
        )

    # 12. Oral History Interviews
    interviews = [
        (
            "demo-elder-memories-chakiwara", "dept-10-oral-history",
            "Elder Resident Account (Demo Interviewee)", "Oral History Desk", "Demo Recording", "04:30",
            "Chakiwara, Lyari", "Balochi / Urdu", "", "", 1, "CONSENT-DEMO-001",
            "Memories of Evening Teahouses & Neighborhood Solidarity (Demo Transcript)",
            "شام کے قہوہ خانوں اور محلے کی یکجہتی کی یادیں (ڈیمو ٹرانسکرپٹ)",
            "بیگاہ ءِ چاہ خانہ ءُ میتگی مہر ءِ یات (ڈیمو ٹرانسکرپٹ)",
            "[Sample Demo Record] An illustrative oral-history transcript showing how elders' spoken memories in Balochi and Urdu are preserved alongside signed consent records.",
            "[نمونہ ڈیمو ریکارڈ] یہ مثالی زبانی تاریخ کا ریکارڈ دکھاتا ہے کہ بزرگوں کی یادداشتوں کو کس طرح محفوظ کیا جاتا ہے۔",
            "[نمونہ ڈیمو ریکارڈ] اے مثالی زبان زدیں تاریخ ءِ ریکارڈ پیش داریت کہ کماشانی یات چوں پہریز کنگ بنت۔",
            "Interviewer: What stands out most from your youth in Chakiwara?\n\nElder (Demo Transcript): Every street knew every family. Before sunset, chairs came out beside the corner teahouse, elders recited Balochi couplets, and young boys ran past with stitched leather footballs.",
            "سوال: چاکیواڑہ میں آپ کے بچپن کی کون سی بات سب سے زیادہ یاد آتی ہے؟\n\nبزرگ (ڈیمو): ہر گلی میں ہر خاندان ایک دوسرے کو جانتا تھا۔ غروبِ آفتاب سے پہلے چائے خانے کے باہر کرسیاں لگتیں اور بزرگ بلوچی اشعار سناتے۔",
            "جُست: چاکیواڑہ ءِ وتی کسانیں عمر ءِ کجام گپ شمارا گیش یات کئیت؟\n\nکماش (ڈیمو): ہر دمک ءِ مردماں یک دومی پجار ات۔ چاہ خانہ ءِ دپ ءَ کماشاں بلوچی شعر جت۔",
            "oral_history", "published", 1, 1, now
        ),
        (
            "demo-music-heritage-oral-history", "dept-10-oral-history",
            "Community Musician Account (Demo Interviewee)", "Oral History Desk", "Demo Recording", "06:15",
            "Baghdadi, Lyari", "Balochi / Urdu", "", "", 1, "CONSENT-DEMO-002",
            "Rhythms of Lewa, Dambura & Wedding Gatherings (Demo Transcript)",
            "لیوا، دمبورہ اور شادیوں کی موسیقی کے تال (ڈیمو ٹرانسکرپٹ)",
            "لیوا، دمبورہ ءُ سور ءِ ساز ءِ یات (ڈیمو ٹرانسکرپٹ)",
            "[Sample Demo Record] Illustrative interview transcript documenting traditional percussion, Balochi string instruments, and community celebrations.",
            "[نمونہ ڈیمو ریکارڈ] روایتی سازوں اور ثقافتی تقاریب کی مثالی زبانی تاریخ۔",
            "[نمونہ ڈیمو ریکارڈ] روایتی ساز ءُ میتگی مراگشانی مثالی زبان زدیں ریکارڈ۔",
            "Interviewer: How did young musicians learn traditional beats in the neighborhood?\n\nMusician (Demo Transcript): Nobody learned from sheet music alone; you sat beside an elder drummer at community weddings and listened until the rhythm stayed in your hands.",
            "سوال: محلے میں نوجوان فنکار روایتی تال کیسے سیکھتے تھے؟\n\nفنکار (ڈیمو): بزرگ استادوں کے پاس بیٹھ کر اور شادیوں کی محفلوں میں سن کر تال سیکھتے تھے۔",
            "جُست: میتگ ءَ ورنایاں کوھنیں ساز چوں دربرت؟\n\nسازندہ (ڈیمو): کماشیں استادانی کر ءَ نشت ءُ سور ءُ مراگشاں گوش دارگ ءَ گوں سُر ءُ تال یات گپت۔",
            "oral_history", "published", 1, 1, now
        ),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO interviews (slug, department_slug, interviewee_name, interviewer_name, recorded_date, duration_label, location_text, language_spoken, audio_url, video_url, consent_recorded, consent_reference, title_en, title_ur, title_bal, summary_en, summary_ur, summary_bal, transcript_en, transcript_ur, transcript_bal, verification_label, status, is_featured, is_demo, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        interviews,
    )

    # 13. Documents (Dept 11 Research Library)
    documents = [
        (
            "demo-lyari-heritage-charter", "dept-11-research-library", "report",
            "Lyari Heritage Archival Standards & Citation Guide (Demo Document)",
            "لیاری ہیریٹیج آرکائیول معیارات اور حوالہ جاتی رہنما (ڈیمو)",
            "لیاری میراث ءِ آرکائیو رہبند ءُ حوالہ نامہ (ڈیمو)",
            "Mehir Ghar Lyari & Editorial Board", "2026", "Lyari Heritage Digital Archive", "en",
            "Guidelines for documenting oral histories, digitizing fragile photographs, and verifying primary citations without fabricating dates or claims.",
            "زبانی تاریخ قلمبند کرنے، قدیم تصاویر محفوظ کرنے اور مستند حوالہ جات کی تصدیق کے رہنما اصول۔",
            "زبان زدیں تاریخ نبشتہ کنگ، کوھنیں اکسانی پہریزگ ءُ راستیں حوالہانی تصدیق ءِ رہبند۔",
            "", "Lyari Heritage Editorial Standards v1.0 (Internal Demo Guide)", "verified", "published", 1, now
        ),
        (
            "demo-balochi-poetry-catalog-entry", "dept-11-research-library", "poetry",
            "Catalog Placeholder: 20th-Century Balochi & Urdu Verses of Lyari (Demo)",
            "فہرست نمونہ: بیسویں صدی کی بلوچی و اردو شاعری (ڈیمو)",
            "نمونہ فہرست: بیستمی کرن ءِ بلوچی ءُ اردو شاعری (ڈیمو)",
            "Research Library Desk", "Demo", "Community Print Archive", "bal",
            "[Sample Demo Record] Placeholder bibliographic catalog record demonstrating how poetry chapbooks, literary magazines, and newspapers are indexed for researchers.",
            "[نمونہ ڈیمو ریکارڈ] تحقیقی کتب خانے میں شعری مجموعوں اور جرائد کی فہرست سازی کا مثالی اندراج۔",
            "[نمونہ ڈیمو ریکارڈ] پٹ ءُ پولی کتابجاہ ءَ شعری کتاب ءُ تاکبندانی فہرست جوڑ کنگ ءِ مثالی اندراج۔",
            "", "Sample Bibliographic Entry — Awaiting Digitized PDF Upload", "unverified", "published", 1, now
        ),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO documents (slug, department_slug, doc_type, title_en, title_ur, title_bal, author_name, publication_year, publisher, language_code, description_en, description_ur, description_bal, file_url, external_citation, verification_label, status, is_demo, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        documents,
    )

    # 14. Dept 02 — Heritage Buildings Protection (Demo Records)
    buildings = [
        (
            "demo-stone-facade-denso-road",
            "Early 20th-Century Stone Building — Denso Road Corridor (Demo Record)",
            "ڈینسو روڈ کی قدیم پتھریلی عمارت (ڈیمو ریکارڈ)",
            "ڈینسو روڈ ءِ کوھنیں سنگ ءِ ماڑی (ڈیمو ریکارڈ)",
            "Denso Road / Baghdadi Border, Lyari", "Early 20th Century", "deteriorating", "high",
            "[Demo Building Record] Illustrative record for documenting surviving sandstone facades, carved timber balconies, and ground-floor shopfronts in Lyari requiring structural conservation.",
            "[ڈیمو عمارت ریکارڈ] لیاری میں پتھر کی قدیم عمارات اور لکڑی کے جھروکوں کے تحفظ اور معائنے کی مثالی دستاویز۔",
            "[ڈیمو ماڑی ریکارڈ] لیاری ءِ کوھنیں سنگ ءُ دار ءِ ماڑیانی پہریزگ ءِ مثالی دستاویز۔",
            "Weathering on upper cornice and timber balcony supports; photographic survey required by Field Surveyor.",
            "Field Survey Placeholder — Awaiting Municipal Heritage Listing Verification",
            "/static/images/archive-square.jpg", 24.8622, 66.9950, "Fahim Shad", "unverified", "published", 1, now, now
        ),
        (
            "demo-chakiwara-community-hall",
            "Historic Neighborhood Library & Assembly Structure — Chakiwara (Demo Record)",
            "چاکیواڑہ کا تاریخی کتب خانہ و ہال (ڈیمو ریکارڈ)",
            "چاکیواڑہ ءِ کوھنیں کتابجاہ ءُ دیوان گاہ (ڈیمو ریکارڈ)",
            "Chakiwara Quarter, Lyari", "Mid-20th Century", "fair", "medium",
            "[Demo Building Record] Illustrative architectural preservation entry showing how community libraries, schools, and assembly halls are catalogued with condition reports.",
            "[ڈیمو عمارت ریکارڈ] عوامی کتب خانوں اور تاریخی تعلیمی عمارات کی حالت اور تحفظ کی رپورٹ کا نمونہ۔",
            "[ڈیمو ماڑی ریکارڈ] لس کتابجاہ ءُ وانگجاہانی پہریزگ ءِ مثالی ریکارڈ۔",
            "Structural condition fair; roof waterproofing and archival signage recommended.",
            "Demo Preservation Assessment — Pending Primary Title Verification",
            "/static/images/hero-lyari.jpg", 24.8669, 66.9964, "Fahaim Shad", "unverified", "published", 1, now, now
        ),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO heritage_buildings (slug, name_en, name_ur, name_bal, location_text, architectural_era, condition_status, risk_level, description_en, description_ur, description_bal, condition_report, reference_source, image_url, latitude, longitude, researcher_name, verification_label, status, is_demo, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        buildings,
    )

    # 15. Dept 03 — Historical Roads & Chowks (Demo Records)
    roads = [
        (
            "demo-chakiwara-road-corridor", "road",
            "Chakiwara Road (Demo Road Record)", "چاکیواڑہ روڈ (ڈیمو)", "چاکیواڑہ روڈ (ڈیمو)",
            "Historic Chakiwara Bazaar Track / Old Artisans' Lane (Demo)",
            "[Demo Road History] Illustrative entry documenting how Chakiwara Road served as a primary commercial and residential artery linking Lyari's workshops, mosques, and marketplaces.",
            "[ڈیمو سڑک تاریخ] چاکیواڑہ روڈ کے تاریخی نام، بازاروں اور محلوں کے باہمی ربط کی مثالی دستاویز۔",
            "[ڈیمو سڑک راجدپتر] چاکیواڑہ روڈ ءِ کوھنیں نام ءُ بازارانی مثالی ریکارڈ۔",
            "19th – 21st Century", "Chakiwara, Lyari",
            "Oral History & Municipal Street Index (Demo Placeholder)",
            "/static/images/hero-lyari.jpg", 24.8664, 66.9968, "Fahim Shad", "partially_verified", "published", 1, now, now
        ),
        (
            "demo-baloch-chowk-square", "chowk",
            "Baloch Chowk (Demo Chowk Record)", "بلوچ چوک (ڈیمو)", "بلوچ چوک (ڈیمو)",
            "Historic Teahouse Crossroads / Civic Chowk (Demo)",
            "[Demo Chowk History] Illustrative entry preserving the naming memory, social gatherings, and surrounding landmarks of Baloch Chowk.",
            "[ڈیمو چوک تاریخ] بلوچ چوک کے نام کی تاریخ، چائے خانوں اور سماجی اہمیت کا مثالی ریکارڈ۔",
            "[ڈیمو چوک راجدپتر] بلوچ چوک ءِ نام ءُ دیوانانی مثالی ریکارڈ۔",
            "19th – 21st Century", "Central Lyari",
            "Community Elder Accounts (Demo Placeholder)",
            "/static/images/archive-square.jpg", 24.8692, 66.9946, "Fahim Shad", "oral_history", "published", 1, now, now
        ),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO historical_roads (slug, record_kind, current_name_en, current_name_ur, current_name_bal, old_names, naming_history_en, naming_history_ur, naming_history_bal, era, area_text, reference_source, image_url, latitude, longitude, researcher_name, verification_label, status, is_demo, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        roads,
    )

    # 16. Dept 04 — Football & Sports (Demo Records)
    sports = [
        (
            "demo-kakri-ground-football-hub", "ground",
            "Kakri Ground / Baghdadi Football Area (Demo Record)", "کاکری گراؤنڈ / بغدادی فٹ بال میدان (ڈیمو)", "کاکری گراؤنڈ / بغدادی میدان (ڈیمو)",
            "Football", "Mid-20th Century – Present", "Baghdadi, Lyari",
            "[Demo Sports Record] Illustrative profile documenting community tournaments, youth training clinics, and historic neighborhood matches hosted around Baghdadi and Kakri Ground.",
            "[ڈیمو اسپورٹس ریکارڈ] بغدادی اور کاکری گراؤنڈ میں ہونے والے مقامی فٹ بال ٹورنامنٹس اور تربیتی سرگرمیوں کا مثالی ریکارڈ۔",
            "[ڈیمو لیب ریکارڈ] بغدادی ءُ کاکری گراؤنڈ ءِ فٹ بال ٹورنامنٹانی مثالی ریکارڈ۔",
            "Community Tournaments: Annual Neighborhood Cups (Demo Entry)",
            "Sports Archive Desk — Club Registers Requested",
            "/static/images/archive-football.jpg", 24.8648, 66.9895, "Orangzaib Baloch", "partially_verified", "published", 1, now, now
        ),
        (
            "demo-lyari-boxing-gym-legacy", "club",
            "Kalakot Community Boxing Club (Demo Record)", "کلاکوٹ کمیونٹی باکسنگ کلب (ڈیمو)", "کلاکوٹ کمیونٹی باکسنگ کلب (ڈیمو)",
            "Boxing", "1960s – Present (Demo)", "Kalakot, Lyari",
            "[Demo Sports Record] Illustrative entry representing Lyari's neighborhood boxing rings that trained regional and national amateur boxers.",
            "[ڈیمو اسپورٹس ریکارڈ] لیاری کے مقامی باکسنگ کلبوں اور کوچز کی خدمات کا مثالی ریکارڈ۔",
            "[ڈیمو لیب ریکارڈ] لیاری ءِ باکسنگ کلب ءُ استادانی مثالی ریکارڈ۔",
            "Training Focus: Amateur Boxing & Youth Discipline (Demo Entry)",
            "Sports Archive Desk — Official Medal Ledger Requested",
            "/static/images/archive-football.jpg", 24.8730, 66.9915, "Orangzaib Baloch", "unverified", "published", 1, now, now
        ),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO football_profiles (slug, record_kind, name_en, name_ur, name_bal, sport_type, era, club_or_ground, achievements_en, achievements_ur, achievements_bal, stats_summary, reference_source, image_url, latitude, longitude, researcher_name, verification_label, status, is_demo, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sports,
    )

    # 17. Dept 05 — Political Research (Demo Record with Neutral Fact vs Attributed Claim separation)
    political = [
        (
            "demo-civic-welfare-movements-lyari", "movement",
            "Mid-20th Century Civic & Labor Mobilization in Lyari (Demo Research)",
            "لیاری میں بیسویں صدی کی شہری و مزدور تحریکیں (ڈیمو تحقیق)",
            "لیاری ءَ بیستمی کرن ءِ چاگردی ءُ مزدور تحریک (ڈیمو پٹ ءُ پول)",
            "1940s – 1980s (Demo)",
            "[Demo Neutral Research Entry] Documented Fact Scope: Neighborhood associations, dockworker unions, and civic committees in Lyari organized petitions for municipal water, schools, and sanitation infrastructure.",
            "[ڈیمو غیر جانبدار تحقیق] دستاویزی حقائق: لیاری کی شہری کمیٹیوں اور مزدور تنظیموں نے پانی، اسکولوں اور بلدیاتی سہولیات کے لیے منظم جدوجہد کی۔",
            "[ڈیمو بے نیمگیں پٹ ءُ پول] نبشتگیں راستیاں: میتگی کمیٹی ءُ مزدور گلاں آپ، وانگجاہ ءُ بلدیاتی آسراتی ءِ واستا عرضی داتگ۔",
            "Attributed Claims / Opinions: Oral interviews describe differing neighborhood leadership perspectives; attributed claims require primary press or archival minutes before verification.",
            "Political Research Desk — Primary Newspaper Clippings Pending",
            "Orangzaib Baloch", "partially_verified", "published", 1, now, now
        ),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO political_records (slug, record_kind, title_en, title_ur, title_bal, era, documented_facts_en, documented_facts_ur, documented_facts_bal, attributed_claims, reference_source, researcher_name, verification_label, status, is_demo, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        political,
    )

    # 18. Dept 08 — Community Problems & Solutions (Demo Record)
    problems = [
        (
            "demo-heritage-lane-drainage-conservation",
            "Water Seepage Threatening Historic Stone Foundations (Demo Case)",
            "تاریخی عمارات کی بنیادوں کو پانی کے رساؤ سے خطرہ (ڈیمو کیس)",
            "کوھنیں ماڑیانی بنیاتاں آپ ءِ رسگ ءِ خطرہ (ڈیمو کیس)",
            "Denso Road / Baghdadi Lanes, Lyari", "Heritage Infrastructure",
            "[Demo Community Issue] Documented field observation noting stagnant drainage along historic sandstone plinths, accelerating damp erosion.",
            "[ڈیمو عوامی مسئلہ] قدیم پتھریلی عمارات کے قریب نکاسی آب کے مسائل جو تاریخی ڈھانچے کو نقصان پہنچا رہے ہیں۔",
            "[ڈیمو میتگی جیڑہ] کوھنیں سنگ ءِ ماڑیانی کش ءَ گندگیں آپ ءِ اوشتگ کہ دیوالاں نزور کنگ ءَ انت۔",
            "Proposed Solution: Re-grade street drainage channels, install breathable lime plaster repairs, and coordinate heritage maintenance.",
            "مجوزہ حل: نکاسی آب کی نالیوں کی مرمت اور چونے کے پلستر سے تاریخی دیواروں کا تحفظ۔",
            "پیشنہادی حل: نالیاں صاف کنگ ءُ کوھنیں دیوالانی چونہ ءِ مرمت کنگ۔",
            "Karachi Metropolitan Corporation / Sindh Culture, Tourism & Antiquities Department",
            "documented", "/static/images/archive-square.jpg", 24.8620, 66.9953, "Fahim Shad", "partially_verified", "published", 1, now, now
        ),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO community_problems (slug, title_en, title_ur, title_bal, location_text, problem_category, description_en, description_ur, description_bal, proposed_solution_en, proposed_solution_ur, proposed_solution_bal, responsible_authority, follow_up_status, evidence_url, latitude, longitude, researcher_name, verification_label, status, is_demo, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        problems,
    )

    # 19. Dept 09 — Old Lyari vs Modern Lyari (Demo Comparison)
    comparisons = [
        (
            "demo-baloch-chowk-old-vs-modern",
            "Baloch Chowk & Denso Corridor — Historic vs Contemporary View (Demo Comparison)",
            "بلوچ چوک اور ڈینسو کوریڈور — قدیم بمقابلہ جدید منظر (ڈیمو موازنہ)",
            "بلوچ چوک ءُ ڈینسو راہ — کوھنیں ءُ نوکیں گندگ (ڈیمو موازنہ)",
            "Baloch Chowk / Denso Road, Lyari", "Historic Crossroads & Stone Fronts",
            "c. Early 20th Century (Demo)", "Contemporary (Demo)",
            "/static/images/archive-square.jpg", "/static/images/hero-lyari.jpg",
            "[Demo Before-and-After Comparison] Illustrative slider pairing a sepia archival streetscape with a modern coastal lane view. Submit verified archival prints paired with current-day photographs via Contribute.",
            "[ڈیمو موازنہ] قدیم اور جدید منظر کا مثالی سلائیڈر موازنہ۔ اصل پرانی اور نئی تصاویر تعاون فارم کے ذریعے بھیجی جا سکتی ہیں۔",
            "[ڈیمو موازنہ] کوھنیں ءُ نوکیں اکسانی سلائیڈر موازنہ۔ راستیں کوھنیں اکس دیم دات کن ات۔",
            "Lyari Heritage Demo Comparison Set — Verified Paired Photographs Welcome",
            24.8692, 66.9946, "Archive Visual Team", "unverified", "published", 1, now, now
        ),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO photo_comparisons (slug, title_en, title_ur, title_bal, location_text, road_or_building, old_year, modern_year, old_image_url, modern_image_url, description_en, description_ur, description_bal, reference_source, latitude, longitude, researcher_name, verification_label, status, is_demo, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        comparisons,
    )

    # 20. Dept 13 — Government Heritage Protection & Action Desk (Demo Case)
    if conn.execute("SELECT COUNT(*) FROM protection_cases").fetchone()[0] == 0:
        b_row = conn.execute("SELECT id FROM heritage_buildings WHERE slug='demo-stone-facade-denso-road'").fetchone()
        b_id = b_row["id"] if b_row else None
        conn.execute(
            """
            INSERT INTO protection_cases (case_code, title, building_id, target_authority, risk_level, significance_summary, condition_summary, application_draft, official_reference_no, submission_date, inspection_report, response_status, follow_up_history, evidence_url, created_by, approved_by, is_confidential, is_demo, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
            """,
            (
                "LH-PROT-2026-001",
                "Conservation Assessment Request — Denso Road Stone Building (Demo Case)",
                b_id,
                "Sindh Culture, Tourism & Antiquities Department",
                "high",
                "[Demo Protection Dossier] Early 20th-century sandstone facade and timber balcony structure representing Lyari's civic commercial heritage.",
                "Moderate-to-high surface weathering and moisture dampness documented in preliminary survey.",
                "Subject: Request for Heritage Listing Survey & Protective Conservation Review\n\nTo: Competent Authority, Sindh Culture, Tourism & Antiquities Department\n\nThis illustrative draft requests a technical site assessment and heritage protection review for the historic stone structure documented in Lyari Heritage Department 02. Note: Formal submission requires Super Admin / Project Director approval and verified primary ownership/survey documentation.",
                "DEMO-REF-PENDING",
                "",
                "Preliminary field survey noted cornice weathering; formal structural inspection pending.",
                "awaiting_approval",
                f"[{now}] Case drafted by Field Survey Desk; awaiting Super Admin (Orangzaib Baloch) and Project Director (Mehir Ghar Lyari) review.",
                "/static/images/archive-square.jpg",
                admin_id,
                None,
                now,
                now,
            ),
        )

    # 21. References
    if conn.execute("SELECT COUNT(*) FROM archive_references").fetchone()[0] == 0:
        refs = [
            ("article", article_ids[0], "Lyari Heritage Editorial Methodology & Primary Source Policy (Demo Citation)", "Mehir Ghar Lyari / Archive Desk", "2026", "/policies/correction", "Demo placeholder citation until municipal gazetteers and port records are attached."),
            ("article", article_ids[1], "Community Cultural Documentation Framework (Demo Citation)", "Cultural Heritage Working Group", "2026", "/oral-history", "Demo placeholder citation; primary ethnomusicology recordings welcome via Contribute."),
            ("article", article_ids[2], "Neighborhood Sports Archive Initiative (Demo Citation)", "Sports Archive Desk", "2026", "/contribute", "Demo placeholder citation; club ledgers and match photographs requested."),
        ]
        conn.executemany(
            """
            INSERT INTO archive_references (entity_type, entity_id, citation_title, author_or_source, year, url, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [(r[0], r[1], r[2], r[3], r[4], r[5], r[6], now) for r in refs],
        )

    # 22. Sample Pending Public Contribution
    if conn.execute("SELECT COUNT(*) FROM contributions").fetchone()[0] == 0:
        conn.execute(
            """
            INSERT INTO contributions (tracking_code, contributor_name, contributor_email, department_slug, contribution_type, title, description, location_text, approximate_date, source_info, file_path, consent_given, copyright_declared, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', 1, 1, 'pending', ?)
            """,
            (
                "LH-CON-0001",
                "Nouroz Ghani (Demo Submission)",
                "nouroz.demo@example.org",
                "dept-01-lyari-history",
                "memory",
                "Family Memory of Old Lea Market & Chakiwara Bus Stop (Demo)",
                "Sample pending submission demonstrating the administrator moderation queue and contributor tracking code before anything appears publicly on the archive.",
                "Chakiwara / Lea Market",
                "c. 1980s (Demo)",
                "Personal family recollection (Demo)",
                now,
            ),
        )

    # 23. Homepage Sections Configuration
    sections = [
        ("featured", "Featured Heritage Stories", "نمایاں تاریخی کہانیاں", "ھاسیں میراث کسّہ", 1, 1),
        ("categories", "Explore 13 Research Departments", "13 تحقیقی شعبہ جات دریافت کریں", "13 پٹ ءُ پولی شعبہ", 1, 2),
        ("personalities", "Famous Personalities", "معروف شخصیات", "نامداریں شخصیت", 1, 3),
        ("places", "Historical Places", "تاریخی مقامات", "تاریخی جاگہ", 1, 4),
        ("photos", "Old Photographs & Archive Highlights", "قدیم تصاویر اور جھلکیاں", "کوھنیں اکس ءُ آرکائیو", 1, 5),
        ("oral", "Oral History & Elder Interviews", "زبانی تاریخ اور انٹرویوز", "زبان زدیں تاریخ ءُ گپ ءُ تران", 1, 6),
        ("map", "Interactive Heritage Map", "انٹرایکٹو ورثہ نقشہ", "میراث ءِ نقشہ", 1, 7),
        ("timeline", "Historical Timeline", "تاریخی ٹائم لائن", "تاریخی وھد ءِ لیک", 1, 8),
        ("latest", "Latest Articles & Research", "تازہ ترین مضامین اور تحقیق", "نوکیں نبشتانک ءُ پٹ ءُ پول", 1, 9),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO site_sections (section_key, title_en, title_ur, title_bal, is_visible, sort_order)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        sections,
    )

    conn.commit()
    conn.close()
