from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from database import SessionLocal
from models import Supplier
from schemas import SupplierCreate, SupplierUpdate, SupplierOut


router = APIRouter(
    prefix="/supplier",
    tags=["supplier"]
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# CREATE SUPPLIER
@router.post(
    "/profile",
    response_model=SupplierOut
)
def create_supplier(
    payload: SupplierCreate,
    db: Session = Depends(get_db)
):

    supplier = Supplier(
        **payload.model_dump()
    )

    db.add(supplier)
    db.commit()
    db.refresh(supplier)

    return supplier


# GET ALL SUPPLIERS
@router.get(
    "/profiles",
    response_model=List[SupplierOut]
)
def get_suppliers(
    db: Session = Depends(get_db)
):

    return db.query(Supplier).all()


# GET ONE SUPPLIER
@router.get(
    "/profile/{supplier_id}",
    response_model=SupplierOut
)
def get_supplier(
    supplier_id: int,
    db: Session = Depends(get_db)
):

    supplier = db.query(Supplier).filter(
        Supplier.supplier_id == supplier_id
    ).first()

    if not supplier:
        raise HTTPException(
            status_code=404,
            detail="Supplier not found"
        )

    return supplier


# UPDATE SUPPLIER
@router.put(
    "/profile/{supplier_id}",
    response_model=SupplierOut
)
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdate,
    db: Session = Depends(get_db)
):

    supplier = db.query(Supplier).filter(
        Supplier.supplier_id == supplier_id
    ).first()

    if not supplier:
        raise HTTPException(
            status_code=404,
            detail="Supplier not found"
        )

    update_data = payload.model_dump(
        exclude_unset=True
    )

    for key, value in update_data.items():
        setattr(supplier, key, value)

    db.commit()
    db.refresh(supplier)

    return supplier


# DELETE SUPPLIER
@router.delete(
    "/profile/{supplier_id}"
)
def delete_supplier(
    supplier_id: int,
    db: Session = Depends(get_db)
):

    supplier = db.query(Supplier).filter(
        Supplier.supplier_id == supplier_id
    ).first()

    if not supplier:
        raise HTTPException(
            status_code=404,
            detail="Supplier not found"
        )

    db.delete(supplier)
    db.commit()

    return {
        "success": True,
        "message": "Supplier deleted successfully"
    }