from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import limit_login
from app.models.enums import ActorType
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshRequest, TokenResponse, UserOut
from app.services.audit_service import log_audit_event
from app.services.auth_service import (
    authenticate_user,
    issue_user_tokens,
    refresh_user_tokens,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(limit_login)])
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    user = authenticate_user(db, payload.username_or_email, payload.password)
    log_audit_event(
        db,
        actor_type=ActorType.ADMIN if user.role.value == "ADMIN" else ActorType.CUSTOMER,
        actor_id=str(user.id),
        action="USER_LOGIN",
        resource_type="User",
        resource_id=str(user.id),
        ip_address=request.client.host if request.client else None,
        details={"role": user.role.value},
    )
    db.commit()
    return issue_user_tokens(user)


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    return refresh_user_tokens(db, payload.refresh_token)


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)
