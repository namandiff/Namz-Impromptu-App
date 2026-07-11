"""
Sets up a fresh SQLite DB from schema.sql and seeds it with:
- 10 domains
- A handful of generic topics per domain/difficulty (sample size —
  in production you'd want 30-50+ per slice so recycling is rare)

Run: python3 seed_data.py
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "db", "app.db")
SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "..", "db", "schema.sql")

DOMAINS = [
    ("Politics & Governance", "politics"),
    ("Technology & AI", "technology"),
    ("Society & Culture", "society"),
    ("Environment & Climate", "environment"),
    ("Business & Economy", "business"),
    ("Sports", "sports"),
    ("Entertainment & Media", "entertainment"),
    ("Science & Health", "science-health"),
    ("Philosophy & Ethics", "philosophy"),
    ("Personal / Abstract", "personal-abstract"),
]

# A small sample bank so the demo actually has data to pick from.
# (domain_slug, difficulty, topic_text)
GENERIC_TOPICS = [
    ("technology", "easy", "Should schools teach coding from age 10?"),
    ("technology", "easy", "Is social media doing more harm than good?"),
    ("technology", "medium", "Should AI-generated art be eligible for copyright?"),
    ("technology", "medium", "Is remote work better for productivity or for burnout?"),
    ("technology", "hard", "Should there be a global moratorium on autonomous weapons?"),
    ("politics", "easy", "Should voting be made compulsory?"),
    ("politics", "medium", "Is a two-party system better than a multi-party system?"),
    ("politics", "hard", "Should term limits apply to all democratic offices, everywhere?"),
    ("society", "easy", "Is social media making us more or less social?"),
    ("society", "medium", "Should university education be free for everyone?"),
    ("society", "hard", "Is cancel culture a form of accountability or censorship?"),
    ("environment", "easy", "Should plastic bags be banned everywhere?"),
    ("environment", "medium", "Should individuals or corporations bear more responsibility for climate change?"),
    ("environment", "hard", "Should developed nations pay climate reparations to developing nations?"),
    ("business", "easy", "Is a 4-day work week a good idea?"),
    ("business", "medium", "Should CEO pay be capped relative to average employee pay?"),
    ("business", "hard", "Is shareholder primacy an outdated model for corporate governance?"),
    ("sports", "easy", "Should youth sports keep score?"),
    ("sports", "medium", "Should college athletes be paid?"),
    ("sports", "hard", "Should performance-enhancing drugs be legalized and regulated instead of banned?"),
    ("entertainment", "easy", "Are sequels ruining originality in film?"),
    ("entertainment", "medium", "Should streaming platforms be regulated like broadcast TV?"),
    ("entertainment", "hard", "Is AI-generated music a threat to human artistry?"),
    ("science-health", "easy", "Should junk food be taxed like tobacco?"),
    ("science-health", "medium", "Should genetic editing of embryos be allowed to prevent disease?"),
    ("science-health", "hard", "Should assisted dying be a universal legal right?"),
    ("philosophy", "easy", "Is honesty always the best policy?"),
    ("philosophy", "medium", "Can a truly selfless act exist?"),
    ("philosophy", "hard", "If you could know the exact date of your death, would you want to?"),
    ("personal-abstract", "easy", "Describe your perfect Sunday."),
    ("personal-abstract", "medium", "If you could relive one year of your life, which would it be and why?"),
    ("personal-abstract", "hard", "What does 'success' mean to you, and has that definition changed?"),
]


def seed():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)  # fresh start each run, for demo purposes

    conn = sqlite3.connect(DB_PATH)
    with open(SCHEMA_PATH) as f:
        conn.executescript(f.read())

    domain_id_map = {}
    for name, slug in DOMAINS:
        cur = conn.execute("INSERT INTO domains (name, slug) VALUES (?, ?)", (name, slug))
        domain_id_map[slug] = cur.lastrowid

    for slug, difficulty, text in GENERIC_TOPICS:
        conn.execute(
            "INSERT INTO topics (domain_id, text, mode, difficulty) VALUES (?, ?, 'generic', ?)",
            (domain_id_map[slug], text, difficulty),
        )

    # one demo user
    conn.execute(
        "INSERT INTO users (email, password_hash) VALUES (?, ?)",
        ("demo@example.com", "hashed_placeholder"),
    )

    conn.commit()
    conn.close()
    print(f"Seeded DB at {DB_PATH} with {len(DOMAINS)} domains and {len(GENERIC_TOPICS)} topics.")


if __name__ == "__main__":
    seed()
