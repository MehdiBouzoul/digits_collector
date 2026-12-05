from uuid import UUID

from pydantic import BaseModel, Field


class NextDigitResponse(BaseModel):
    digit: int = Field(..., ge=0, le=9)


class SampleCreatedResponse(BaseModel):
    id: UUID
    label: int = Field(..., ge=0, le=9)
    status: str
    next_digit: int = Field(..., ge=0, le=9)


class HealthResponse(BaseModel):
    status: str
    database: str


class CommunityStatsResponse(BaseModel):
    total_samples: int = Field(..., ge=0)
    today_samples: int = Field(..., ge=0)
