"""
FastAPI dependency functions.
All route parameters that aren't simple path/query args come from here.
This keeps routes thin and makes mocking in tests trivial.
"""
from typing import Annotated, AsyncGenerator

import structlog
from fastapi import Depends, Header, HTTPException, status, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db

logger = structlog.get_logger(__name__)

# ── Database ────────────────────────────────────────────────────────────────
DBSession = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    db: AsyncSession = Depends(get_db)
):
    if not authorization or not authorization.startswith("Bearer "):
        return None
    
    token = authorization.split(" ")[1]
    try:
        import jwt
        from app.core.config import settings
        from app.core.security import ALGORITHM
        from app.models.user import User
        from sqlalchemy import select
        
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
            
        stmt = select(User).where(User.id == user_id, User.is_active == True)
        result = await db.execute(stmt)
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")
            
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

async def get_current_user_id(
    user = Depends(get_current_user)
) -> str | None:
    return user.id if user else None

async def require_current_user(
    user = Depends(get_current_user)
):
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )
    return user

async def require_current_user_id(
    user = Depends(require_current_user)
) -> str:
    return user.id

async def require_researcher(
    user = Depends(require_current_user)
):
    from app.models.enums import UserRole
    if user.role not in (UserRole.RESEARCHER, UserRole.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requires RESEARCHER or ADMIN role",
        )
    return user

async def require_admin(
    user = Depends(require_current_user)
):
    from app.models.enums import UserRole
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Requires ADMIN role",
        )
    return user

CurrentUserID = Annotated[str, Depends(require_current_user_id)]
OptionalUserID = Annotated[str | None, Depends(get_current_user_id)]


# ── Rate limiting ───────────────────────────────────────────────────────────
from app.core.rate_limit import creation_rate_limit, auth_rate_limit

async def rate_limit_creation(request: Request):
    return await creation_rate_limit(request)


RateLimited = Annotated[None, Depends(rate_limit_creation)]
