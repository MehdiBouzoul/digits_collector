from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

VerificationDecisionType = Literal["approved", "rejected"]


class VerificationSampleResponse(BaseModel):
    id: UUID
    label: int = Field(..., ge=0, le=9)
    image_url: str


class VerificationDecisionRequest(BaseModel):
    decision: VerificationDecisionType
    reviewer_id: str | None = Field(default=None, max_length=128)

    @field_validator("reviewer_id", mode="before")
    @classmethod
    def _normalize_reviewer_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = str(value).strip()
        return trimmed or None


class VerificationDecisionResponse(BaseModel):
    id: UUID
    label: int = Field(..., ge=0, le=9)
    verification_status: VerificationDecisionType
    verified_at: datetime
    verified_by: str | None = None


class VerificationStatsResponse(BaseModel):
    total_samples: int = Field(..., ge=0)
    pending_samples: int = Field(..., ge=0)
    approved_samples: int = Field(..., ge=0)
    rejected_samples: int = Field(..., ge=0)
