from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status as http_status,
)
from sqlalchemy.orm import Session

from api.dependencies import get_db
from api.schemas import (
    ClaimAssessmentResponse,
    ClaimCreateResponse,
    ClaimListResponse,
    ClaimStatusResponse,
)
from api.services import claim_service
from api.services.analysis_service import run_claim_analysis
from api.services.file_service import (
    SavedFile,
    delete_saved_files,
    save_upload_file,
)

router = APIRouter(prefix="/api/claims", tags=["claims"])


@router.post(
    "",
    response_model=ClaimCreateResponse,
    status_code=http_status.HTTP_202_ACCEPTED,
    summary="Create a new insurance claim",
)
async def create_claim(
    background_tasks: BackgroundTasks,
    user_id: str = Form(...),
    claim_type: str = Form(...),
    description: str = Form(...),
    policy_id: str = Form(...),
    files: list[UploadFile] | None = File(default=None),
    db: Session = Depends(get_db),
) -> ClaimCreateResponse:
    parsed_user_id = claim_service.parse_uuid(user_id, "user_id")
    parsed_policy_id = claim_service.parse_uuid(policy_id, "policy_id")

    claim_type = claim_type.strip()
    description = description.strip()
    if not claim_type:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="claim_type must not be empty",
        )
    if not description:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="description must not be empty",
        )

    saved_files: list[SavedFile] = []
    try:
        for upload in files or []:
            saved_files.append(await save_upload_file(upload))

        claim = claim_service.create_claim(
            db,
            user_id=parsed_user_id,
            policy_id=parsed_policy_id,
            claim_type=claim_type,
            description=description,
            saved_files=saved_files,
        )
    except Exception:
        delete_saved_files(saved_files)
        raise

    background_tasks.add_task(run_claim_analysis, claim.id)

    return ClaimCreateResponse(
        claim_id=claim.claim_id,
        status=claim.status,
        message="Claim submitted successfully",
    )


@router.get(
    "",
    response_model=ClaimListResponse,
    summary="List claims for the dashboard",
)
def list_claims(
    user_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> ClaimListResponse:
    parsed_user_id = (
        claim_service.parse_uuid(user_id, "user_id") if user_id else None
    )
    parsed_status = (
        claim_service.validate_status_filter(status) if status else None
    )

    items, total = claim_service.list_claims(
        db,
        user_id=parsed_user_id,
        status_value=parsed_status,
        skip=skip,
        limit=limit,
    )

    return ClaimListResponse(
        claims=items, total=total, skip=skip, limit=limit
    )


@router.get(
    "/{claim_id}/status",
    response_model=ClaimStatusResponse,
    summary="Get claim processing status",
)
def get_claim_status(
    claim_id: str, db: Session = Depends(get_db)
) -> ClaimStatusResponse:
    claim = claim_service.get_claim(db, claim_id)
    return ClaimStatusResponse(**claim_service.get_status(claim))


@router.get(
    "/{claim_id}/assessment",
    response_model=ClaimAssessmentResponse,
    summary="Get claim assessment",
)
def get_claim_assessment(
    claim_id: str, db: Session = Depends(get_db)
) -> ClaimAssessmentResponse:
    claim = claim_service.get_claim(db, claim_id)
    return ClaimAssessmentResponse(**claim_service.get_assessment(db, claim))
