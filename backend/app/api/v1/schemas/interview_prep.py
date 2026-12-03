from typing import Literal

from pydantic import BaseModel, Field


class InterviewPrepRequest(BaseModel):
    job_description: str | None = Field(default=None, max_length=30000)


class InterviewPracticeQuestion(BaseModel):
    category: Literal["Role fit", "Job requirement", "Experience", "Skills", "Behavioral", "Growth"]
    question: str
    rationale: str
    profile_connection: str | None = None


class InterviewPrepResponse(BaseModel):
    job_title: str
    company: str
    questions: list[InterviewPracticeQuestion]
    preparation_note: str
