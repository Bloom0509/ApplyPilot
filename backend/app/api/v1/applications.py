from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.v1.schemas.applications import (
    ApplicationCreate,
    ApplicationAnalyticsResponse,
    ApplicationListResponse,
    ApplicationResponse,
    ApplicationStatus,
    ApplicationStatusCount,
    ApplicationUpdate,
)
from app.api.v1.schemas.interview_prep import InterviewPrepRequest, InterviewPrepResponse
from app.core.security import get_current_user
from app.db.models import CandidateApplication, CandidateProfile, CandidateUser
from app.db.session import get_db
from app.services.interview_prep import generate_interview_questions

router = APIRouter(prefix="/applications", tags=["applications"])
APPLICATION_STATUSES: tuple[ApplicationStatus, ...] = (
    "interested", "applied", "interviewing", "offer", "rejected", "withdrawn",
)
SUBMITTED_STATUSES = {"applied", "interviewing", "offer", "rejected"}
RESPONDED_STATUSES = {"interviewing", "offer", "rejected"}


@router.get("", response_model=ApplicationListResponse)
def list_applications(
    status_filter: ApplicationStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    user: CandidateUser = Depends(get_current_user),
) -> ApplicationListResponse:
    query = db.query(CandidateApplication).filter_by(user_id=user.id)
    if status_filter is not None:
        query = query.filter_by(status=status_filter)
    records = query.order_by(CandidateApplication.updated_at.desc(), CandidateApplication.id.desc()).all()
    return ApplicationListResponse(applications=records)


@router.get("/analytics", response_model=ApplicationAnalyticsResponse)
def get_application_analytics(
    db: Session = Depends(get_db),
    user: CandidateUser = Depends(get_current_user),
) -> ApplicationAnalyticsResponse:
    records = db.query(CandidateApplication).filter_by(user_id=user.id).all()
    status_counts = {application_status: 0 for application_status in APPLICATION_STATUSES}
    submitted = [application for application in records if application.status in SUBMITTED_STATUSES]
    responded = [application for application in submitted if application.status in RESPONDED_STATUSES]
    interview_durations = [
        (application.interviewed_at - application.applied_at).days
        for application in records
        if application.applied_at is not None
        and application.interviewed_at is not None
        and application.interviewed_at >= application.applied_at
    ]
    for application in records:
        status_counts[application.status] += 1

    return ApplicationAnalyticsResponse(
        total_applications=len(records),
        by_status=[ApplicationStatusCount(status=key, count=value) for key, value in status_counts.items()],
        submitted_count=len(submitted),
        responded_count=len(responded),
        response_rate=round(len(responded) / len(submitted) * 100, 1) if submitted else None,
        interview_count=len(interview_durations),
        average_days_to_interview=(round(sum(interview_durations) / len(interview_durations), 1)
                                   if interview_durations else None),
    )


@router.post("/{application_id}/interview-prep", response_model=InterviewPrepResponse)
def create_interview_prep(
    application_id: int,
    data: InterviewPrepRequest,
    db: Session = Depends(get_db),
    user: CandidateUser = Depends(get_current_user),
) -> InterviewPrepResponse:
    application = db.query(CandidateApplication).filter_by(id=application_id, user_id=user.id).first()
    if application is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    profile = db.query(CandidateProfile).filter_by(user_id=user.id).first()
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Create and save a career profile before generating interview practice questions.",
        )

    job_description = data.job_description.strip() if data.job_description is not None else application.job_description
    if not job_description:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Add the job description to generate role-specific questions.",
        )
    if data.job_description is not None and job_description != application.job_description:
        application.job_description = job_description
        db.commit()

    questions = generate_interview_questions(
        profile=profile,
        job_title=application.title,
        company=application.company,
        job_description=job_description,
    )
    return InterviewPrepResponse(
        job_title=application.title,
        company=application.company,
        questions=questions,
        preparation_note="These prompts are generated from your saved profile and this job description. Use accurate examples from your own experience; no answers are generated.",
    )


@router.post("", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
def create_application(
    data: ApplicationCreate,
    db: Session = Depends(get_db),
    user: CandidateUser = Depends(get_current_user),
) -> CandidateApplication:
    if data.job_id:
        existing = db.query(CandidateApplication).filter_by(user_id=user.id, job_id=data.job_id).first()
        if existing is not None:
            return existing
    application_data = data.model_dump()
    if application_data["status"] == "interviewing" and application_data["interviewed_at"] is None:
        application_data["interviewed_at"] = date.today()
    if (
        application_data["applied_at"] is not None
        and application_data["interviewed_at"] is not None
        and application_data["interviewed_at"] < application_data["applied_at"]
    ):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Interview date cannot be before the applied date")
    application = CandidateApplication(user_id=user.id, **application_data)
    db.add(application)
    db.commit()
    db.refresh(application)
    return application


@router.patch("/{application_id}", response_model=ApplicationResponse)
def update_application(
    application_id: int,
    data: ApplicationUpdate,
    db: Session = Depends(get_db),
    user: CandidateUser = Depends(get_current_user),
) -> CandidateApplication:
    application = db.query(CandidateApplication).filter_by(id=application_id, user_id=user.id).first()
    if application is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    updates = data.model_dump(exclude_unset=True)
    if any(updates.get(field) is None for field in ("title", "company", "status") if field in updates):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Title, company, and status cannot be empty")
    if updates.get("status") == "interviewing" and application.status != "interviewing" and updates.get("interviewed_at") is None:
        updates["interviewed_at"] = date.today()
    applied_at = updates.get("applied_at", application.applied_at)
    interviewed_at = updates.get("interviewed_at", application.interviewed_at)
    if applied_at is not None and interviewed_at is not None and interviewed_at < applied_at:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Interview date cannot be before the applied date")
    for field, value in updates.items():
        setattr(application, field, value)
    db.commit()
    db.refresh(application)
    return application


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(
    application_id: int,
    db: Session = Depends(get_db),
    user: CandidateUser = Depends(get_current_user),
) -> Response:
    application = db.query(CandidateApplication).filter_by(id=application_id, user_id=user.id).first()
    if application is not None:
        db.delete(application)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
