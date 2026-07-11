"""
THE API
========
Exposes 4 endpoints. Each one is deliberately thin — it just validates
input, calls into auth.py or recommender.py, and returns JSON. All the
real logic lives in the modules we already built. This is a good habit:
keep HTTP handling separate from business logic, so you could swap
FastAPI for Flask/Django later without rewriting the algorithm.

Endpoints:
  POST /signup          -> create account, returns token
  POST /login            -> verify credentials, returns token
  GET  /domains          -> list all domains (public, no auth needed)
  GET  /topic             -> get next recommended topic (auth required)
  GET  /me                -> who am I (sanity-check endpoint, auth required)

Run locally with:
  uvicorn main:app --reload --port 8000
Then visit http://localhost:8000/docs for interactive Swagger UI —
FastAPI auto-generates this from the code, it's genuinely useful for
testing without writing a frontend first.
"""
import sys
import os
import sqlite3
from typing import Optional, Literal

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "algo"))
from recommender import TopicRecommender, NoTopicsAvailableError
from auth import hash_password, verify_password, create_access_token, decode_access_token

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "db", "app.db")

app = FastAPI(title="Impromptu Speaking Topic API")
recommender = TopicRecommender(DB_PATH)
bearer_scheme = HTTPBearer()


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def get_current_user_id(credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme)) -> int:
    """
    This is a FastAPI 'dependency' — a function that runs before the
    actual endpoint code, extracts+validates the token from the
    Authorization header, and hands back a clean user_id. Any endpoint
    that needs auth just adds `user_id: int = Depends(get_current_user_id)`
    as a parameter and FastAPI wires the rest up automatically.
    """
    user_id = decode_access_token(credentials.credentials)
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    return user_id


# ---------- Request/response schemas (Pydantic validates these automatically) ----------

class SignupRequest(BaseModel):
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class DomainResponse(BaseModel):
    domain_id: int
    name: str
    slug: str


class TopicResponse(BaseModel):
    topic_id: int
    text: str
    difficulty: str
    mode: str
    value_points: Optional[list[str]] = None
    recycled: bool


# ---------- Endpoints ----------

@app.post("/signup", response_model=TokenResponse)
def signup(body: SignupRequest, db: sqlite3.Connection = Depends(get_db)):
    existing = db.execute("SELECT user_id FROM users WHERE email = ?", (body.email,)).fetchone()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    hashed = hash_password(body.password)
    cur = db.execute("INSERT INTO users (email, password_hash) VALUES (?, ?)", (body.email, hashed))
    db.commit()
    user_id = cur.lastrowid

    token = create_access_token(user_id)
    return TokenResponse(access_token=token)


@app.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: sqlite3.Connection = Depends(get_db)):
    row = db.execute("SELECT user_id, password_hash FROM users WHERE email = ?", (body.email,)).fetchone()
    if row is None or not verify_password(body.password, row["password_hash"]):
        # Deliberately the SAME error for "no such user" and "wrong password" —
        # revealing which one it was lets attackers enumerate valid emails.
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token(row["user_id"])
    return TokenResponse(access_token=token)


@app.get("/domains", response_model=list[DomainResponse])
def list_domains(db: sqlite3.Connection = Depends(get_db)):
    rows = db.execute("SELECT domain_id, name, slug FROM domains").fetchall()
    return [DomainResponse(**dict(r)) for r in rows]


@app.get("/topic", response_model=TopicResponse)
def get_topic(
    domain_id: int,
    mode: Literal["generic", "trending"] = "generic",
    difficulty: Optional[Literal["easy", "medium", "hard"]] = None,
    user_id: int = Depends(get_current_user_id),
):
    try:
        result = recommender.get_topic(user_id, domain_id, mode, difficulty)
    except NoTopicsAvailableError:
        raise HTTPException(status_code=404, detail="No topics available for this domain/mode/difficulty yet")
    return TopicResponse(**result)


@app.get("/me")
def whoami(user_id: int = Depends(get_current_user_id), db: sqlite3.Connection = Depends(get_db)):
    row = db.execute("SELECT user_id, email, created_at FROM users WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row)
