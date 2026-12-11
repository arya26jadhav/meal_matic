from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import List

from database import SessionLocal
from models import (
    IngredientPrice,
    IngredientAvailability,
    Organization,
    Ingredient,
    Supplier,
    SupplierIngredient,
)
from schemas import (
    IngredientPriceCreate,
    IngredientPriceUpdate,
    IngredientPriceOut,
    IngredientAvailabilityCreate,
    IngredientAvailabilityUpdate,
    IngredientAvailabilityOut,
)

router = APIRouter(prefix="/organization", tags=["organization-pricing"])

_UNAVAILABLE_STATUSES = {"unavailable", "out_of_stock", "inactive", "disabled", "false", "0"}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _validate_org_and_ingredient(db: Session, organization_id: int, ingredient_id: int):
    if not db.query(Organization).filter(Organization.organization_id == organization_id).first():
        raise HTTPException(status_code=404, detail="Organization not found")
    if not db.query(Ingredient).filter(Ingredient.ingredient_id == ingredient_id).first():
        raise HTTPException(status_code=404, detail="Ingredient not found")


def _validate_org(db: Session, organization_id: int):
    if not db.query(Organization).filter(Organization.organization_id == organization_id).first():
        raise HTTPException(status_code=404, detail="Organization not found")


def _resolve_supplier_ingredient(db: Session, payload: IngredientPriceCreate) -> SupplierIngredient:
    if payload.supplier_ingredient_id is not None:
        si = db.query(SupplierIngredient).filter(
            SupplierIngredient.supplier_ingredient_id == payload.supplier_ingredient_id
        ).first()
        if not si:
            raise HTTPException(status_code=404, detail="Supplier ingredient link not found")
        if si.ingredient_id != payload.ingredient_id:
            raise HTTPException(status_code=400, detail="supplier_ingredient_id does not match ingredient_id")
        return si

    q = db.query(SupplierIngredient).filter(SupplierIngredient.ingredient_id == payload.ingredient_id)
    if payload.supplier_id is not None:
        si = q.filter(SupplierIngredient.supplier_id == payload.supplier_id).first()
        if si:
            return si
        sup = db.query(Supplier).filter(Supplier.supplier_id == payload.supplier_id).first()
        if not sup:
            raise HTTPException(status_code=404, detail="Supplier not found")
        si = SupplierIngredient(
            supplier_id=payload.supplier_id,
            ingredient_id=payload.ingredient_id,
            rate=payload.price_per_unit,
        )
        db.add(si)
        db.flush()
        return si

    si = q.order_by(SupplierIngredient.supplier_ingredient_id.asc()).first()
    if si:
        return si

    sup = db.query(Supplier).filter(func.coalesce(Supplier.status, "active") == "active").first()
    if not sup:
        sup = db.query(Supplier).first()
    if not sup:
        raise HTTPException(status_code=400, detail="Provide supplier_id or create a supplier before adding prices")
    si = SupplierIngredient(
        supplier_id=sup.supplier_id,
        ingredient_id=payload.ingredient_id,
        rate=payload.price_per_unit,
    )
    db.add(si)
    db.flush()
    return si


def _price_out(organization_id: int, price: IngredientPrice, si: SupplierIngredient) -> dict:
    return {
        "price_id": price.price_id,
        "organization_id": organization_id,
        "ingredient_id": si.ingredient_id,
        "supplier_id": si.supplier_id,
        "supplier_ingredient_id": price.supplier_ingredient_id,
        "price_per_unit": price.price_per_unit,
        "effective_date": price.effective_date,
        "expiry_date": price.expiry_date,
    }


def _availability_out(row: IngredientAvailability) -> dict:
    status_norm = str(row.availability_status or "available").strip().lower()
    return {
        "availability_id": row.availability_id,
        "organization_id": row.organization_id,
        "ingredient_id": row.ingredient_id,
        "supplier_id": None,
        "region": row.region,
        "is_available": status_norm not in _UNAVAILABLE_STATUSES,
        "availability_status": row.availability_status or "available",
        "available_quantity": row.available_quantity,
        "available_from": row.available_from,
        "available_until": row.available_until,
    }


# ============================================================
# INGREDIENT PRICES — backed by SupplierIngredient + IngredientPrice
# ============================================================

@router.post("/{organization_id}/ingredient-prices", response_model=IngredientPriceOut)
def add_ingredient_price(organization_id: int, payload: IngredientPriceCreate, db: Session = Depends(get_db)):
    _validate_org_and_ingredient(db, organization_id, payload.ingredient_id)
    si = _resolve_supplier_ingredient(db, payload)
    price = IngredientPrice(
        supplier_ingredient_id=si.supplier_ingredient_id,
        price_per_unit=payload.price_per_unit,
        effective_date=payload.effective_date,
        expiry_date=payload.expiry_date,
    )
    si.rate = payload.price_per_unit
    db.add(price)
    db.commit()
    db.refresh(price)
    return _price_out(organization_id, price, si)


@router.get("/{organization_id}/ingredient-prices", response_model=List[IngredientPriceOut])
def list_ingredient_prices(
    organization_id: int,
    ingredient_id: int | None = None,
    supplier_id: int | None = None,
    db: Session = Depends(get_db),
):
    _validate_org(db, organization_id)
    query = (
        db.query(IngredientPrice, SupplierIngredient)
        .join(
            SupplierIngredient,
            SupplierIngredient.supplier_ingredient_id == IngredientPrice.supplier_ingredient_id,
        )
    )
    if ingredient_id is not None:
        query = query.filter(SupplierIngredient.ingredient_id == ingredient_id)
    if supplier_id is not None:
        query = query.filter(SupplierIngredient.supplier_id == supplier_id)
    rows = query.order_by(IngredientPrice.effective_date.desc(), IngredientPrice.price_id.desc()).all()
    return [_price_out(organization_id, price, si) for price, si in rows]


@router.get("/{organization_id}/ingredient-prices/current", response_model=List[IngredientPriceOut])
def list_current_ingredient_prices(organization_id: int, db: Session = Depends(get_db)):
    """Latest price row per ingredient."""
    _validate_org(db, organization_id)
    rows = (
        db.query(IngredientPrice, SupplierIngredient)
        .join(
            SupplierIngredient,
            SupplierIngredient.supplier_ingredient_id == IngredientPrice.supplier_ingredient_id,
        )
        .order_by(
            SupplierIngredient.ingredient_id,
            IngredientPrice.effective_date.desc(),
            IngredientPrice.price_id.desc(),
        )
        .all()
    )

    latest_by_ingredient = {}
    for price, si in rows:
        if si.ingredient_id not in latest_by_ingredient:
            latest_by_ingredient[si.ingredient_id] = _price_out(organization_id, price, si)
    return list(latest_by_ingredient.values())


@router.put("/{organization_id}/ingredient-prices/{price_id}", response_model=IngredientPriceOut)
def update_ingredient_price(
    organization_id: int,
    price_id: int,
    payload: IngredientPriceUpdate,
    db: Session = Depends(get_db),
):
    _validate_org(db, organization_id)
    row = (
        db.query(IngredientPrice, SupplierIngredient)
        .join(
            SupplierIngredient,
            SupplierIngredient.supplier_ingredient_id == IngredientPrice.supplier_ingredient_id,
        )
        .filter(IngredientPrice.price_id == price_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Price record not found")
    price, si = row
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(price, k, v)
    if "price_per_unit" in data and data["price_per_unit"] is not None:
        si.rate = data["price_per_unit"]
    db.commit()
    db.refresh(price)
    return _price_out(organization_id, price, si)


@router.delete("/{organization_id}/ingredient-prices/{price_id}")
def delete_ingredient_price(organization_id: int, price_id: int, db: Session = Depends(get_db)):
    _validate_org(db, organization_id)
    price = db.query(IngredientPrice).filter(IngredientPrice.price_id == price_id).first()
    if not price:
        raise HTTPException(status_code=404, detail="Price record not found")
    db.delete(price)
    db.commit()
    return {"deleted": True, "price_id": price_id}


# ============================================================
# INGREDIENT AVAILABILITY — differs from inventory: what a
# supplier *can* provide (even if not currently in stock).
# ============================================================

@router.post("/{organization_id}/ingredient-availability", response_model=IngredientAvailabilityOut)
def add_ingredient_availability(organization_id: int, payload: IngredientAvailabilityCreate, db: Session = Depends(get_db)):
    _validate_org_and_ingredient(db, organization_id, payload.ingredient_id)
    status = payload.availability_status
    if not status:
        status = "available" if payload.is_available is not False else "unavailable"
    availability = IngredientAvailability(
        organization_id=organization_id,
        ingredient_id=payload.ingredient_id,
        region=payload.region,
        available_quantity=payload.available_quantity,
        available_from=payload.available_from,
        available_until=payload.available_until,
        availability_status=status,
    )
    db.add(availability)
    db.commit()
    db.refresh(availability)
    return _availability_out(availability)


@router.get("/{organization_id}/ingredient-availability", response_model=List[IngredientAvailabilityOut])
def list_ingredient_availability(organization_id: int, available_only: bool = False, db: Session = Depends(get_db)):
    _validate_org(db, organization_id)
    query = db.query(IngredientAvailability).filter(IngredientAvailability.organization_id == organization_id)
    if available_only:
        query = query.filter(
            ~func.lower(func.coalesce(IngredientAvailability.availability_status, "available")).in_(
                list(_UNAVAILABLE_STATUSES)
            )
        )
    return [_availability_out(r) for r in query.all()]


@router.put("/{organization_id}/ingredient-availability/{availability_id}", response_model=IngredientAvailabilityOut)
def update_ingredient_availability(organization_id: int, availability_id: int, payload: IngredientAvailabilityUpdate, db: Session = Depends(get_db)):
    availability = db.query(IngredientAvailability).filter(
        IngredientAvailability.availability_id == availability_id,
        IngredientAvailability.organization_id == organization_id,
    ).first()
    if not availability:
        raise HTTPException(status_code=404, detail="Availability record not found")

    data = payload.model_dump(exclude_unset=True)
    if "is_available" in data and "availability_status" not in data:
        availability.availability_status = "available" if data["is_available"] else "unavailable"
    data.pop("is_available", None)
    for key, value in data.items():
        setattr(availability, key, value)

    db.commit()
    db.refresh(availability)
    return _availability_out(availability)
