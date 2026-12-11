"""
Organization portal: record who makes the food (own cloud kitchen, home businesses,
small caterers ...) and upload proof for each of them.
Government portal: read-only summary + proof download under Organization Monitoring
(the summary itself is returned by government_monitoring.organization_detail).

Proof files are stored under uploads/organization_food_sources/<organization_id>/<source_id>/
(uploads/ is git-ignored).
"""
import os
import re
import shutil
import uuid
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import SessionLocal
from models import Kitchen, Organization, User
from organization_food_source_catalog import (
    OrganizationFoodSource, OrganizationFoodSourceProof,
    SOURCE_TYPES, PROOF_TYPES, ALLOWED_STATUSES,
    load_sources, summarize, source_out, proof_out,
)
from government_monitoring import _scope, _load_orgs

router = APIRouter(tags=["Organization Food Sources"])

UPLOAD_ROOT = os.path.join(os.path.dirname(__file__), "uploads", "organization_food_sources")
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024
ALLOWED_EXTENSIONS = {"pdf", "jpg", "jpeg", "png"}
# First bytes of each allowed type, so a renamed .exe can't be uploaded as a .pdf.
_MAGIC = {"pdf": (b"%PDF",), "jpg": (b"\xff\xd8\xff",), "jpeg": (b"\xff\xd8\xff",), "png": (b"\x89PNG",)}
MEDIA_TYPES = {"pdf": "application/pdf", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}
_PHONE_RE = re.compile(r"^[0-9+\-\s]{7,20}$")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ------------------------------------------------------------------ payloads

class FoodSourcePayload(BaseModel):
    source_name: str = Field(..., max_length=200)
    source_type: str
    owner_name: str = Field(..., max_length=150)
    contact_phone: Optional[str] = Field(None, max_length=20)
    address: str
    items_supplied: str = Field(..., max_length=300)
    daily_capacity: Optional[int] = Field(None, ge=0)
    fssai_number: Optional[str] = Field(None, max_length=50)
    kitchen_id: Optional[int] = None
    contract_reference: Optional[str] = Field(None, max_length=100)
    contract_start: Optional[date] = None
    contract_end: Optional[date] = None
    status: str = "active"
    notes: Optional[str] = None


# ------------------------------------------------------------------ helpers

def _org_for_user(db: Session, user_id: int) -> Organization:
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.role != "ORGANIZATION":
        raise HTTPException(status_code=403, detail="User is not an ORGANIZATION role")
    org = db.query(Organization).filter(Organization.user_id == user_id).first()
    if not org:
        raise HTTPException(status_code=400, detail="Complete the organization profile before adding food sources")
    return org


def _source_or_404(db: Session, organization_id: int, source_id: int) -> OrganizationFoodSource:
    src = db.query(OrganizationFoodSource).filter(
        OrganizationFoodSource.source_id == source_id,
        OrganizationFoodSource.organization_id == organization_id,
    ).first()
    if not src:
        raise HTTPException(status_code=404, detail="Food source not found")
    return src


def _proof_or_404(db: Session, source_id: int, proof_id: int) -> OrganizationFoodSourceProof:
    proof = db.query(OrganizationFoodSourceProof).filter(
        OrganizationFoodSourceProof.proof_id == proof_id,
        OrganizationFoodSourceProof.source_id == source_id,
    ).first()
    if not proof:
        raise HTTPException(status_code=404, detail="Proof file not found")
    return proof


def _remove_file(path: str):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _file_response(proof: OrganizationFoodSourceProof):
    if not os.path.exists(proof.stored_path):
        raise HTTPException(status_code=404, detail="File is missing on the server.")
    return FileResponse(
        proof.stored_path, filename=proof.original_filename,
        media_type=MEDIA_TYPES.get(proof.file_ext, "application/octet-stream"),
        content_disposition_type="inline",
    )


def _validate_and_clean(db: Session, org: Organization, p: FoodSourcePayload) -> dict:
    data = p.model_dump()
    for key in ("source_name", "owner_name", "address", "items_supplied"):
        data[key] = (data[key] or "").strip()
        if not data[key]:
            label = key.replace("_", " ")
            raise HTTPException(status_code=400, detail=f"Enter the {label}.")
    if data["source_type"] not in SOURCE_TYPES:
        raise HTTPException(status_code=400, detail="Unknown source type.")
    if data["status"] not in ALLOWED_STATUSES:
        raise HTTPException(status_code=400, detail="Status must be active or inactive.")

    phone = (data.get("contact_phone") or "").strip()
    if phone and not _PHONE_RE.match(phone):
        raise HTTPException(status_code=400, detail="Enter a valid contact phone number.")
    data["contact_phone"] = phone or None

    for key in ("fssai_number", "contract_reference", "notes"):
        data[key] = (data.get(key) or "").strip() or None

    if data["contract_start"] and data["contract_end"] and data["contract_end"] < data["contract_start"]:
        raise HTTPException(status_code=400, detail="Contract end date cannot be before the start date.")

    if data.get("kitchen_id"):
        owns = db.query(Kitchen).filter(
            Kitchen.kitchen_id == data["kitchen_id"],
            Kitchen.organization_id == org.organization_id,
        ).first()
        if not owns:
            raise HTTPException(status_code=400, detail="That kitchen does not belong to your organization.")
    return data


def _one(db: Session, org: Organization, source: OrganizationFoodSource) -> dict:
    proofs = db.query(OrganizationFoodSourceProof).filter(
        OrganizationFoodSourceProof.source_id == source.source_id
    ).order_by(OrganizationFoodSourceProof.uploaded_at.desc()).all()
    kitchen = db.query(Kitchen).filter(Kitchen.kitchen_id == source.kitchen_id).first() if source.kitchen_id else None
    return source_out(source, proofs, kitchen.kitchen_name if kitchen else None)


# ============================================================
# ORGANIZATION PORTAL
# ============================================================

# GET /organization/food-sources/{user_id}
@router.get("/organization/food-sources/{user_id}")
def list_my_food_sources(user_id: int, db: Session = Depends(get_db)):
    org = _org_for_user(db, user_id)
    sources = load_sources(db, org.organization_id)
    return {
        "sources": sources,
        "summary": summarize(sources),
        "sourceTypes": [{"key": k, "label": v} for k, v in SOURCE_TYPES.items()],
        "proofTypes": [{"key": k, "label": v[0], "hint": v[1]} for k, v in PROOF_TYPES.items()],
        "kitchens": [
            {"id": k.kitchen_id, "name": k.kitchen_name}
            for k in db.query(Kitchen).filter(Kitchen.organization_id == org.organization_id).all()
        ],
    }


# POST /organization/food-sources/{user_id}
@router.post("/organization/food-sources/{user_id}")
def create_my_food_source(user_id: int, payload: FoodSourcePayload, db: Session = Depends(get_db)):
    org = _org_for_user(db, user_id)
    data = _validate_and_clean(db, org, payload)
    source = OrganizationFoodSource(
        organization_id=org.organization_id, created_at=datetime.utcnow(), updated_at=datetime.utcnow(), **data,
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return _one(db, org, source)


# PUT /organization/food-sources/{user_id}/{source_id}
@router.put("/organization/food-sources/{user_id}/{source_id}")
def update_my_food_source(user_id: int, source_id: int, payload: FoodSourcePayload, db: Session = Depends(get_db)):
    org = _org_for_user(db, user_id)
    source = _source_or_404(db, org.organization_id, source_id)
    for key, value in _validate_and_clean(db, org, payload).items():
        setattr(source, key, value)
    source.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(source)
    return _one(db, org, source)


# DELETE /organization/food-sources/{user_id}/{source_id}   (also removes its proof files)
@router.delete("/organization/food-sources/{user_id}/{source_id}")
def delete_my_food_source(user_id: int, source_id: int, db: Session = Depends(get_db)):
    org = _org_for_user(db, user_id)
    source = _source_or_404(db, org.organization_id, source_id)
    folder = os.path.join(UPLOAD_ROOT, str(org.organization_id), str(source.source_id))
    # Proof rows go via the FK cascade on Postgres; delete explicitly so SQLite behaves the same.
    db.query(OrganizationFoodSourceProof).filter(OrganizationFoodSourceProof.source_id == source_id).delete()
    db.delete(source)
    db.commit()
    shutil.rmtree(folder, ignore_errors=True)
    return {"message": "Food source deleted."}


# POST /organization/food-sources/{user_id}/{source_id}/proofs  (multipart: file, proof_type, title?)
@router.post("/organization/food-sources/{user_id}/{source_id}/proofs")
async def upload_my_food_source_proof(
    user_id: int,
    source_id: int,
    file: UploadFile = File(...),
    proof_type: str = Form(...),
    title: str = Form(""),
    db: Session = Depends(get_db),
):
    org = _org_for_user(db, user_id)
    source = _source_or_404(db, org.organization_id, source_id)

    if proof_type not in PROOF_TYPES:
        raise HTTPException(status_code=400, detail="Unknown proof type.")
    if proof_type == "OTHER" and not title.strip():
        raise HTTPException(status_code=400, detail="Give the file a title.")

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

    folder = os.path.join(UPLOAD_ROOT, str(org.organization_id), str(source.source_id))
    os.makedirs(folder, exist_ok=True)
    stored_path = os.path.join(folder, f"{uuid.uuid4().hex}.{ext}")
    with open(stored_path, "wb") as f:
        f.write(contents)

    # One contract / FSSAI / ID / address proof per source (re-uploading replaces it);
    # photos and "Other" can have many.
    old_path = None
    proof = None
    if proof_type not in ("KITCHEN_PHOTO", "OTHER"):
        proof = db.query(OrganizationFoodSourceProof).filter(
            OrganizationFoodSourceProof.source_id == source_id,
            OrganizationFoodSourceProof.proof_type == proof_type,
        ).first()
    if proof:
        old_path = proof.stored_path
    else:
        proof = OrganizationFoodSourceProof(source_id=source_id, proof_type=proof_type)
        db.add(proof)

    proof.title = title.strip() or PROOF_TYPES[proof_type][0]
    proof.original_filename = filename
    proof.stored_path = stored_path
    proof.file_ext = ext
    proof.file_size_bytes = len(contents)
    proof.uploaded_at = datetime.utcnow()

    try:
        db.commit()
    except Exception:
        db.rollback()
        _remove_file(stored_path)
        raise
    db.refresh(proof)
    if old_path and old_path != stored_path:
        _remove_file(old_path)
    return proof_out(proof)


# GET /organization/food-sources/{user_id}/{source_id}/proofs/{proof_id}/download
@router.get("/organization/food-sources/{user_id}/{source_id}/proofs/{proof_id}/download")
def download_my_food_source_proof(user_id: int, source_id: int, proof_id: int, db: Session = Depends(get_db)):
    org = _org_for_user(db, user_id)
    _source_or_404(db, org.organization_id, source_id)
    return _file_response(_proof_or_404(db, source_id, proof_id))


# DELETE /organization/food-sources/{user_id}/{source_id}/proofs/{proof_id}
@router.delete("/organization/food-sources/{user_id}/{source_id}/proofs/{proof_id}")
def delete_my_food_source_proof(user_id: int, source_id: int, proof_id: int, db: Session = Depends(get_db)):
    org = _org_for_user(db, user_id)
    _source_or_404(db, org.organization_id, source_id)
    proof = _proof_or_404(db, source_id, proof_id)
    path = proof.stored_path
    db.delete(proof)
    db.commit()
    _remove_file(path)
    return {"message": "Proof file deleted."}


# ============================================================
# GOVERNMENT PORTAL (Organization Monitoring) - read only
# The list + summary come from GET /government/organizations/{user_id}/{org_id}
# (keys: foodSources, foodSourceSummary). Only the proof download lives here.
# ============================================================

# GET /government/organizations/{user_id}/{org_id}/food-sources/{source_id}/proofs/{proof_id}/download
@router.get("/government/organizations/{user_id}/{org_id}/food-sources/{source_id}/proofs/{proof_id}/download")
def gov_download_food_source_proof(user_id: int, org_id: int, source_id: int, proof_id: int, db: Session = Depends(get_db)):
    units, scope_ids = _scope(db, user_id)
    _data, _by_org, orgs = _load_orgs(db, units, scope_ids)
    org = next((o for o in orgs if o.organization_id == org_id), None)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found in your jurisdiction")
    _source_or_404(db, org.organization_id, source_id)
    return _file_response(_proof_or_404(db, source_id, proof_id))
