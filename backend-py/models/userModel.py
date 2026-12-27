from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Annotated
from datetime import date


def check_password_bytes(value: str) -> str:
    if len(value.encode("utf-8")) > 72:
        raise ValueError("Passwords can contain at most 72 UTF-8 bytes")
    return value

class UserRes(BaseModel):
    name: Annotated[str, Field(description="Name of the user", max_length=50, min_length=1)]
    email: Annotated[EmailStr, Field(description="email id of the user")]
    purpose: Annotated[str | None, Field(default=None, description="purpose of using this application")]
    gender: Annotated[str | None, Field(default=None, description="Optional gender")]
    password: Annotated[str, Field(description="Password during signup; hashed before storage", min_length=12)]
    phone_number: Annotated[int | None, Field(default=None, description="Optional phone number", gt=999999999, lt=10000000000)]

    @field_validator("password")
    @classmethod
    def _password_length(cls, value):
        return check_password_bytes(value)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.lower()

    @field_validator("gender")
    @classmethod
    def _check_for_gender(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value.lower() not in ["male", "female", "others", "do not specify"]:
            raise ValueError("Not a valid Gender")
        return value.lower()

class User(UserRes):
    user_id: Annotated[str, Field(description="unique user id")]
    user_type: Annotated[str, Field(default="freemium", description="Either premium, freemium user or enterprise")]

    @field_validator("user_type")
    @classmethod
    def _check_type(cls, value: str) -> str:
        if value.lower() not in ["premium", "freemium", "enterprise"]:
            raise ValueError("Invalid user type")
        return value.lower()
    
class loginReq(BaseModel):
    email:Annotated[EmailStr,Field(description="email id of the user")]
    password:Annotated[str,Field(description="password in string format by the user")]

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.lower()
