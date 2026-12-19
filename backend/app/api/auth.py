from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import limit_login, limit_refresh
from app.models.enums import ActorType
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenResponse, UserOut
from app.services.audit_service import log_audit_event
from app.services.auth_service import (
    authenticate_user,
    issue_user_tokens,
    refresh_user_tokens,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

REFRESH_COOKIE_NAME = "printmate_refresh"
REFRESH_COOKIE_PATH = "/api/auth"


def _refresh_cookie_settings(request: Request | None = None) -> dict:
    settings = get_settings()
    is_prod = settings.APP_ENV.strip().lower() == "production"
    mode = settings.REFRESH_COOKIE_SECURE.strip().lower()
    if mode == "auto":
        scheme = request.url.scheme if request is not None else ("https" if is_prod else "http")
        secure = scheme == "https"
    else:
        secure = mode == "always"
    samesite = settings.REFRESH_COOKIE_SAMESITE.strip().lower()
    if samesite == "auto":
        samesite = "none" if secure else "lax"
    return {
        "httponly": True,
        "path": REFRESH_COOKIE_PATH,
        "secure": secure,
        "samesite": samesite,
    }


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(limit_login)])
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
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
    token_resp, raw_refresh = issue_user_tokens(user)
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_refresh,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        **_refresh_cookie_settings(request),
    )
    return token_resp


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(limit_refresh)])
def refresh_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh cookie missing.",
        )
    token_resp, new_refresh = refresh_user_tokens(db, raw_refresh)
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=new_refresh,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        **_refresh_cookie_settings(request),
    )
    return token_resp


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, str]:
    cookie_cfg = _refresh_cookie_settings(request)
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=cookie_cfg["path"],
        secure=cookie_cfg["secure"],
        httponly=cookie_cfg["httponly"],
        samesite=cookie_cfg["samesite"],
    )
    return {"status": "ok"}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)
