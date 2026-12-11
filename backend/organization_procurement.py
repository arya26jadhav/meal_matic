from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from database import SessionLocal
from models import ProcurementOrder, ProcurementItem, Organization
from procurement_flow import RECEIVED, apply_receipt
from schemas import (
    ProcurementOrderCreate, ProcurementOrderUpdate, ProcurementOrderOut,
)

router = APIRouter(prefix="/organization", tags=["organization-procurement"])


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


def _get_order_or_404(db: Session, organization_id: int, order_id: int) -> ProcurementOrder:
    order = db.query(ProcurementOrder).filter(
        ProcurementOrder.order_id == order_id,
        ProcurementOrder.organization_id == organization_id,
    ).first()
    if not order:
        raise HTTPException(status_code=404, detail="Procurement order not found")
    return order


# ============================================================
# PROCUREMENT ORDERS
# Converts an inventory shortage into a purchase action.
# ============================================================

@router.post("/{organization_id}/procurement-orders", response_model=ProcurementOrderOut)
def create_procurement_order(organization_id: int, payload: ProcurementOrderCreate, db: Session = Depends(get_db)):
    _get_organization_or_404(db, organization_id)

    order = ProcurementOrder(
        organization_id=organization_id,
        supplier_id=payload.supplier_id,
        order_date=payload.order_date,
        expected_delivery_date=payload.expected_delivery_date,
        status=payload.status,
    )
    db.add(order)
    db.flush()  # get order.order_id before creating items

    for item in payload.items:
        total_price = None
        if item.unit_price is not None:
            total_price = item.unit_price * item.quantity
        db.add(ProcurementItem(
            order_id=order.order_id,
            ingredient_id=item.ingredient_id,
            quantity=item.quantity,
            unit_price=item.unit_price,
            total_price=total_price,
        ))

    if (order.status or "").lower() == RECEIVED:
        apply_receipt(db, order)
    db.commit()
    db.refresh(order)
    return order


@router.get("/{organization_id}/procurement-orders", response_model=List[ProcurementOrderOut])
def list_procurement_orders(organization_id: int, status: str | None = None, db: Session = Depends(get_db)):
    query = db.query(ProcurementOrder).filter(ProcurementOrder.organization_id == organization_id)
    if status:
        query = query.filter(ProcurementOrder.status == status)
    return query.order_by(ProcurementOrder.order_date.desc()).all()


@router.get("/{organization_id}/procurement-orders/{order_id}", response_model=ProcurementOrderOut)
def get_procurement_order(organization_id: int, order_id: int, db: Session = Depends(get_db)):
    return _get_order_or_404(db, organization_id, order_id)


@router.put("/{organization_id}/procurement-orders/{order_id}", response_model=ProcurementOrderOut)
def update_procurement_order(organization_id: int, order_id: int, payload: ProcurementOrderUpdate, db: Session = Depends(get_db)):
    order = _get_order_or_404(db, organization_id, order_id)

    was_received = (order.status or "").lower() == RECEIVED
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(order, key, value)

    # Receiving an order puts the goods in stock and books the spend against the schools' budgets (once).
    if not was_received and (order.status or "").lower() == RECEIVED:
        apply_receipt(db, order)

    db.commit()
    db.refresh(order)
    return order
