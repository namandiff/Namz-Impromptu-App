"""
DAILY REFRESH JOB (the orchestrator)
======================================
This is the script a cron job / scheduled cloud function runs ONCE A DAY
(e.g. 3 AM server time). It does NOT run per user request — that's the
whole point of "refreshed periodically" as you specified.

Flow per domain:
  1. Expire old trending topics (older than TREND_LIFETIME_DAYS)
  2. Fetch fresh headlines (Stage 1)
  3. Reframe + enrich into topics via Claude (Stage 2+3)
  4. Insert into DB as mode='trending'

DEPLOYMENT NOTE: run this via a cron entry like:
    0 3 * * * /usr/bin/python3 /path/to/daily_refresh.py
or as a scheduled serverless function (AWS Lambda + EventBridge,
Google Cloud Scheduler, etc.) if you don't want to manage a server.
"""
import sqlite3
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(__file__))
from trend_fetcher import fetch_trends_for_domain, DOMAIN_SEARCH_QUERIES
from topic_generator import generate_topics_batch

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "db", "app.db")
TREND_LIFETIME_DAYS = 14
TOPICS_PER_DOMAIN = 5  # how many fresh trending topics to add per domain per day


def run_daily_refresh():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    domains = conn.execute("SELECT domain_id, slug, name FROM domains").fetchall()

    for domain in domains:
        slug = domain["slug"]
        if DOMAIN_SEARCH_QUERIES.get(slug) is None:
            continue  # e.g. personal-abstract: no trending mode

        print(f"\n=== {domain['name']} ===")

        # Step 1: expire old trending topics for this domain
        expired = conn.execute(
            """
            UPDATE topics SET is_active = 0
            WHERE domain_id = ? AND mode = 'trending'
              AND expires_at IS NOT NULL AND expires_at < ?
            """,
            (domain["domain_id"], datetime.utcnow().isoformat()),
        )
        print(f"  Expired {expired.rowcount} stale topics")

        # Step 2: fetch fresh headlines
        raw_items = fetch_trends_for_domain(slug, max_items=15)
        print(f"  Fetched {len(raw_items)} raw headlines")

        if not raw_items:
            continue

        # Step 3: reframe + enrich via Claude
        new_topics = generate_topics_batch(raw_items, min_topics_needed=TOPICS_PER_DOMAIN)
        print(f"  Generated {len(new_topics)} usable topics")

        # Step 4: insert into DB
        expires_at = (datetime.utcnow() + timedelta(days=TREND_LIFETIME_DAYS)).isoformat()
        for t in new_topics:
            conn.execute(
                """
                INSERT INTO topics (domain_id, text, mode, difficulty, value_points, source_url, expires_at)
                VALUES (?, ?, 'trending', ?, ?, ?, ?)
                """,
                (domain["domain_id"], t.text, t.difficulty, __import__("json").dumps(t.value_points),
                 t.source_url, expires_at),
            )

    conn.commit()
    conn.close()
    print("\nDaily refresh complete.")


if __name__ == "__main__":
    run_daily_refresh()
