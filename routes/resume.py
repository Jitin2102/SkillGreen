import io
import logging
import os
import uuid
import zipfile

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from auth.dependencies import get_current_user
from db.database import get_db
from db.models import Assessment, Resume, User
from resume.infer_fields import infer_predict_fields_from_skills
from resume.parser import extract_text
from resume.skill_gap import compute_skill_gap, next_category_up
from resume.skills import extract_skills

logger = logging.getLogger("skillgreen.resume")
router = APIRouter(prefix="/resume", tags=["resume"])

UPLOAD_DIR = "uploads/resumes"
ALLOWED_EXTENSIONS = {".pdf", ".docx"}
MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024
MAX_DOCX_UNCOMPRESSED_BYTES = 20 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024

os.makedirs(UPLOAD_DIR, exist_ok=True)


def _validate_file_content(ext: str, contents: bytes) -> None:
    if ext == ".pdf":
        if not contents.startswith(b"%PDF-"):
            raise HTTPException(status_code=400, detail="File is not a valid PDF.")
    elif ext == ".docx":
        try:
            with zipfile.ZipFile(io.BytesIO(contents)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise HTTPException(
                        status_code=400, detail="File is not a valid DOCX document."
                    )
                total = sum(info.file_size for info in zf.infolist())
                if total > MAX_DOCX_UNCOMPRESSED_BYTES:
                    raise HTTPException(
                        status_code=400, detail="DOCX expands beyond safe size limit."
                    )
        except zipfile.BadZipFile:
            raise HTTPException(status_code=400, detail="File is not a valid DOCX document.")


@router.post("/upload")
async def upload_resume(
    file: UploadFile = File(...),  # noqa: B008
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")

    safe_name = os.path.basename(file.filename)[:255]
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400, detail="Only PDF and DOCX files are supported."
        )

    chunks = []
    total_size = 0
    while True:
        chunk = await file.read(CHUNK_SIZE)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > MAX_FILE_SIZE_BYTES:
            raise HTTPException(status_code=400, detail="File too large (max 5MB).")
        chunks.append(chunk)
    contents = b"".join(chunks)

    _validate_file_content(ext, contents)

    stored_name = f"{current_user.id}_{uuid.uuid4().hex[:10]}{ext}"
    storage_path = os.path.join(UPLOAD_DIR, stored_name)
    with open(storage_path, "wb") as f:  # noqa: ASYNC230
        f.write(contents)

    resume = Resume(
        user_id=current_user.id,
        original_filename=safe_name,
        storage_path=storage_path,
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)

    try:
        resume.raw_text = extract_text(storage_path)
        resume.extracted_skills = extract_skills(resume.raw_text)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Resume parsing failed for resume_id=%s", resume.id)

    return {
        "id": resume.id,
        "filename": resume.original_filename,
        "status": "uploaded",
        "parsed": resume.raw_text is not None,
        "extracted_skills": resume.extracted_skills,
    }


@router.get("/list")
def list_resumes(
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    resumes = (
        db.query(Resume)
        .filter(Resume.user_id == current_user.id)
        .order_by(Resume.uploaded_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "filename": r.original_filename,
            "uploaded_at": r.uploaded_at,
            "has_extracted_skills": r.extracted_skills is not None,
        }
        for r in resumes
    ]


@router.get("/{resume_id}")
def get_resume(
    resume_id: int,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    resume = (
        db.query(Resume)
        .filter(Resume.id == resume_id, Resume.user_id == current_user.id)
        .first()
    )
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found.")

    return {
        "id": resume.id,
        "filename": resume.original_filename,
        "uploaded_at": resume.uploaded_at,
        "raw_text": resume.raw_text,
        "extracted_skills": resume.extracted_skills,
    }


@router.delete("/{resume_id}", status_code=204)
def delete_resume(
    resume_id: int,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    resume = (
        db.query(Resume)
        .filter(Resume.id == resume_id, Resume.user_id == current_user.id)
        .first()
    )
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found.")

    path = resume.storage_path
    db.delete(resume)
    db.commit()

    try:
        if path and os.path.exists(path):
            os.remove(path)
    except OSError:
        logger.warning("Could not delete resume file on disk for resume_id=%s", resume_id)

    return Response(status_code=204)


@router.get("/{resume_id}/skill-gap")
def get_skill_gap(
    resume_id: int,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    resume = (
        db.query(Resume)
        .filter(Resume.id == resume_id, Resume.user_id == current_user.id)
        .first()
    )
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found.")
    if resume.extracted_skills is None:
        raise HTTPException(
            status_code=400,
            detail="This resume hasn't been parsed for skills yet.",
        )

    latest_assessment = (
        db.query(Assessment)
        .filter(Assessment.user_id == current_user.id)
        .order_by(Assessment.created_at.desc())
        .first()
    )

    if latest_assessment:
        current_category = latest_assessment.predicted_category
        target_category = next_category_up(current_category)
    else:
        current_category = None
        target_category = "Medium"

    gap = compute_skill_gap(resume.extracted_skills, target_category)
    gap["current_category"] = current_category
    return gap


@router.get("/{resume_id}/inferred-fields")
def get_inferred_fields(
    resume_id: int,
    current_user: User = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
):
    resume = (
        db.query(Resume)
        .filter(Resume.id == resume_id, Resume.user_id == current_user.id)
        .first()
    )
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found.")
    if resume.extracted_skills is None:
        raise HTTPException(
            status_code=400,
            detail="This resume hasn't been parsed for skills yet.",
        )

    return infer_predict_fields_from_skills(resume.extracted_skills, resume.raw_text)
