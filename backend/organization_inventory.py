from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from database import SessionLocal
from models import Ingredient, IngredientNutrition, Inventory, InventoryTransaction, Organization
from schemas import (
    IngredientCreate, IngredientUpdate, IngredientOut,
    IngredientNutritionCreate, IngredientNutritionOut,
    InventoryCreate, InventoryUpdate, InventoryOut,
    InventoryTransactionCreate, InventoryTransactionOut,
)

router = APIRouter(tags=["organization-inventory"])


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


# ============================================================
# INGREDIENT MASTER DATA (shared reference list, not org-scoped)
# ============================================================

@router.post("/ingredients", response_model=IngredientOut)
def create_ingredient(payload: IngredientCreate, db: Session = Depends(get_db)):
    ingredient = Ingredient(**payload.model_dump())
    db.add(ingredient)
    db.commit()
    db.refresh(ingredient)
    return ingredient


@router.get("/ingredients", response_model=List[IngredientOut])
def list_ingredients(category: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Ingredient)
    if category:
        query = query.filter(Ingredient.category == category)
    return query.all()


@router.get("/ingredients/{ingredient_id}", response_model=IngredientOut)
def get_ingredient(ingredient_id: int, db: Session = Depends(get_db)):
    ingredient = db.query(Ingredient).filter(Ingredient.ingredient_id == ingredient_id).first()
    if not ingredient:
        raise HTTPException(status_code=404, detail="Ingredient not found")
    return ingredient


@router.put("/ingredients/{ingredient_id}", response_model=IngredientOut)
def update_ingredient(ingredient_id: int, payload: IngredientUpdate, db: Session = Depends(get_db)):
    ingredient = db.query(Ingredient).filter(Ingredient.ingredient_id == ingredient_id).first()
    if not ingredient:
        raise HTTPException(status_code=404, detail="Ingredient not found")

    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(ingredient, key, value)

    db.commit()
    db.refresh(ingredient)
    return ingredient


# ---- Nutrition (per ingredient, mostly-fixed reference data) ----

@router.post("/ingredients/{ingredient_id}/nutrition", response_model=IngredientNutritionOut)
def set_ingredient_nutrition(ingredient_id: int, payload: IngredientNutritionCreate, db: Session = Depends(get_db)):
    if not db.query(Ingredient).filter(Ingredient.ingredient_id == ingredient_id).first():
        raise HTTPException(status_code=404, detail="Ingredient not found")

    existing = db.query(IngredientNutrition).filter(
        IngredientNutrition.ingredient_id == ingredient_id
    ).first()

    data = payload.model_dump(exclude={"ingredient_id"})
    if existing:
        for key, value in data.items():
            setattr(existing, key, value)
        db.commit()
        db.refresh(existing)
        return existing

    nutrition = IngredientNutrition(ingredient_id=ingredient_id, **data)
    db.add(nutrition)
    db.commit()
    db.refresh(nutrition)
    return nutrition


@router.get("/ingredients/{ingredient_id}/nutrition", response_model=IngredientNutritionOut)
def get_ingredient_nutrition(ingredient_id: int, db: Session = Depends(get_db)):
    nutrition = db.query(IngredientNutrition).filter(
        IngredientNutrition.ingredient_id == ingredient_id
    ).first()
    if not nutrition:
        raise HTTPException(status_code=404, detail="Nutrition data not set for this ingredient")
    return nutrition


# ============================================================
# INVENTORY (organization-owned stock: current/reserved qty,
# reorder level, expiry, storage location)
# ============================================================

@router.post("/organization/{organization_id}/inventory", response_model=InventoryOut)
def add_inventory_item(organization_id: int, payload: InventoryCreate, db: Session = Depends(get_db)):
    _get_organization_or_404(db, organization_id)

    item = Inventory(
        organization_id=organization_id,
        updated_at=datetime.utcnow(),
        **payload.model_dump()
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/organization/{organization_id}/inventory", response_model=List[InventoryOut])
def list_inventory(organization_id: int, low_stock_only: bool = False, db: Session = Depends(get_db)):
    query = db.query(Inventory).filter(Inventory.organization_id == organization_id)
    items = query.all()
    if low_stock_only:
        items = [i for i in items if i.reorder_level is not None and i.current_quantity is not None
                 and i.current_quantity <= i.reorder_level]
    return items


@router.put("/organization/{organization_id}/inventory/{inventory_id}", response_model=InventoryOut)
def update_inventory_item(organization_id: int, inventory_id: int, payload: InventoryUpdate, db: Session = Depends(get_db)):
    item = db.query(Inventory).filter(
        Inventory.inventory_id == inventory_id,
        Inventory.organization_id == organization_id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    item.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(item)
    return item


@router.delete("/organization/{organization_id}/inventory/{inventory_id}", status_code=204)
def delete_inventory_item(organization_id: int, inventory_id: int, db: Session = Depends(get_db)):
    item = db.query(Inventory).filter(
        Inventory.inventory_id == inventory_id,
        Inventory.organization_id == organization_id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    # Keep audit history intact: inventory with stock transactions cannot be hard-deleted.
    has_transactions = db.query(InventoryTransaction.transaction_id).filter(
        InventoryTransaction.inventory_id == inventory_id
    ).first()
    if has_transactions:
        raise HTTPException(
            status_code=409,
            detail="This inventory item has stock transaction history and cannot be deleted. Adjust the stock to zero instead.",
        )

    db.delete(item)
    db.commit()
    return None


# ---- Inventory transactions (restock / consume / adjustment / wastage) ----

@router.post("/organization/{organization_id}/inventory/{inventory_id}/transactions", response_model=InventoryTransactionOut)
def add_inventory_transaction(organization_id: int, inventory_id: int, payload: InventoryTransactionCreate, db: Session = Depends(get_db)):
    item = db.query(Inventory).filter(
        Inventory.inventory_id == inventory_id,
        Inventory.organization_id == organization_id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    transaction = InventoryTransaction(inventory_id=inventory_id, **payload.model_dump())
    db.add(transaction)

    # keep current_quantity in sync with stock movements
    if payload.transaction_type == "restock":
        item.current_quantity = (item.current_quantity or 0) + payload.quantity
    elif payload.transaction_type in ("consume", "wastage"):
        item.current_quantity = (item.current_quantity or 0) - payload.quantity
    item.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(transaction)
    return transaction


@router.get("/organization/{organization_id}/inventory/{inventory_id}/transactions", response_model=List[InventoryTransactionOut])
def list_inventory_transactions(organization_id: int, inventory_id: int, db: Session = Depends(get_db)):
    item = db.query(Inventory).filter(
        Inventory.inventory_id == inventory_id,
        Inventory.organization_id == organization_id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    return db.query(InventoryTransaction).filter(
        InventoryTransaction.inventory_id == inventory_id
    ).order_by(InventoryTransaction.date.desc()).all()
