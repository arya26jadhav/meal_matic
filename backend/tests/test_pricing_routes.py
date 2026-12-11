"""Unit tests for backend/organization_pricing.py routes using current SQLAlchemy models."""
import os
import sys
import tempfile
from datetime import date, timedelta
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database import Base
from models import Ingredient, Organization, Supplier
from organization_pricing import (
    add_ingredient_availability,
    add_ingredient_price,
    delete_ingredient_price,
    list_current_ingredient_prices,
    list_ingredient_availability,
    list_ingredient_prices,
    update_ingredient_availability,
    update_ingredient_price,
)
from schemas import (
    IngredientAvailabilityCreate,
    IngredientAvailabilityUpdate,
    IngredientPriceCreate,
    IngredientPriceUpdate,
)


def _make_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    eng = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    with Session() as db:
        org = Organization(organization_name="Pricing Test Org", status="ACTIVE")
        ing1 = Ingredient(name="Rice", category="grain", unit="kg", status="active")
        ing2 = Ingredient(name="Toor dal", category="pulse", unit="kg", status="active")
        sup = Supplier(supplier_name="Agro Mart", status="active")
        db.add_all([org, ing1, ing2, sup])
        db.commit()
        ids = {
            "org_id": org.organization_id,
            "ing1_id": ing1.ingredient_id,
            "ing2_id": ing2.ingredient_id,
            "sup_id": sup.supplier_id,
        }
    return eng, path, Session, ids


def test_create_read_current_update_and_delete_ingredient_price():
    eng, path, Session, ids = _make_db()
    today = date(2026, 4, 10)
    try:
        with Session() as db:
            # POST create two prices for ing1 across different effective dates
            p_old = add_ingredient_price(
                ids["org_id"],
                IngredientPriceCreate(
                    ingredient_id=ids["ing1_id"],
                    supplier_id=ids["sup_id"],
                    price_per_unit=Decimal("42.50"),
                    effective_date=today - timedelta(days=10),
                ),
                db=db,
            )
            p_new = add_ingredient_price(
                ids["org_id"],
                IngredientPriceCreate(
                    ingredient_id=ids["ing1_id"],
                    supplier_id=ids["sup_id"],
                    price_per_unit=Decimal("46.00"),
                    effective_date=today,
                ),
                db=db,
            )
            assert p_old["ingredient_id"] == ids["ing1_id"]
            assert p_new["supplier_id"] == ids["sup_id"]
            assert p_new["supplier_ingredient_id"] is not None

            # GET list all prices & filter by ingredient_id
            all_rows = list_ingredient_prices(ids["org_id"], ingredient_id=ids["ing1_id"], db=db)
            assert len(all_rows) == 2
            assert Decimal(str(all_rows[0]["price_per_unit"])) == Decimal("46.00")

            # GET current price per ingredient returns the latest row
            cur = list_current_ingredient_prices(ids["org_id"], db=db)
            assert len(cur) == 1
            assert cur[0]["price_id"] == p_new["price_id"]

            # PUT update price
            upd = update_ingredient_price(
                ids["org_id"],
                p_new["price_id"],
                IngredientPriceUpdate(price_per_unit=Decimal("49.25")),
                db=db,
            )
            assert Decimal(str(upd["price_per_unit"])) == Decimal("49.25")
            cur_after_upd = list_current_ingredient_prices(ids["org_id"], db=db)
            assert Decimal(str(cur_after_upd[0]["price_per_unit"])) == Decimal("49.25")

            # DELETE price
            res = delete_ingredient_price(ids["org_id"], p_new["price_id"], db=db)
            assert res == {"deleted": True, "price_id": p_new["price_id"]}
            remaining = list_ingredient_prices(ids["org_id"], ingredient_id=ids["ing1_id"], db=db)
            assert len(remaining) == 1
            assert remaining[0]["price_id"] == p_old["price_id"]

            # 404 check on missing delete
            try:
                delete_ingredient_price(ids["org_id"], 99999, db=db)
                assert False, "Expected 404 for unknown price_id"
            except HTTPException as exc:
                assert exc.status_code == 404
    finally:
        eng.dispose()
        os.remove(path)


def test_create_read_and_update_ingredient_availability():
    eng, path, Session, ids = _make_db()
    try:
        with Session() as db:
            a1 = add_ingredient_availability(
                ids["org_id"],
                IngredientAvailabilityCreate(
                    ingredient_id=ids["ing1_id"],
                    region="Maharashtra",
                    is_available=True,
                    available_quantity=Decimal("100.0"),
                ),
                db=db,
            )
            a2 = add_ingredient_availability(
                ids["org_id"],
                IngredientAvailabilityCreate(
                    ingredient_id=ids["ing2_id"],
                    region="Maharashtra",
                    is_available=False,
                    available_quantity=Decimal("0.0"),
                ),
                db=db,
            )
            assert a1["is_available"] is True
            assert a1["availability_status"] == "available"
            assert a2["is_available"] is False
            assert a2["availability_status"] == "unavailable"

            only_avail = list_ingredient_availability(ids["org_id"], available_only=True, db=db)
            assert [r["availability_id"] for r in only_avail] == [a1["availability_id"]]

            a2_upd = update_ingredient_availability(
                ids["org_id"],
                a2["availability_id"],
                IngredientAvailabilityUpdate(is_available=True, available_quantity=Decimal("25.0")),
                db=db,
            )
            assert a2_upd["is_available"] is True
            assert a2_upd["availability_status"] == "available"
            only_avail_after = list_ingredient_availability(ids["org_id"], available_only=True, db=db)
            assert len(only_avail_after) == 2
    finally:
        eng.dispose()
        os.remove(path)
