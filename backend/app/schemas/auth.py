
from datetime import datetime
from typing import Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=150)
    password: str = Field(min_length=8, max_length=128)

    station_id: Optional[int] = None

    badge_number: Optional[str] = Field(
        default=None,
        max_length=50,
    )

    role: str = "INVESTIGATOR"

    phone_number: Optional[str] = Field(
        default=None,
        max_length=20,
    )


class LoginRequest(BaseModel):

    # Backward compatibility with existing clients.
    email: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=150,
    )

    identifier: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=150,
    )

    password: str = Field(
        min_length=1,
        max_length=128,
    )

    @model_validator(mode="after")
    def require_identifier(self):

        if not (self.identifier or self.email):
            raise ValueError(
                "Email or badge number is required."
            )

        return self


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    user_id: Optional[int] = None
    email: Optional[str] = None
    role: Optional[str] = None
    station_id: Optional[int] = None


class UserResponse(BaseModel):

    model_config = ConfigDict(
        from_attributes=True
    )

    id: int
    full_name: str
    email: str

    station_id: Optional[int] = None
    badge_number: Optional[str] = None

    role: str
    phone_number: Optional[str] = None

    is_active: bool
    last_login: Optional[datetime] = None


class LoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserResponse


class PasswordChangeRequest(BaseModel):

    current_password: str = Field(
        min_length=1,
        max_length=128,
    )

    new_password: str = Field(
        min_length=8,
        max_length=128,
    )
