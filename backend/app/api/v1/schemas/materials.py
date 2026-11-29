from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

MaterialType = Literal["resume", "cover_letter"]


class MaterialGenerateRequest(BaseModel):
    material_type: MaterialType
    application_id: int | None = None
    job_title: str | None = Field(default=None, max_length=300)
    company: str | None = Field(default=None, max_length=200)
    job_description: str | None = Field(default=None, max_length=30000)


class MaterialUpdate(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=75000)
    reviewed: bool | None = None


class MaterialDraftResponse(BaseModel):
    id: int
    application_id: int | None
    material_type: MaterialType
    title: str
    company: str
    content: str
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MaterialDraftListResponse(BaseModel):
    drafts: list[MaterialDraftResponse]
