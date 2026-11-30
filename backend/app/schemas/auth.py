from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("full_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 2:
            raise ValueError("Name must contain at least two non-space characters")
        return normalized


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=12, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: EmailStr
    full_name: str
    preferred_language: str


class PreferredLanguageUpdate(BaseModel):
    preferred_language: str = Field(min_length=2, max_length=12)

    @field_validator("preferred_language")
    @classmethod
    def validate_language_code(cls, value: str) -> str:
        allowed = {"en", "bn", "hi", "as", "or", "ta", "te", "brx", "sat", "gon", "unr", "kha", "grt", "trp"}
        if value not in allowed:
            raise ValueError("Choose a language from the language registry")
        return value
