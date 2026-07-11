"""
AUTH LAYER
===========
Two separate concerns, don't confuse them:

1. PASSWORD HASHING — how we store passwords safely.
   We NEVER store the raw password. We store a one-way hash (bcrypt).
   On login, we hash what the user typed and compare hashes.
   Even if the database leaks, raw passwords are never exposed.
   bcrypt specifically is slow-by-design (~100ms) — that's a FEATURE,
   it makes brute-forcing stolen hashes impractical.

2. JWT (JSON Web Token) — how the user stays "logged in" across requests.
   HTTP is stateless — the server doesn't remember you between requests
   by default. After login, we hand the user a signed token containing
   their user_id + an expiry time. The user sends it back on every
   request (in the Authorization header). We verify the signature
   (proves WE issued it, wasn't tampered with) and read the user_id
   back out — no database lookup needed just to know who's asking.

   This is why no-repeat logic can "just work" per account: every
   request carries a verifiable user_id.
"""
import os
from datetime import datetime, timedelta
from passlib.context import CryptContext
from jose import jwt, JWTError

# In production, load this from an environment variable / secrets manager —
# never hardcode it, and never commit it to git. This is a placeholder.
SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "dev-only-secret-change-me")
ALGORITHM = "HS256"
TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 days — user stays logged in a week

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain_password: str) -> str:
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(user_id: int) -> str:
    payload = {
        "sub": str(user_id),  # "subject" — standard JWT field for who this token is about
        "exp": datetime.utcnow() + timedelta(minutes=TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> int | None:
    """Returns user_id if valid, None if invalid/expired."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return int(payload["sub"])
    except JWTError:
        return None
