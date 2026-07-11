# Namz-Impromptu-App
The app is an im promptu website, where the user would be enchancing his impromptu speaking skills, the knowledge, trends and news related to the domains of topics provided. The user can also choose the difficulty of the topic. The user will choose a domain, and the difficulty of the topic, which the user will speak about for the next 2 minutes.
# Impromptu — AI-Assisted Impromptu Speaking Practice

A website that gives you a speaking topic, a domain, and a difficulty
you pick — then puts you through a real prep-and-speak cycle with a
countdown timer, exactly like a competitive impromptu round.

This document explains three things: how the site works for a user,
how the algorithm underneath it is actually coded, and what languages
and skills went into building it.

---

## 1. How the website works (user's point of view)

**Setup screen**
1. Enter a speaker name (stands in for a real account in this prototype).
2. Pick a **domain** — Politics, Technology, Society, Environment,
   Business, Sports, Entertainment, Science & Health, Philosophy, or
   Personal/Abstract.
3. Pick a **mode**:
   - **Generic** — a curated bank of evergreen topics, easier to speak on.
   - **Trending** — topics reframed from real current news, each with
     4 prep "value points" (facts + a FOR angle + an AGAINST angle).
4. Pick a **difficulty** (Easy / Medium / Hard / Any).
5. Pick a **speaking time** (60 / 90 / 120 seconds).
6. Hit **Get Topic**.

**Prep phase**
- A 60-second countdown starts, shown as a closing ring (amber for
  Generic, shifts to red under 20% time left).
- If the topic is Trending, the 4 value points fade in one at a time
  underneath — enough to build an angle before you have to speak.
- You can skip straight to speaking early if you're ready.

**Speaking phase**
- The ring turns teal, a pulsing "live" dot appears, and the timer
  counts down your chosen speaking length.
- You can end early.

**Done screen**
- Shows the topic you just spoke on.
- "New topic, same settings" repeats the cycle without repicking
  domain/mode/difficulty.
- The **same topic will not be shown to you again** in that exact
  domain + mode + difficulty combination until you've been served
  every other topic in it at least once.

---

## 2. How the algorithm is actually coded

The core problem the algorithm solves is **"pick a random topic this
specific user hasn't seen yet, and only start repeating once they've
seen everything."** That's a harder problem than it sounds once you
think about performance and fairness — here's the reasoning, step by
step.

### 2.1 Why not just "pick random and re-roll if seen"?

The naive approach: pick a random topic, check if the user has seen
it, re-roll if so. This works fine at first but gets **slower and
slower** the more of the pool a user has already seen — near the end
of a pool, you might re-roll dozens of times before landing on the one
unseen topic left. It also doesn't scale — you're doing wasted work.

### 2.2 Why not "shuffle the whole pool once and step through it"?

This avoids the re-roll problem, but gives every user a **fixed
order** — user A and user B doing the same domain always see topics
in the same sequence, and it's not truly random each time. The user
who requested this project specifically wanted no fixed order, ever.

### 2.3 The actual approach: set difference

```
unseen_topics = all_topics_in_slice − topics_already_shown_to_this_user
pick_one_uniformly_at_random(unseen_topics)
```

This is computed fresh on every request using a single SQL query
(`LEFT JOIN ... WHERE history.id IS NULL`, see `algo/recommender.py`).
It's O(pool size) once per request, gives **true randomness** among
whatever remains unseen, and needs no re-rolling.

**When `unseen_topics` is empty** (the user has seen everything in
that exact domain+mode+difficulty slice), the algorithm "recycles":
it wipes that user's seen-history for *only that slice* (not their
whole account), bumps a `cycle_count` counter, and re-runs the same
selection against the now-full pool again. This is why topics
eventually repeat, but strictly only after every alternative has been
exhausted first.

Critically, this recycling happens **per slice**, not globally — a
user who's exhausted "Technology, Generic, Easy" can still get fresh,
never-seen topics in "Technology, Generic, Hard" or "Politics,
Generic, Easy", because each (domain, mode, difficulty) combination
tracks its own independent seen-history.

### 2.4 Database design behind it

Three tables carry the logic (`db/schema.sql`):

| Table | Purpose |
|---|---|
| `topics` | Every topic that exists, tagged by domain, mode, difficulty |
| `user_topic_history` | One row per (user, topic) the moment it's ever served |
| `user_pool_state` | Tracks how many times a given slice has fully recycled |

`topics` holds **both** generic and trending content in one table,
distinguished by a `mode` column. This is a deliberate design choice —
it means the exact same selection algorithm serves both modes with
zero extra code, since to the algorithm a trending topic is just a
topic with `mode='trending'` and a populated `value_points` field.

### 2.5 The trending pipeline — where the AI actually gets used

Trending topics aren't generated live per request (too slow, too
expensive, and inconsistent between users on the same day). Instead,
a **daily batch job** (`algo/daily_refresh.py`) runs once and caches
results for everyone:

1. **Fetch** (`trend_fetcher.py`) — pulls raw current headlines per
   domain via Google News RSS. No AI involved here, pure data fetching.
2. **Reframe + Enrich** (`topic_generator.py`) — this is the one AI
   call in the whole pipeline. A raw headline like *"Tesla rolls out
   driverless Robotaxi service in Miami without a safety monitor"*
   isn't a speaking topic — it's a statement. One call to Claude
   (`claude-sonnet-4-6`) turns it into:
   - a debatable question ("Should self-driving cars be allowed to
     operate with zero human oversight?")
   - a difficulty tag (easy/medium/hard, based on how much background
     knowledge is needed)
   - 4 value points, deliberately including at least one FOR angle and
     one AGAINST angle, so the speaker has ammunition for either side
3. **Store** — inserted into the same `topics` table as generic
   content, with a 14-day expiry (`expires_at`), after which it's
   marked inactive and no longer served.

This runs roughly ~50 AI calls a day total across the whole site
(10 domains × ~5 kept headlines each) — not per user, per request.
That's the general pattern behind almost every real "AI-powered"
product feature: batch-process once with the model, cache the result,
serve it cheaply to everyone afterward. Very few production systems
call an LLM live on every single user click.

### 2.6 Auth — how "this specific user" is known

- **Signup/login** (`api/auth.py`) hash passwords with **bcrypt**
  (via `passlib`) — the raw password is never stored, only a one-way
  hash. Even a full database leak doesn't expose passwords directly.
- On successful login, the server issues a **JWT** (JSON Web Token) —
  a signed token containing the user's ID and an expiry date. The
  browser sends this back on every request in the `Authorization`
  header. The server verifies the signature and reads the user ID
  back out, with no database lookup needed just to know who's asking.
  This is what lets the no-repeat logic work per-account.

### 2.7 The frontend's copy of the algorithm

The deployed frontend prototype (`frontend/index.html`) doesn't talk
to the real backend (a browser can't reach a database sitting in a
build sandbox) — it re-implements the exact same unseen-set + recycle
logic in plain JavaScript, with persistence handled by a small storage
abstraction that:
- uses Claude's artifact storage API when running inside Claude,
- falls back to the browser's `localStorage` when opened as a normal
  file or hosted elsewhere,
- falls back further to an in-memory object if even that's blocked.

This is the **only** part of the frontend that would change in a real
deployment — swap the local `pickTopic()` function for a `fetch()`
call to the real `/topic` API endpoint, and every timer, animation,
and screen stays exactly as-is.

---

## 3. Languages, frameworks, and tools used

| Layer | Language / Tool | Why |
|---|---|---|
| Database | **SQL** (SQLite) | Schema definition, the core unseen-topic query |
| Algorithm & backend | **Python 3** | Recommender logic, trend pipeline, API |
| Backend framework | **FastAPI** | REST API, auto-validates requests, auto-generates interactive docs |
| Server | **Uvicorn** | ASGI server that actually runs the FastAPI app |
| Auth | **passlib[bcrypt]**, **python-jose** | Password hashing, JWT issue/verify |
| Trend fetching | **feedparser** | Parses Google News RSS feeds |
| AI generation | **Anthropic API** (`claude-sonnet-4-6`) | Reframes headlines into topics + generates value points |
| Frontend | **HTML, CSS, vanilla JavaScript** | UI, timers, SVG ring animation — no framework, kept deliberately simple |
| Frontend graphics | **Inline SVG** | The countdown ring is hand-drawn SVG with a dynamically updated `stroke-dashoffset`, not an image or library |

No build step, no bundler, no framework (React/Vue) was used on the
frontend on purpose — the whole UI is one dependency-free HTML file,
which is the easiest possible thing to host, self-audit, and hand off.

---

## 4. Skills required to build (and extend) this project

If you're using this project to learn, here's what each phase actually
teaches:

1. **Database design** — normalizing data into separate tables
   (topics vs. history vs. state) instead of one giant table; indexes;
   foreign keys.
2. **Algorithmic thinking** — recognizing "don't repeat until
   exhausted" as a set-difference problem rather than reaching for the
   first idea (random + re-roll) that comes to mind.
3. **REST API design** — resource-oriented endpoints, status codes
   (401 vs 404 vs 400), request/response schemas.
4. **Authentication fundamentals** — password hashing vs. encryption
   (they're not the same thing), what a JWT actually contains and why
   it removes the need for a database lookup on every request.
5. **Prompt engineering** — writing a system prompt that reliably
   returns structured JSON from an LLM, including defensive parsing
   for when it doesn't.
6. **Pipeline/batch-job thinking** — understanding when to call an AI
   model live vs. on a schedule, and why that decision matters for
   cost and speed at scale.
7. **Frontend fundamentals** — DOM manipulation, CSS custom
   properties (design tokens), SVG for custom graphics, `async/await`
   for API calls, graceful fallbacks when a browser API isn't
   available.
8. **Debugging across environments** — the `window.storage` bug we
   just fixed is a real lesson: code that works in the environment you
   built it in can silently break in a different one. Always test in
   the actual target environment before shipping.

---

## 5. Project structure

```
impromptu-speak/
├── db/
│   ├── schema.sql          # 5-table schema: users, domains, topics,
│   │                       #   history, pool state
│   └── app.db              # SQLite database file (generated by seed script)
├── seed/
│   └── seed_data.py        # Seeds domains + sample generic topic bank
├── algo/
│   ├── recommender.py      # Core selection algorithm (unseen-set + recycle)
│   ├── test_recommender.py # Proof-of-correctness test script
│   ├── trend_fetcher.py    # Stage 1: pulls raw headlines via RSS
│   ├── topic_generator.py  # Stage 2+3: reframes headlines via Claude API
│   └── daily_refresh.py    # Orchestrates the daily trending-topic job
├── api/
│   ├── auth.py              # Password hashing + JWT issue/verify
│   └── main.py               # FastAPI app — 5 endpoints
└── frontend/
    └── index.html            # Self-contained UI (HTML/CSS/JS, no build step)
```

---

## 6. Running it yourself

```bash
# 1. Install dependencies
pip install fastapi uvicorn "passlib[bcrypt]" "bcrypt==4.0.1" \
            "python-jose[cryptography]" email-validator \
            feedparser anthropic --break-system-packages

# 2. Seed the database
cd seed && python3 seed_data.py

# 3. Run the backend API
cd ../api && uvicorn main:app --reload --port 8000
# Visit http://localhost:8000/docs for interactive API testing

# 4. (Optional) Run the daily trend refresh — needs ANTHROPIC_API_KEY set
export ANTHROPIC_API_KEY=your_key_here
cd ../algo && python3 daily_refresh.py

# 5. Open the frontend
# Just open frontend/index.html directly in a browser — no server needed
```

**Important version note:** `passlib`'s bcrypt handler breaks with
`bcrypt` versions ≥4.1 (a real, currently-open compatibility bug in
that library). Pin `bcrypt==4.0.1` exactly, or signup/login will
throw a 500 error with a confusing traceback.

---

## 7. What's not built yet (roadmap)

- Frontend currently uses mock local data instead of calling the real
  API — connecting `fetch()` calls in `index.html` to the FastAPI
  endpoints is the main remaining wiring.
- No real hosting/deployment yet (Railway, Render, or Fly.io are
  reasonable low-cost starting points for the backend; the frontend
  can be static-hosted anywhere, e.g. Vercel/Netlify/GitHub Pages).
- SQLite is fine for development and low traffic; a real launch with
  many concurrent users should move to Postgres.
- No rate limiting, email verification, or password reset flow yet —
  needed before this handles real user accounts in public.
- `daily_refresh.py` needs to actually be scheduled (a cron entry or
  a cloud scheduled function) — right now it only runs when you
  manually invoke it.
