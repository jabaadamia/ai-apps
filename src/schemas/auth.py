"""Request and response shapes for /api/v1/auth. Lengths are bounded here; meaning is checked in
src/services/auth.py, so each error names the field and says what to do."""
from pydantic import BaseModel, ConfigDict, Field


class RegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=100)
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class DeleteAccountIn(BaseModel):
    """Deleting an account asks for the password again: the confirmation AGENTS.md requires."""

    model_config = ConfigDict(extra="forbid")

    password: str = Field(max_length=256)


class UserOut(BaseModel):
    """What the browser may know about the signed-in person. Never the password hash."""

    id: str
    name: str
    email: str
