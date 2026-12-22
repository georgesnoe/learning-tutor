from datetime import UTC, datetime
from typing import Literal

from beanie import Document
from pydantic import EmailStr, Field
from pymongo import IndexModel

UserRole = Literal["student", "tutor", "admin"]


class User(Document):
  email: EmailStr
  password_hash: str
  full_name: str | None = None
  role: UserRole = "student"
  is_active: bool = True
  created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
  updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

  class Settings:
    name = "users"
    indexes = [
      IndexModel([("email", 1)], unique=True, name="uq_users_email"),
    ]
