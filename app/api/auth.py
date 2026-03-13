from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr
from typing import Optional, List
from sqlalchemy.orm import Session

from ..database.database import SessionLocal
from ..database.models import User
from ..core.security import (
    verify_password,
    get_password_hash,
    create_access_token,
    get_current_user,
    require_admin,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


# ---- Schemas ----

class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    username: str


class UserOut(BaseModel):
    id: int
    username: str
    email: Optional[str] = None
    role: str
    is_active: bool
    created_at: Optional[str] = None

    class Config:
        from_attributes = True


class RegisterRequest(BaseModel):
    username: str
    email: Optional[str] = None
    password: str
    role: str = "user"


# ---- Helpers ----

def _get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---- Endpoints ----

@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, db: Session = Depends(_get_db)):
    user = db.query(User).filter(User.username == body.username).first()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )

    token = create_access_token(data={"sub": user.username, "role": user.role})
    return LoginResponse(
        access_token=token,
        role=user.role,
        username=user.username,
    )


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return UserOut(
        id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        role=current_user.role,
        is_active=current_user.is_active,
        created_at=str(current_user.created_at) if current_user.created_at else None,
    )


@router.get("/users", response_model=List[UserOut])
def list_users(
    admin: User = Depends(require_admin),
    db: Session = Depends(_get_db),
):
    users = db.query(User).order_by(User.id).all()
    return [
        UserOut(
            id=u.id,
            username=u.username,
            email=u.email,
            role=u.role,
            is_active=u.is_active,
            created_at=str(u.created_at) if u.created_at else None,
        )
        for u in users
    ]


@router.post("/register", response_model=UserOut, status_code=201)
def register(
    body: RegisterRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(_get_db),
):
    if body.role not in ("admin", "user"):
        raise HTTPException(status_code=400, detail="Role must be 'admin' or 'user'")

    if db.query(User).filter(User.username == body.username).first():
        raise HTTPException(status_code=409, detail="Username already exists")

    if body.email and db.query(User).filter(User.email == body.email).first():
        raise HTTPException(status_code=409, detail="Email already in use")

    user = User(
        username=body.username,
        email=body.email,
        hashed_password=get_password_hash(body.password),
        role=body.role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return UserOut(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=str(user.created_at) if user.created_at else None,
    )


@router.delete("/users/{user_id}", status_code=200)
def delete_user(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(_get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot delete your own account")

    db.delete(user)
    db.commit()
    return {"message": f"User '{user.username}' deleted"}
