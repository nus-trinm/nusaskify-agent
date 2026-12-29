"""Demo login, logout and current identity."""
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from src.controls import identity

router = APIRouter()


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)


@router.post('/api/login')
def login(request: LoginRequest, response: Response, token: str | None = Depends(identity.session_token)) -> identity.User:
    """Simulated login: any existing demo username is accepted without a password."""
    return identity.start_session(request.username, token, response)


@router.post('/api/logout', status_code=204)
def logout(response: Response, token: str | None = Depends(identity.session_token)):
    identity.end_session(token, response)


@router.get('/api/me')
def me(user: identity.User = Depends(identity.current_user)) -> identity.User:
    return user
