"""
Food sources (who actually cooks the food) an organization relies on.

An organization often sub-contracts production to its own cloud kitchen, a
home-based business, a small caterer, a self-help group, etc. (e.g. one home
business makes the rotis). The government needs to know exactly who is making
the food, so each source is recorded together with proof files (contract,
FSSAI licence, kitchen photos ...).

Kept free of router imports so both organization_food_source.py (org + govt
routes) and government_monitoring.py can use it without a circular import.
Imported from main.py *before* Base.metadata.create_all(), so the two tables
are created automatically - no changes to models.py and no migration needed.
"""
from datetime import datetime, date

from sqlalchemy import (
    Column, Integer, String, DateTime, Date, Text, ForeignKey,
)

from database import Base


class OrganizationFoodSource(Base):
    """One place / person / business that produces food for the organization."""
    __tablename__ = "organization_food_source"

    source_id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(
        Integer, ForeignKey("organization.organization_id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    # Set when the source is one of the organization's own kitchens (optional).
    kitchen_id = Column(Integer, ForeignKey("kitchen.kitchen_id", ondelete="SET NULL"), nullable=True)

    source_name = Column(String(200), nullable=False)      # business / kitchen name
    source_type = Column(String(50), nullable=False)       # key from SOURCE_TYPES
    owner_name = Column(String(150), nullable=False)       # the person who actually makes the food
    contact_phone = Column(String(20), nullable=True)
    address = Column(Text, nullable=False)

    items_supplied = Column(String(300), nullable=False)   # e.g. "Rotis, Dal"
    daily_capacity = Column(Integer, nullable=True)        # meals (or units) per day
    fssai_number = Column(String(50), nullable=True)

    contract_reference = Column(String(100), nullable=True)
    contract_start = Column(Date, nullable=True)
    contract_end = Column(Date, nullable=True)

    status = Column(String(20), nullable=False, default="active")   # active / inactive
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class OrganizationFoodSourceProof(Base):
    """A proof file attached to a food source (contract, licence, photo ...)."""
    __tablename__ = "organization_food_source_proof"

    proof_id = Column(Integer, primary_key=True, index=True)
    source_id = Column(
        Integer, ForeignKey("organization_food_source.source_id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    proof_type = Column(String(50), nullable=False)        # key from PROOF_TYPES
    title = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    stored_path = Column(Text, nullable=False)
    file_ext = Column(String(10), nullable=False)          # pdf / jpg / jpeg / png
    file_size_bytes = Column(Integer, nullable=False)
    uploaded_at = Column(DateTime, nullable=False, default=datetime.utcnow)


SOURCE_TYPES = {
    "OWN_KITCHEN": "Own cloud / central kitchen",
    "HOME_BUSINESS": "Home-based business",
    "SMALL_BUSINESS": "Small business / caterer",
    "SHG": "Self-help group / cooperative",
    "BAKERY": "Bakery / sweet shop",
    "OTHER": "Other",
}

# key -> (label, hint)
PROOF_TYPES = {
    "CONTRACT": ("Contract / agreement", "Signed work order, agreement or MoU with this source."),
    "FSSAI": ("FSSAI licence / registration", "Food safety licence of the person or business making the food."),
    "ID_PROOF": ("Owner ID proof", "Identity proof of the person who makes the food (mask any ID number you do not need to show)."),
    "KITCHEN_PHOTO": ("Kitchen / premises photo", "Photo of the kitchen or place where the food is prepared."),
    "ADDRESS_PROOF": ("Address proof", "Shop licence, electricity bill or rent agreement for the premises."),
    "OTHER": ("Other", "Anything else that supports this source."),
}

ALLOWED_STATUSES = {"active", "inactive"}


def human_size(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} MB"
    return f"{max(n / 1024, 0.1):.1f} KB"


def proof_out(p: OrganizationFoodSourceProof) -> dict:
    return {
        "id": p.proof_id,
        "proofType": p.proof_type,
        "typeLabel": PROOF_TYPES.get(p.proof_type, (p.proof_type,))[0],
        "title": p.title,
        "fileName": p.original_filename,
        "ext": p.file_ext,
        "size": human_size(p.file_size_bytes),
        "uploadedAt": p.uploaded_at.isoformat() if p.uploaded_at else None,
    }


def source_out(s: OrganizationFoodSource, proofs: list, kitchen_name: str | None = None) -> dict:
    today = date.today()
    return {
        "id": s.source_id,
        "kitchenId": s.kitchen_id,
        "kitchenName": kitchen_name or "",
        "name": s.source_name,
        "type": s.source_type,
        "typeLabel": SOURCE_TYPES.get(s.source_type, s.source_type),
        "ownerName": s.owner_name,
        "phone": s.contact_phone or "",
        "address": s.address,
        "items": s.items_supplied,
        "dailyCapacity": s.daily_capacity,
        "fssaiNumber": s.fssai_number or "",
        "contractReference": s.contract_reference or "",
        "contractStart": s.contract_start.isoformat() if s.contract_start else None,
        "contractEnd": s.contract_end.isoformat() if s.contract_end else None,
        "contractExpired": bool(s.contract_end and s.contract_end < today),
        "status": s.status or "active",
        "notes": s.notes or "",
        "createdAt": s.created_at.isoformat() if s.created_at else None,
        "proofs": [proof_out(p) for p in proofs],
        "hasContractProof": any(p.proof_type == "CONTRACT" for p in proofs),
    }


def load_sources(db, organization_id: int) -> list[dict]:
    """All sources of one organization with their proofs (used by both portals)."""
    from models import Kitchen  # local import keeps this module import-light

    sources = db.query(OrganizationFoodSource).filter(
        OrganizationFoodSource.organization_id == organization_id
    ).order_by(OrganizationFoodSource.created_at.desc()).all()
    if not sources:
        return []

    ids = [s.source_id for s in sources]
    proofs_by_source: dict[int, list] = {i: [] for i in ids}
    for p in db.query(OrganizationFoodSourceProof).filter(
        OrganizationFoodSourceProof.source_id.in_(ids)
    ).order_by(OrganizationFoodSourceProof.uploaded_at.desc()).all():
        proofs_by_source[p.source_id].append(p)

    kitchen_ids = [s.kitchen_id for s in sources if s.kitchen_id]
    kitchens = {}
    if kitchen_ids:
        kitchens = {
            k.kitchen_id: k.kitchen_name
            for k in db.query(Kitchen).filter(Kitchen.kitchen_id.in_(kitchen_ids)).all()
        }
    return [source_out(s, proofs_by_source[s.source_id], kitchens.get(s.kitchen_id)) for s in sources]


def summarize(sources: list[dict]) -> dict:
    """Numbers shown at the top of both portals' Food Sources page."""
    active = [s for s in sources if s["status"] == "active"]
    by_type: dict[str, int] = {}
    for s in active:
        by_type[s["typeLabel"]] = by_type.get(s["typeLabel"], 0) + 1
    no_proof = [s["name"] for s in active if not s["proofs"]]
    no_contract = [s["name"] for s in active if s["type"] != "OWN_KITCHEN" and not s["hasContractProof"]]
    expired = [s["name"] for s in active if s["contractExpired"]]
    capacity = sum(s["dailyCapacity"] or 0 for s in active)
    return {
        "total": len(sources),
        "active": len(active),
        "inactive": len(sources) - len(active),
        "byType": [{"type": k, "count": v} for k, v in sorted(by_type.items(), key=lambda kv: -kv[1])],
        "dailyCapacity": capacity,
        "withoutProof": no_proof,
        "withoutContract": no_contract,
        "contractExpired": expired,
        "fullyDocumented": len(active) - len({*no_proof, *no_contract}),
    }
