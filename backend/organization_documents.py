"""
Organization portal: upload proof documents (FSSAI card, registration certificate, ...).
Government portal: view/download those same documents under Organization Monitoring.

Files are stored under uploads/organization_documents/<organization_id>/ (uploads/ is git-ignored).
"""
import os
import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from database import SessionLocal
from models import Organization, User
from organization_document_catalog import (
    OrganizationDocument, DOCUMENT_TYPES, requirements_for, document_out, completeness,
)
from government_monitoring import _scope, _load_orgs

router = APIRouter(tags=["Organization Documents"])

UPLOAD_ROOT = os.path.join(os.path.dirname(__file__), "uploads", "organization_documents")
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {"pdf", "jpg", "jpeg", "png"}
# First bytes of each allowed type, so a renamed .exe can't be uploaded as a .pdf.
_MAGIC = {"pdf": (b"%PDF",), "jpg": (b"\xff\xd8\xff",), "jpeg": (b"\xff\xd8\xff",), "png": (b"\x89PNG",)}
MEDIA_TYPES = {"pdf": "application/pdf", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _org_for_user(db: Session, user_id: int) -> Organization:
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role != "ORGANIZATION":
        raise HTTPException(status_code=403, detail="User is not an ORGANIZATION role")
    org = db.query(Organization).filter(Organization.user_id == user_id).first()
    if not org:
        raise HTTPException(status_code=400, detail="Complete the organization profile before uploading documents")
    return org


def _doc_or_404(db: Session, organization_id: int, document_id: int) -> OrganizationDocument:
    doc = db.query(OrganizationDocument).filter(
        OrganizationDocument.document_id == document_id,
        OrganizationDocument.organization_id == organization_id,
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


def _remove_file(path: str):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _file_response(doc: OrganizationDocument):
    if not os.path.exists(doc.stored_path):
        raise HTTPException(status_code=404, detail="File is missing on the server.")
    return FileResponse(
        doc.stored_path, filename=doc.original_filename,
        media_type=MEDIA_TYPES.get(doc.file_ext, "application/octet-stream"),
        content_disposition_type="inline",   # opens in a new tab; the Download button uses the download attribute
    )


# ============================================================
# ORGANIZATION PORTAL
# ============================================================

# GET /organization/documents/{user_id}
@router.get("/organization/documents/{user_id}")
def list_my_documents(user_id: int, db: Session = Depends(get_db)):
    org = _org_for_user(db, user_id)
    docs = db.query(OrganizationDocument).filter(
        OrganizationDocument.organization_id == org.organization_id
    ).order_by(OrganizationDocument.uploaded_at.desc()).all()
    return {
        "organization_type": org.organization_type,
        "requirements": requirements_for(org.organization_type),
        "documents": [document_out(d) for d in docs],
        "summary": completeness(org.organization_type, docs),
    }


# POST /organization/documents/{user_id}  (multipart: file, doc_type, title?, document_number?, expiry_date?)
@router.post("/organization/documents/{user_id}")
async def upload_my_document(
    user_id: int,
    file: UploadFile = File(...),
    doc_type: str = Form(...),
    title: str = Form(""),
    document_number: str = Form(""),
    expiry_date: str = Form(""),
    db: Session = Depends(get_db),
):
    org = _org_for_user(db, user_id)

    if doc_type not in DOCUMENT_TYPES:
        raise HTTPException(status_code=400, detail="Unknown document type.")
    allowed_types = {r["doc_type"] for r in requirements_for(org.organization_type)}
    if doc_type not in allowed_types:
        raise HTTPException(status_code=400, detail="This document type is not applicable to your organization type.")
    if doc_type == "OTHER" and not title.strip():
        raise HTTPException(status_code=400, detail="Give the document a title.")

    parsed_expiry = None
    if expiry_date.strip():
        try:
            parsed_expiry = date.fromisoformat(expiry_date.strip())
        except ValueError:
            raise HTTPException(status_code=400, detail="Expiry date must be in YYYY-MM-DD format.")

    filename = os.path.basename(file.filename or "")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only PDF, JPG and PNG files are allowed.")

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(contents) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="File too large. Max size is 10 MB.")
    if not contents.startswith(_MAGIC[ext]):
        raise HTTPException(status_code=400, detail=f"The file does not look like a valid {ext.upper()}.")

    folder = os.path.join(UPLOAD_ROOT, str(org.organization_id))
    os.makedirs(folder, exist_ok=True)
    stored_path = os.path.join(folder, f"{uuid.uuid4().hex}.{ext}")
    with open(stored_path, "wb") as f:
        f.write(contents)

    # One document per type (re-uploading replaces it); "Other" can have many.
    old_path = None
    doc = None
    if doc_type != "OTHER":
        doc = db.query(OrganizationDocument).filter(
            OrganizationDocument.organization_id == org.organization_id,
            OrganizationDocument.doc_type == doc_type,
        ).first()
    if doc:
        old_path = doc.stored_path
    else:
        doc = OrganizationDocument(organization_id=org.organization_id, doc_type=doc_type)
        db.add(doc)

    doc.title = title.strip() or DOCUMENT_TYPES[doc_type][0]
    doc.document_number = document_number.strip() or None
    doc.expiry_date = parsed_expiry
    doc.original_filename = filename
    doc.stored_path = stored_path
    doc.file_ext = ext
    doc.file_size_bytes = len(contents)
    doc.uploaded_at = datetime.utcnow()

    try:
        db.commit()
    except Exception:
        db.rollback()
        _remove_file(stored_path)
        raise
    db.refresh(doc)
    if old_path and old_path != stored_path:
        _remove_file(old_path)
    return document_out(doc)


# GET /organization/documents/{user_id}/{document_id}/download
@router.get("/organization/documents/{user_id}/{document_id}/download")
def download_my_document(user_id: int, document_id: int, db: Session = Depends(get_db)):
    org = _org_for_user(db, user_id)
    return _file_response(_doc_or_404(db, org.organization_id, document_id))


# DELETE /organization/documents/{user_id}/{document_id}
@router.delete("/organization/documents/{user_id}/{document_id}")
def delete_my_document(user_id: int, document_id: int, db: Session = Depends(get_db)):
    org = _org_for_user(db, user_id)
    doc = _doc_or_404(db, org.organization_id, document_id)
    path = doc.stored_path
    db.delete(doc)
    db.commit()
    _remove_file(path)
    return {"message": "Document deleted."}


# ============================================================
# GOVERNMENT PORTAL (Organization Monitoring) - read only
# ============================================================

def _gov_org_or_404(db: Session, user_id: int, org_id: int) -> Organization:
    units, scope_ids = _scope(db, user_id)
    _data, _by_org, orgs = _load_orgs(db, units, scope_ids)
    org = next((o for o in orgs if o.organization_id == org_id), None)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found in your jurisdiction")
    return org


# GET /government/organizations/{user_id}/{org_id}/documents/{document_id}/download
@router.get("/government/organizations/{user_id}/{org_id}/documents/{document_id}/download")
def gov_download_document(user_id: int, org_id: int, document_id: int, db: Session = Depends(get_db)):
    org = _gov_org_or_404(db, user_id, org_id)
    return _file_response(_doc_or_404(db, org.organization_id, document_id))
