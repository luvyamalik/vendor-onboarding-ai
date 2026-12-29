"""Admin review, reveal, and queue schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ReviewRequest(BaseModel):
    action: Literal["approve", "pending", "reject"]
    note: str = Field(min_length=1, max_length=2000)


class RevealRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)
    fields: list[Literal["account_number", "pan"]] = Field(default_factory=lambda: ["account_number", "pan"])
