from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from database import SessionLocal
from models import Kitchen, KitchenCapacity, Organization
from schemas import (
    KitchenCreate, KitchenUpdate, KitchenOut,
    KitchenCapacityCreate, KitchenCapacityOut,
)

router = APIRouter(prefix="/organization", tags=["organization-kitchen"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _get_organization_or_404(db: Session, organization_id: int) -> Organization:
    organization = db.query(Organization).filter(
        Organization.organization_id == organization_id
    ).first()
    if not organization:
        raise HTTPException(status_code=404, detail="Organization not found")
    return organization


def _get_kitchen_or_404(db: Session, organization_id: int, kitchen_id: int) -> Kitchen:
    kitchen = db.query(Kitchen).filter(
        Kitchen.kitchen_id == kitchen_id,
        Kitchen.organization_id == organization_id,
    ).first()
    if not kitchen:
        raise HTTPException(status_code=404, detail="Kitchen not found")
    return kitchen


# ============================================================
# KITCHENS
# ============================================================

@router.post("/{organization_id}/kitchens", response_model=KitchenOut)
def create_kitchen(organization_id: int, payload: KitchenCreate, db: Session = Depends(get_db)):
    _get_organization_or_404(db, organization_id)

    kitchen = Kitchen(organization_id=organization_id, **payload.model_dump())
    db.add(kitchen)
    db.commit()
    db.refresh(kitchen)
    return kitchen


@router.get("/{organization_id}/kitchens", response_model=List[KitchenOut])
def list_kitchens(organization_id: int, db: Session = Depends(get_db)):
    return db.query(Kitchen).filter(Kitchen.organization_id == organization_id).all()


@router.put("/{organization_id}/kitchens/{kitchen_id}", response_model=KitchenOut)
def update_kitchen(organization_id: int, kitchen_id: int, payload: KitchenUpdate, db: Session = Depends(get_db)):
    kitchen = _get_kitchen_or_404(db, organization_id, kitchen_id)

    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(kitchen, key, value)

    db.commit()
    db.refresh(kitchen)
    return kitchen


# ============================================================
# KITCHEN CAPACITY
# Prevents the optimizer from generating a meal plan that's
# cheap on paper but physically impossible to produce.
# ============================================================

@router.post("/{organization_id}/kitchens/{kitchen_id}/capacity", response_model=KitchenCapacityOut)
def record_kitchen_capacity(organization_id: int, kitchen_id: int, payload: KitchenCapacityCreate, db: Session = Depends(get_db)):
    _get_kitchen_or_404(db, organization_id, kitchen_id)

    capacity = KitchenCapacity(
        kitchen_id=kitchen_id,
        recorded_at=datetime.utcnow(),
        **payload.model_dump()
    )
    db.add(capacity)
    db.commit()
    db.refresh(capacity)
    return capacity


@router.get("/{organization_id}/kitchens/{kitchen_id}/capacity", response_model=List[KitchenCapacityOut])
def list_kitchen_capacity(organization_id: int, kitchen_id: int, db: Session = Depends(get_db)):
    _get_kitchen_or_404(db, organization_id, kitchen_id)
    return db.query(KitchenCapacity).filter(
        KitchenCapacity.kitchen_id == kitchen_id
    ).order_by(KitchenCapacity.recorded_at.desc()).all()
