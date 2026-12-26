from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=6, max_length=64)
    nickname: str | None = Field(default=None, max_length=32)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=64)


class UserOut(ORMModel):
    id: int
    username: str
    nickname: str | None = None
    role: str
    target_score: int | None = None


class AuthResponse(BaseModel):
    token: str
    user: UserOut
