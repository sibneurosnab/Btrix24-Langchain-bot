from datetime import datetime, timedelta
from typing import Optional

from fastapi import Cookie, Depends, Header, HTTPException, Request
from jose import JWTError, jwt
from pydantic import BaseModel, Field

from .config import settings
from .models.common import Role

# Секретные ключи берём из настроек
SECRET_KEY = settings.JWT_SECRET_KEY
ALGORITHM = "HS256"


class TokenData(BaseModel):
    username: Optional[str] = None
    scopes: list[Role] = Field(default_factory=list)


async def verify_jwt_token(
    request: Request,
    authorization: Optional[str] = Header(None),
    access_token: Optional[str] = Cookie(None),
):
    """Проверяет JWT токен из заголовка Authorization или cookie."""
    # Пытаемся получить токен из заголовка или cookie
    token: str
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ")[1]
    elif access_token:
        token = access_token
    else:
        raise HTTPException(status_code=401, detail="Not authenticated")

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub", "")
        scopes: list = payload.get("scopes", [])

        if username is None:
            raise HTTPException(status_code=401, detail="Invalid token")

        token_data = TokenData(username=username, scopes=scopes)
        # Сохраняем пользователя и его роли в request.state
        request.state.user_id = token_data.username
        request.state.scopes = token_data.scopes
        return token_data

    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")


# ──────────────────────────── Dependencies ──────────────────────────────


class AdminAccess:
    """Проверка прав администратора"""

    async def __call__(self, request: Request, token_data=Depends(verify_jwt_token)):
        if "admin" not in token_data.scopes:
            raise HTTPException(status_code=403, detail="Admin access required")
        request.state.user_id = token_data.username
        request.state.scopes = token_data.scopes
        return token_data


class DirectorAccess:
    """Проверка прав директора"""

    async def __call__(self, request: Request, token_data=Depends(verify_jwt_token)):
        if "director" not in token_data.scopes and "admin" not in token_data.scopes:
            raise HTTPException(status_code=403, detail="Director access required")
        request.state.user_id = token_data.username
        request.state.scopes = token_data.scopes
        return token_data


class EmployeeAccess:
    """Проверка прав сотрудника (или выше)"""

    async def __call__(self, request: Request, token_data=Depends(verify_jwt_token)):
        allowed_scopes = ["employee", "director", "admin"]
        if not any(scope in token_data.scopes for scope in allowed_scopes):
            raise HTTPException(status_code=403, detail="Employee access required")
        request.state.user_id = token_data.username
        request.state.scopes = token_data.scopes
        return token_data


# Alias для обратной совместимости
ChatAccess = EmployeeAccess()  # Чат доступен всем сотрудникам


def create_jwt_token(
    username: str,
    scopes: list[Role] | None = None,
    expires_delta: timedelta = timedelta(hours=24),
) -> str:
    """Создаёт JWT токен для пользователя с временем жизни."""
    if scopes is None:
        scopes = ["employee"]

    expire = datetime.utcnow() + expires_delta
    data = {"sub": username, "scopes": scopes, "exp": expire}
    return jwt.encode(data, SECRET_KEY, algorithm=ALGORITHM)
