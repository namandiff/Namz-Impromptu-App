-- ============================================================
-- IMPROMPTU SPEAKING TOPIC RECOMMENDER — DATABASE SCHEMA
-- ============================================================
-- Design principle: separate WHAT topics exist (topics table)
-- from WHO has seen WHAT (user_topic_history table).
-- This lets the algorithm answer "what hasn't this user seen"
-- with a single indexed query instead of scanning history.

-- ---------- USERS ----------
CREATE TABLE users (
    user_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    email           TEXT UNIQUE NOT NULL,
    password_hash   TEXT NOT NULL,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------- DOMAINS ----------
-- Politics, Tech, Society, Environment, Business, Sports,
-- Entertainment, Science & Health, Philosophy & Ethics, Personal/Abstract
CREATE TABLE domains (
    domain_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT UNIQUE NOT NULL,
    slug            TEXT UNIQUE NOT NULL
);

-- ---------- TOPICS ----------
-- Both "generic" and "trending" topics live in the same table,
-- distinguished by `mode`. Trending ones get overwritten/added
-- during the daily refresh job (Phase 2); generic ones are a
-- stable hand-curated bank.
CREATE TABLE topics (
    topic_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    domain_id       INTEGER NOT NULL REFERENCES domains(domain_id),
    text            TEXT NOT NULL,
    mode            TEXT NOT NULL CHECK (mode IN ('generic', 'trending')),
    difficulty      TEXT NOT NULL CHECK (difficulty IN ('easy', 'medium', 'hard')),
    value_points    TEXT,              -- JSON array, only populated for trending topics
    source_url      TEXT,              -- where the trend was pulled from (trending only)
    is_active       BOOLEAN DEFAULT 1, -- lets us retire stale trending topics without deleting history
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at      TIMESTAMP          -- trending topics can auto-expire (e.g. 14 days)
);

CREATE INDEX idx_topics_domain_mode_diff ON topics(domain_id, mode, difficulty, is_active);

-- ---------- USER TOPIC HISTORY ----------
-- One row per (user, topic) the moment it's served. This is the
-- source of truth for "has this user seen this topic".
CREATE TABLE user_topic_history (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(user_id),
    topic_id        INTEGER NOT NULL REFERENCES topics(topic_id),
    served_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, topic_id)
);

CREATE INDEX idx_history_user ON user_topic_history(user_id, topic_id);

-- ---------- USER DOMAIN POOL STATE ----------
-- Tracks whether a user has exhausted a given (domain, mode, difficulty)
-- pool, so the algorithm knows when to "reset" that specific slice
-- instead of checking counts on every request.
CREATE TABLE user_pool_state (
    user_id         INTEGER NOT NULL REFERENCES users(user_id),
    domain_id       INTEGER NOT NULL REFERENCES domains(domain_id),
    mode            TEXT NOT NULL CHECK (mode IN ('generic', 'trending')),
    difficulty      TEXT NOT NULL CHECK (difficulty IN ('easy', 'medium', 'hard')),
    cycle_count     INTEGER DEFAULT 0,  -- how many times this pool has fully reset
    PRIMARY KEY (user_id, domain_id, mode, difficulty)
);
