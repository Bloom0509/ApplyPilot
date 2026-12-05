from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.v1.schemas.materials import (
    MaterialDraftListResponse,
    MaterialDraftResponse,
    MaterialGenerateRequest,
    MaterialUpdate,
)
from app.core.security import get_current_user
from app.db.models import (
    ApplicationMaterialDraft,
    CandidateApplication,
    CandidateProfile,
    CandidateUser,
)
from app.db.session import get_db
from app.services.materials import generate_material
from app.services.material_exports import create_docx, create_pdf, export_filename

router = APIRouter(prefix="/materials", tags=["application materials"])
EXPORT_FORMATS = {
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", create_docx),
    "pdf": ("application/pdf", create_pdf),
}


@router.get("", response_model=MaterialDraftListResponse)
def list_material_drafts(
    application_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    user: CandidateUser = Depends(get_current_user),
) -> MaterialDraftListResponse:
    query = db.query(ApplicationMaterialDraft).filter_by(user_id=user.id)
    if application_id is not None:
        query = query.filter_by(application_id=application_id)
    drafts = query.order_by(ApplicationMaterialDraft.updated_at.desc(), ApplicationMaterialDraft.id.desc()).all()
    return MaterialDraftListResponse(drafts=drafts)


@router.post("/generate", response_model=MaterialDraftResponse, status_code=status.HTTP_201_CREATED)
def create_material_draft(
    data: MaterialGenerateRequest,
    db: Session = Depends(get_db),
    user: CandidateUser = Depends(get_current_user),
) -> ApplicationMaterialDraft:
    profile = db.query(CandidateProfile).filter_by(user_id=user.id).first()
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Create and save a career profile before generating application materials.",
        )

    application = None
    if data.application_id is not None:
        application = db.query(CandidateApplication).filter_by(
            id=data.application_id, user_id=user.id
        ).first()
        if application is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    job_title = (data.job_title or (application.title if application else "")).strip()
    company = (data.company or (application.company if application else "")).strip()
    if not job_title or not company:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Job title and company are required when generating a standalone draft.",
        )
    job_description = data.job_description
    if job_description is None and application is not None:
        job_description = application.job_description
    elif application is not None:
        application.job_description = job_description.strip() or None
        job_description = application.job_description

    draft = ApplicationMaterialDraft(
        user_id=user.id,
        application_id=application.id if application else None,
        material_type=data.material_type,
        title=job_title,
        company=company,
        content=generate_material(
            material_type=data.material_type,
            profile=profile,
            job_title=job_title,
            company=company,
            job_description=job_description,
        ),
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft


@router.patch("/{draft_id}", response_model=MaterialDraftResponse)
def update_material_draft(
    draft_id: int,
    data: MaterialUpdate,
    db: Session = Depends(get_db),
    user: CandidateUser = Depends(get_current_user),
) -> ApplicationMaterialDraft:
    draft = db.query(ApplicationMaterialDraft).filter_by(id=draft_id, user_id=user.id).first()
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material draft not found")
    updates = data.model_dump(exclude_unset=True)
    if any(updates.get(field) is None for field in ("content", "reviewed") if field in updates):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Content and reviewed must have values")
    if "content" in updates:
        draft.content = updates["content"]
        draft.reviewed_at = None
    if "reviewed" in updates:
        draft.reviewed_at = datetime.now(timezone.utc) if updates["reviewed"] else None
    db.commit()
    db.refresh(draft)
    return draft


@router.get("/{draft_id}/export")
def export_material_draft(
    draft_id: int,
    format: str = Query(pattern="^(pdf|docx)$"),
    db: Session = Depends(get_db),
    user: CandidateUser = Depends(get_current_user),
) -> StreamingResponse:
    draft = db.query(ApplicationMaterialDraft).filter_by(id=draft_id, user_id=user.id).first()
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material draft not found")
    if draft.reviewed_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Review and save this draft before exporting it.",
        )

    media_type, export = EXPORT_FORMATS[format]
    content = export(
        material_type=draft.material_type,
        title=draft.title,
        company=draft.company,
        content=draft.content,
    )
    filename = export_filename(draft.material_type, draft.title, draft.company, format)
    return StreamingResponse(
        iter([content]),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_material_draft(
    draft_id: int,
    db: Session = Depends(get_db),
    user: CandidateUser = Depends(get_current_user),
) -> Response:
    draft = db.query(ApplicationMaterialDraft).filter_by(id=draft_id, user_id=user.id).first()
    if draft is not None:
        db.delete(draft)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
