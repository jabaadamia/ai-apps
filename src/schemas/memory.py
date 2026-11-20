"""Shapes for what MockMate remembers (docs/state-contract.md)."""
from pydantic import BaseModel


class PreferenceOut(BaseModel):
    """What the remember_preference tool stored, returned to the model."""

    topics: list[str]
    difficulty: str | None
    round: str | None
    kept_for: str
    delete_with: str
    note: str
