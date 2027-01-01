from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.config import settings
from app.db import get_db
from app.deps import current_user, require_roles
from app.models import Organization, User
from app.schemas import LoginIn, RegisterIn, TokenOut, UserCreate, UserOut
from app.security import create_token, hash_password, verify_password

router = APIRouter(tags=["auth"])


def _email_taken(db: Session, email: str) -> bool:
    return db.scalar(select(User.id).where(User.email == email)) is not None


@router.post("/auth/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if not settings.allow_registration:
        raise HTTPException(403, "Registration is disabled on this deployment")
    email = body.email.lower()
    if _email_taken(db, email):
        raise HTTPException(409, "Email already registered")
    org = Organization(name=body.org_name)
    db.add(org)
    db.flush()
    user = User(org_id=org.id, email=email, password_hash=hash_password(body.password), role="owner")
    db.add(user)
    db.flush()
    audit.record(db, org.id, user.id, "register", "organization", org.id)
    db.commit()
    return TokenOut(access_token=create_token(user.id))


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid credentials")
    return TokenOut(access_token=create_token(user.id))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, owner: User = Depends(require_roles("owner")), db: Session = Depends(get_db)):
    email = body.email.lower()
    if _email_taken(db, email):
        raise HTTPException(409, "Email already registered")
    user = User(org_id=owner.org_id, email=email, password_hash=hash_password(body.password), role=body.role)
    db.add(user)
    db.flush()
    audit.record(db, owner.org_id, owner.id, "create", "user", user.id)
    db.commit()
    return user
