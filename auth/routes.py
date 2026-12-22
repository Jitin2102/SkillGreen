from fastapi import APIRouter, Depends, HTTPException
from google.auth.exceptions import GoogleAuthError  # type: ignore
from google.auth.transport import requests as google_requests  # type: ignore
from google.oauth2 import id_token as google_id_token  # type: ignore
from sqlalchemy.orm import Session

from auth.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from config.settings import GOOGLE_CLIENT_ID
from db.database import get_db
from db.models import User
from schema.auth import (
    GoogleAuthRequest,
    Token,
    UserCreate,
    UserLogin,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=Token)
def register(payload: UserCreate, db: Session = Depends(get_db)):  # noqa: B008
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token({"sub": user.email})
    return Token(access_token=token)


@router.post("/login", response_model=Token)
def login(payload: UserLogin, db: Session = Depends(get_db)):  # noqa: B008
    user = db.query(User).filter(User.email == payload.email).first()
    if (
        not user
        or not user.hashed_password
        or not verify_password(payload.password, user.hashed_password)
    ):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token({"sub": user.email})
    return Token(access_token=token)


@router.post("/google", response_model=Token)
def google_auth(payload: GoogleAuthRequest, db: Session = Depends(get_db)):  # noqa: B008
    if not GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=500,
            detail="Google sign-in is not configured on the server (missing GOOGLE_CLIENT_ID).",
        )

    try:
        idinfo = google_id_token.verify_oauth2_token(
            payload.credential, google_requests.Request(), GOOGLE_CLIENT_ID
        )
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid Google credential.")
    except GoogleAuthError:
        raise HTTPException(
            status_code=503,
            detail="Couldn't reach Google to verify your sign-in. Please try again in a moment.",
        )

    email = (idinfo.get("email") or "").strip().lower()
    email_verified = idinfo.get("email_verified", False)
    if not email or not email_verified:
        raise HTTPException(
            status_code=401, detail="Google account email not verified."
        )

    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(email=email, hashed_password=None)
        db.add(user)
        db.commit()
        db.refresh(user)

    token = create_access_token({"sub": user.email})
    return Token(access_token=token)
