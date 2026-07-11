"""
CORE RECOMMENDATION ALGORITHM
==============================
This is the "brain" of the impromptu speaking site.

HOW IT WORKS (the logic, in plain terms):
1. User picks a domain (e.g. "Technology & AI") and a mode (generic/trending).
2. We optionally also take a difficulty preference (or "any").
3. The algorithm finds every topic in that (domain, mode) slice the user
   has NOT seen yet.
4. If unseen topics exist -> pick one uniformly at random (true randomness,
   no fixed order, as you asked for).
5. If the unseen set is EMPTY (user has exhausted the pool) -> we "recycle":
   reset that user's seen-list for this slice, bump the cycle_count, and
   serve from the full pool again. This means topics eventually repeat,
   but only after the user has seen everything else first.

WHY THIS APPROACH (vs. simpler alternatives):
- "Just pick fully random and re-roll if seen" breaks down as the seen
  list grows -> more and more wasted re-rolls, gets slow near pool exhaustion.
- "Shuffle the whole pool once and step through it" gives a fixed order,
  which you explicitly said you don't want.
- Computing the unseen SET directly (via SQL EXCEPT / NOT IN) is O(pool size)
  once, and gives true randomness at every pick. This is the standard
  pattern for "don't repeat until exhausted" systems.
"""

import sqlite3
import random
import json
from datetime import datetime
from typing import Optional, Literal

Mode = Literal["generic", "trending"]
Difficulty = Literal["easy", "medium", "hard"]


class NoTopicsAvailableError(Exception):
    """Raised when a domain/mode/difficulty combo has zero active topics at all."""
    pass


class TopicRecommender:
    def __init__(self, db_path: str):
        self.db_path = db_path

    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def get_topic(
        self,
        user_id: int,
        domain_id: int,
        mode: Mode,
        difficulty: Optional[Difficulty] = None,
    ) -> dict:
        """
        Main entry point. Returns a single topic dict:
        { topic_id, text, difficulty, mode, value_points, recycled: bool }
        """
        conn = self._conn()
        try:
            # If difficulty not specified, pick one at random too —
            # keeps things unpredictable rather than defaulting to "easy".
            if difficulty is None:
                difficulty = random.choice(["easy", "medium", "hard"])

            topic = self._pick_unseen(conn, user_id, domain_id, mode, difficulty)
            recycled = False

            if topic is None:
                # Pool exhausted for this user on this exact slice -> recycle it.
                self._recycle_pool(conn, user_id, domain_id, mode, difficulty)
                topic = self._pick_unseen(conn, user_id, domain_id, mode, difficulty)
                recycled = True

            if topic is None:
                # Truly no topics exist in this slice at all (empty content bank).
                raise NoTopicsAvailableError(
                    f"No active topics for domain={domain_id}, mode={mode}, difficulty={difficulty}"
                )

            self._mark_served(conn, user_id, topic["topic_id"])
            conn.commit()

            return {
                "topic_id": topic["topic_id"],
                "text": topic["text"],
                "difficulty": topic["difficulty"],
                "mode": mode,
                "value_points": json.loads(topic["value_points"]) if topic["value_points"] else None,
                "recycled": recycled,  # useful for UI: "you've now seen every topic here!"
            }
        finally:
            conn.close()

    def _pick_unseen(self, conn, user_id, domain_id, mode, difficulty):
        """
        Core SQL: topics in this slice MINUS topics already served to this user.
        LEFT JOIN + WHERE history.id IS NULL is the standard 'find unseen rows' pattern.
        ORDER BY RANDOM() gives true randomness among the unseen candidates.
        """
        row = conn.execute(
            """
            SELECT t.topic_id, t.text, t.difficulty, t.value_points
            FROM topics t
            LEFT JOIN user_topic_history h
                ON h.topic_id = t.topic_id AND h.user_id = ?
            WHERE t.domain_id = ?
              AND t.mode = ?
              AND t.difficulty = ?
              AND t.is_active = 1
              AND h.id IS NULL
            ORDER BY RANDOM()
            LIMIT 1
            """,
            (user_id, domain_id, mode, difficulty),
        ).fetchone()
        return row

    def _recycle_pool(self, conn, user_id, domain_id, mode, difficulty):
        """
        Wipes this user's history for ONLY this exact (domain, mode, difficulty)
        slice — not their whole history — and increments cycle_count so we
        can show them "round 2" in the UI if we want.
        """
        conn.execute(
            """
            DELETE FROM user_topic_history
            WHERE user_id = ?
              AND topic_id IN (
                  SELECT topic_id FROM topics
                  WHERE domain_id = ? AND mode = ? AND difficulty = ?
              )
            """,
            (user_id, domain_id, mode, difficulty),
        )
        conn.execute(
            """
            INSERT INTO user_pool_state (user_id, domain_id, mode, difficulty, cycle_count)
            VALUES (?, ?, ?, ?, 1)
            ON CONFLICT(user_id, domain_id, mode, difficulty)
            DO UPDATE SET cycle_count = cycle_count + 1
            """,
            (user_id, domain_id, mode, difficulty),
        )

    def _mark_served(self, conn, user_id, topic_id):
        conn.execute(
            "INSERT OR IGNORE INTO user_topic_history (user_id, topic_id, served_at) VALUES (?, ?, ?)",
            (user_id, topic_id, datetime.utcnow().isoformat()),
        )
