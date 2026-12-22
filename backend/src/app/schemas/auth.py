from datetime import datetime

from beanie import PydanticObjectId
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.user import UserRole


class RegisterRequest(BaseModel):
  email: EmailStr
  password: str = Field(min_length=8, max_length=128)
  full_name: str | None = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
  email: EmailStr
  password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
  model_config = ConfigDict(from_attributes=True)

  id: PydanticObjectId
  email: EmailStr
  full_name: str | None = None
  role: UserRole
  is_active: bool
  created_at: datetime


class TokenResponse(BaseModel):
  access_token: str
  token_type: str = "bearer"
  expires_in: int


class AuthSessionResponse(BaseModel):
  user: UserResponse
  tokens: TokenResponse


class MessageResponse(BaseModel):
  detail: str
