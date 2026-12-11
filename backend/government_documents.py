"""
Government Portal - Documents & Guidelines page.
Files are stored under uploads/government_documents/ next to this file
(the same uploads/ root document.py uses for school documents).

Nutrition norm CSVs (doc_type "Nutrition Guideline", .csv) go through two extra steps:
  POST .../norms/preview  -> checks the file and returns the rows or errors; saves nothing
  POST .../norms/apply    -> saves the norms the planner reads, and keeps the CSV in the library
"""
import os
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from government_models import GovernmentDocument
from government_common import get_db, get_admin_profile_or_404
from models import MealNutritionTarget, NutritionMicronutrientNorm
from norm_rules import ACTIVE, parse_norm_bytes

router = APIRouter(prefix="/government/documents", tags=["Government - Documents"])

UPLOAD_ROOT = os.path.join(os.path.dirname(__file__), "uploads", "government_documents")
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {"pdf", "doc", "docx"}
NORM_DOC_TYPE = "Nutrition Guideline"
DOC_TYPES = {NORM_DOC_TYPE, "Other"}
ALL_INDIA = "All India"


def _human_size(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} MB"
    return f"{max(n / 1024, 0.1):.1f} KB"


def _out(d: GovernmentDocument) -> dict:
    ext = d.file_ext if d.file_ext in ("pdf", "csv") else "docx"   # doc + docx share the blue icon
    return {
        "id": d.document_id,
        "title": d.title,
        "desc": d.description or "",
        "ext": ext,
        "type": d.doc_type,
        "state": d.state,
        "date": d.uploaded_at.isoformat() if d.uploaded_at else None,
        "size": _human_size(d.file_size_bytes),
    }


def _get_or_404(db: Session, document_id: int) -> GovernmentDocument:
    doc = db.query(GovernmentDocument).filter(GovernmentDocument.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


def _write_file(contents: bytes, ext: str) -> str:
    os.makedirs(UPLOAD_ROOT, exist_ok=True)
    stored_path = os.path.join(UPLOAD_ROOT, f"{uuid.uuid4().hex}.{ext}")
    with open(stored_path, "wb") as f:
        f.write(contents)
    return stored_path


async def _read_norm_upload(file: UploadFile) -> tuple[str, bytes]:
    filename = os.path.basename(file.filename or "")
    if not filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Norm files must be CSV (.csv).")
    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(contents) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File too large. Max size is 10 MB.")
    return filename, contents


def _apply_norm_rows(db: Session, kind: str, rows: list[dict]) -> None:
    # Same rule as import_norms.py: the older active row is marked superseded, the new row becomes active.
    if kind == "stage":
        for s in rows:
            db.query(MealNutritionTarget).filter(
                MealNutritionTarget.school_stage == s["school_stage"],
                MealNutritionTarget.scheme_name == s["scheme_name"],
                MealNutritionTarget.status != "superseded",
            ).update({"status": "superseded"}, synchronize_session=False)
            db.add(MealNutritionTarget(**s, status=ACTIVE))
    else:
        for m in rows:
            db.query(NutritionMicronutrientNorm).filter(
                NutritionMicronutrientNorm.age_bracket == m["age_bracket"],
                NutritionMicronutrientNorm.gender == m["gender"],
                NutritionMicronutrientNorm.scheme_name == m["scheme_name"],
                NutritionMicronutrientNorm.status != "superseded",
            ).update({"status": "superseded"}, synchronize_session=False)
            db.add(NutritionMicronutrientNorm(**m, status=ACTIVE))


# GET /government/documents/{user_id}?doc_type=&state=&search=
@router.get("/{user_id}")
def list_documents(
    user_id: int,
    doc_type: str | None = None,
    state: str | None = None,
    search: str | None = None,
    db: Session = Depends(get_db),
):
    get_admin_profile_or_404(db, user_id)
    query = db.query(GovernmentDocument)
    if doc_type and doc_type != "All Types":
        query = query.filter(GovernmentDocument.doc_type == doc_type)
    if state and state != "All States":
        query = query.filter(GovernmentDocument.state == state)
    if search:
        like = f"%{search}%"
        query = query.filter(or_(GovernmentDocument.title.ilike(like), GovernmentDocument.description.ilike(like)))
    return [_out(d) for d in query.order_by(GovernmentDocument.uploaded_at.desc()).all()]


# POST /government/documents/{user_id}   (multipart: file, doc_type, state?, title?, description?)
@router.post("/{user_id}")
async def upload_document(
    user_id: int,
    file: UploadFile = File(...),
    doc_type: str = Form(...),
    state: str = Form(""),
    title: str = Form(""),
    description: str = Form(""),
    db: Session = Depends(get_db),
):
    get_admin_profile_or_404(db, user_id)

    if doc_type not in DOC_TYPES:
        raise HTTPException(status_code=400, detail=f"doc_type must be one of: {', '.join(sorted(DOC_TYPES))}")

    filename = os.path.basename(file.filename or "")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only PDF, DOC and DOCX files are allowed. Norm tables are CSV and use the norm check.")

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(contents) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File too large. Max size is 10 MB.")

    stored_path = _write_file(contents, ext)

    doc = GovernmentDocument(
        title=title.strip() or filename.rsplit(".", 1)[0],
        description=description.strip() or None,
        doc_type=doc_type,
        state=state.strip() or ALL_INDIA,
        original_filename=filename,
        stored_path=stored_path,
        file_ext=ext,
        file_size_bytes=len(contents),
        uploaded_by=user_id,
        uploaded_at=datetime.utcnow(),
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return _out(doc)


# POST /government/documents/{user_id}/norms/preview   (multipart: file)
# Checks a norm CSV and returns its rows or errors. Saves nothing.
@router.post("/{user_id}/norms/preview")
async def preview_norms(user_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    get_admin_profile_or_404(db, user_id)
    filename, contents = await _read_norm_upload(file)
    kind, rows, errors = parse_norm_bytes(contents, filename)
    return {"kind": kind, "rows": rows, "errors": errors}


# POST /government/documents/{user_id}/norms/apply   (multipart: file, title?, description?)
# Saves the norms the planner reads, and keeps the CSV in the document library. Refuses if any row is wrong.
@router.post("/{user_id}/norms/apply")
async def apply_norms(
    user_id: int,
    file: UploadFile = File(...),
    title: str = Form(""),
    description: str = Form(""),
    db: Session = Depends(get_db),
):
    get_admin_profile_or_404(db, user_id)
    filename, contents = await _read_norm_upload(file)
    kind, rows, errors = parse_norm_bytes(contents, filename)
    if errors:
        raise HTTPException(status_code=400, detail=" | ".join(errors))

    stored_path = _write_file(contents, "csv")
    try:
        _apply_norm_rows(db, kind, rows)
        doc = GovernmentDocument(
            title=title.strip() or filename.rsplit(".", 1)[0],
            description=description.strip() or None,
            doc_type=NORM_DOC_TYPE,
            state=ALL_INDIA,
            original_filename=filename,
            stored_path=stored_path,
            file_ext="csv",
            file_size_bytes=len(contents),
            uploaded_by=user_id,
            uploaded_at=datetime.utcnow(),
        )
        db.add(doc)
        db.commit()
    except Exception:
        db.rollback()
        if os.path.exists(stored_path):
            os.remove(stored_path)
        raise
    db.refresh(doc)
    return {**_out(doc), "kind": kind, "applied_rows": len(rows)}


# GET /government/documents/{user_id}/{document_id}/download
@router.get("/{user_id}/{document_id}/download")
def download_document(user_id: int, document_id: int, db: Session = Depends(get_db)):
    get_admin_profile_or_404(db, user_id)
    doc = _get_or_404(db, document_id)
    if not os.path.exists(doc.stored_path):
        raise HTTPException(status_code=404, detail="File is missing on the server.")
    return FileResponse(doc.stored_path, filename=doc.original_filename)


# DELETE /government/documents/{user_id}/{document_id}
# Removes the file record only. Norms already applied from a CSV stay in place.
@router.delete("/{user_id}/{document_id}")
def delete_document(user_id: int, document_id: int, db: Session = Depends(get_db)):
    get_admin_profile_or_404(db, user_id)
    doc = _get_or_404(db, document_id)
    path = doc.stored_path
    db.delete(doc)
    db.commit()
    if os.path.exists(path):
        os.remove(path)
    return {"message": "Document deleted."}
