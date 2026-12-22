from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from schema.user_input import EducationType, IndustryType


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    years_experience: int | None = Field(default=None, ge=0, le=50)
    current_industry: IndustryType | None = None
    education_level: EducationType | None = None
    has_esg_certification: bool | None = None


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    years_experience: int | None = None
    current_industry: str | None = None
    education_level: str | None = None
    has_esg_certification: bool = False
    updated_at: datetime | None = None


class AssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    predicted_category: str
    confidence: float | None = None
    pillar_breakdown: dict | None = None
    weakest_pillar: str | None = None
    created_at: datetime | None = None
