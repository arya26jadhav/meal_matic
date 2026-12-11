from datetime import datetime, date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from database import SessionLocal
from models import SchoolBudget, BudgetTransaction, Organization
from schemas import (
    SchoolBudgetOut,
    BudgetTransactionCreate, BudgetTransactionOut, BudgetSummaryOut,
)

router = APIRouter(prefix="/organization", tags=["organization-budget"])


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


def _get_budget_or_404(db: Session, organization_id: int, budget_id: int) -> SchoolBudget:
    budget = db.query(SchoolBudget).filter(
        SchoolBudget.budget_id == budget_id,
        SchoolBudget.organization_id == organization_id,
    ).first()
    if not budget:
        raise HTTPException(status_code=404, detail="Budget not found")
    return budget


# ============================================================
# SCHOOL BUDGETS  (READ-ONLY for organizations)
# Budget allocation is done ONLY by the Government portal
# (see government_budget.py). When the government submits an
# allocation, a school_budget row (budget_type="government") is
# created/updated for the organization assigned to that school.
# Organizations can only VIEW these budgets and log spending
# against them - they cannot create, edit or delete an allocation.
# ============================================================

@router.get("/{organization_id}/budgets", response_model=List[SchoolBudgetOut])
def list_school_budgets(organization_id: int, school_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(SchoolBudget).filter(SchoolBudget.organization_id == organization_id)
    if school_id is not None:
        query = query.filter(SchoolBudget.school_id == school_id)
    return query.order_by(SchoolBudget.budget_period_start.desc()).all()


@router.get("/{organization_id}/budgets/{budget_id}", response_model=SchoolBudgetOut)
def get_school_budget(organization_id: int, budget_id: int, db: Session = Depends(get_db)):
    return _get_budget_or_404(db, organization_id, budget_id)


# ============================================================
# BUDGET TRANSACTIONS
# Allocated -> Spent -> Remaining -> Utilization %
# ============================================================

@router.post("/{organization_id}/budgets/{budget_id}/transactions", response_model=BudgetTransactionOut)
def add_budget_transaction(organization_id: int, budget_id: int, payload: BudgetTransactionCreate, db: Session = Depends(get_db)):
    _get_budget_or_404(db, organization_id, budget_id)

    transaction = BudgetTransaction(
        budget_id=budget_id,
        **payload.model_dump()
    )
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return transaction


@router.get("/{organization_id}/budgets/{budget_id}/transactions", response_model=List[BudgetTransactionOut])
def list_budget_transactions(organization_id: int, budget_id: int, db: Session = Depends(get_db)):
    _get_budget_or_404(db, organization_id, budget_id)
    return db.query(BudgetTransaction).filter(
        BudgetTransaction.budget_id == budget_id
    ).order_by(BudgetTransaction.date.desc()).all()


@router.get("/{organization_id}/budgets/{budget_id}/summary", response_model=BudgetSummaryOut)
def get_budget_summary(organization_id: int, budget_id: int, db: Session = Depends(get_db)):
    budget = _get_budget_or_404(db, organization_id, budget_id)

    transactions = db.query(BudgetTransaction).filter(BudgetTransaction.budget_id == budget_id).all()

    spent = Decimal("0")
    for t in transactions:
        if t.transaction_type == "spend":
            spent += t.amount
        elif t.transaction_type == "refund":
            spent -= t.amount
        # "adjustment" rows are informational and don't affect spent total

    allocated = budget.allocated_amount
    remaining = allocated - spent
    utilization = (spent / allocated * 100) if allocated else Decimal("0")

    return BudgetSummaryOut(
        budget_id=budget.budget_id,
        school_id=budget.school_id,
        allocated_amount=allocated,
        spent_amount=spent,
        remaining_amount=remaining,
        utilization_percent=utilization.quantize(Decimal("0.01")),
    )
