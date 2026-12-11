from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from database import engine
from models import Base
import government_models  # noqa: F401  (registers the government tables before create_all)
import organization_document_catalog  # noqa: F401  (registers organization_document before create_all)
import assignment_services  # noqa: F401  (registers assignment_service before create_all)
import organization_food_source_catalog  # noqa: F401  (registers organization_food_source + proof tables before create_all)
import washroom_core  # noqa: F401  (registers school_washroom_photo before create_all)
import geotag  # noqa: F401  (registers verification_geotag before create_all)
Base.metadata.create_all(bind=engine)

# Columns added after the first release. create_all() never alters an existing table,
# so add any that are missing (safe to run on every start).
_NEW_COLUMNS = {
    ("school", "region"): "VARCHAR(100)",
    ("meal", "season"): "VARCHAR(30) DEFAULT 'all'",
    ("verification", "meal_plan_item_id"): "INTEGER",
    ("verification", "ai_score"): "NUMERIC(5,2)",
    ("verification", "ai_status"): "VARCHAR(30)",
    ("verification", "ai_result"): "TEXT",
    ("verification", "photo_hash"): "VARCHAR(64)",
    ("meal_nutrition_target", "iron_mg"): "NUMERIC(8,2)",
    ("meal_nutrition_target", "calcium_mg"): "NUMERIC(8,2)",
    ("meal_nutrition_target", "source_name"): "VARCHAR(200)",
    ("meal_plan", "inputs_snapshot"): "TEXT",
    ("ingredient", "piece_weight_g"): "NUMERIC(8,2)",
    ("ingredient", "is_allowed"): "BOOLEAN DEFAULT TRUE",
}


def _ensure_columns():
    from sqlalchemy import inspect
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())
    for (table, column), ddl in _NEW_COLUMNS.items():
        if table not in existing_tables:
            continue
        try:
            if column not in {c["name"] for c in insp.get_columns(table)}:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
        except Exception as exc:  # never block startup
            print(f"[startup] could not add {table}.{column}: {exc}")


_ensure_columns()


def _seed_default_nutrition_norms():
    """Seed PM POSHAN and ICMR-NIN micronutrient norms only if those tables are empty."""
    from datetime import date as _date
    from database import SessionLocal
    from models import MealNutritionTarget, NutritionMicronutrientNorm
    db = SessionLocal()
    try:
        if db.query(MealNutritionTarget).first() is None:
            rows = [
                MealNutritionTarget(
                    scheme_name="PM POSHAN",
                    school_stage="bal_vatika_primary",
                    calories_kcal=450,
                    protein_g=12,
                    food_grains_g=100,
                    pulses_g=20,
                    vegetables_g=50,
                    oil_fat_g=5,
                    iron_mg=3.9,
                    calcium_mg=180.0,
                    source_name="Ministry of Education / PM POSHAN Scheme Guidelines + ICMR-NIN 30% meal share",
                    source_url="https://pmposhan.education.gov.in/Files/Guidelines/2023/Guidelines%20on%20PM%20POSHAN%20SCHEME.pdf",
                    verified_at=_date.today(),
                    status="official_reference",
                ),
                MealNutritionTarget(
                    scheme_name="PM POSHAN",
                    school_stage="primary",
                    calories_kcal=450,
                    protein_g=12,
                    food_grains_g=100,
                    pulses_g=20,
                    vegetables_g=50,
                    oil_fat_g=5,
                    iron_mg=4.8,
                    calcium_mg=180.0,
                    source_name="Ministry of Education / PM POSHAN Scheme Norms + ICMR-NIN 30% meal share",
                    source_url="https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=2290055&lang=2&reg=48",
                    verified_at=_date.today(),
                    status="official_reference",
                ),
                MealNutritionTarget(
                    scheme_name="PM POSHAN",
                    school_stage="upper_primary",
                    calories_kcal=700,
                    protein_g=20,
                    food_grains_g=150,
                    pulses_g=30,
                    vegetables_g=75,
                    oil_fat_g=7.5,
                    iron_mg=6.3,
                    calcium_mg=240.0,
                    source_name="Ministry of Education / PM POSHAN Scheme Norms + ICMR-NIN 30% meal share",
                    source_url="https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=2290055&lang=2&reg=48",
                    verified_at=_date.today(),
                    status="official_reference",
                ),
            ]
            db.add_all(rows)
            db.commit()

        if db.query(NutritionMicronutrientNorm).first() is None:
            micro_seed = [
                ("4-6", "boys", 13.0, 600.0),
                ("4-6", "girls", 13.0, 600.0),
                ("7-9", "boys", 16.0, 600.0),
                ("7-9", "girls", 16.0, 600.0),
                ("10-12", "boys", 21.0, 800.0),
                ("10-12", "girls", 27.0, 800.0),
                ("13-15", "boys", 32.0, 800.0),
                ("13-15", "girls", 27.0, 800.0),
            ]
            db.add_all([
                NutritionMicronutrientNorm(
                    scheme_name="ICMR-NIN RDA",
                    age_bracket=bracket,
                    gender=gender,
                    iron_rda_mg=iron_rda,
                    calcium_rda_mg=ca_rda,
                    meal_share=0.30,
                    iron_meal_mg=round(iron_rda * 0.30, 2),
                    calcium_meal_mg=round(ca_rda * 0.30, 1),
                    source_name="ICMR-NIN RDA (30% school meal share)",
                    source_url="https://www.nin.res.in/downloads/DietaryGuidelinesforNINwebsite.pdf",
                    status="official_reference",
                )
                for bracket, gender, iron_rda, ca_rda in micro_seed
            ])
            db.commit()
    except Exception as exc:
        db.rollback()
        print(f"[startup] could not seed nutrition norms: {exc}")
    finally:
        db.close()


_seed_default_nutrition_norms()


def _seed_default_piece_weights():
    """Populate Ingredient.piece_weight_g from documented seeds when NULL on count-based ingredients."""
    from database import SessionLocal
    from models import Ingredient
    from optimization import units as units_mod
    db = SessionLocal()
    try:
        rows = db.query(Ingredient).filter(Ingredient.piece_weight_g.is_(None)).all()
        changed = 0
        for ing in rows:
            if units_mod.normalize_unit(ing.unit) in ("pieces", "dozen"):
                sug = units_mod.suggested_seed_piece_weight_g(ing.name)
                if sug is not None:
                    ing.piece_weight_g = sug
                    changed += 1
        if changed:
            db.commit()
    except Exception as exc:
        db.rollback()
        print(f"[startup] could not seed piece_weight_g: {exc}")
    finally:
        db.close()


_seed_default_piece_weights()

app = FastAPI(
    title="EDI School Meal Management API",
    version="1.0.0"
)

import os
# Always allow the local Vite dev/preview origins. Add any deployment-specific
# origins from CORS_ORIGINS rather than letting an incomplete .env value remove
# localhost during local development.
_default_origins = {
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
}
_configured_origins = {
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
}
_origins = sorted(_default_origins | _configured_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,  # Vite dev/preview servers; override with CORS_ORIGINS=a,b in .env
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {
        "message": "EDI Backend is running"
    }


@app.get("/api/test-db")
def test_database():
    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT NOW()"))
            current_time = result.scalar()

        return {
            "success": True,
            "message": "Database connected successfully",
            "time": current_time
        }

    except Exception as error:
        return {
            "success": False,
            "message": "Database connection failed",
            "error": str(error)
        }


from auth import router as auth_router
app.include_router(auth_router)

from school import router as school_router
app.include_router(school_router)

from document   import router as documents_router
app.include_router(documents_router)

from quality import router as quality_router
app.include_router(quality_router)


from daily_input import router as daily_input_router
app.include_router(daily_input_router)

from dashboard import router as dashboard_router
app.include_router(dashboard_router)

from government import router as government_router
app.include_router(government_router)

from government_monitoring import router as government_monitoring_router
app.include_router(government_monitoring_router)

from government_documents import router as government_documents_router
app.include_router(government_documents_router)

from government_allocation import router as government_allocation_router
app.include_router(government_allocation_router)

from government_budget import router as government_budget_router
app.include_router(government_budget_router)

from organization import router as organization_router
app.include_router(organization_router)

from organization_dashboard import router as organization_dashboard_router
app.include_router(organization_dashboard_router)


from organization_school import router as organization_school_router
app.include_router(organization_school_router)

from supplier import router as supplier_router
app.include_router(supplier_router)


from supply_delivery import router as supply_delivery_router
app.include_router(supply_delivery_router)

from organization_budget import router as organization_budget_router
app.include_router(organization_budget_router)

from organization_inventory import router as organization_inventory_router
app.include_router(organization_inventory_router)

from organization_pricing import router as organization_pricing_router
app.include_router(organization_pricing_router)

from organization_kitchen import router as organization_kitchen_router
app.include_router(organization_kitchen_router)

from organization_recipe import router as organization_recipe_router
app.include_router(organization_recipe_router)

from organization_meal_plan import router as organization_meal_plan_router
app.include_router(organization_meal_plan_router)

from organization_optimizer import router as organization_optimizer_router
app.include_router(organization_optimizer_router)

from organization_procurement import router as organization_procurement_router
app.include_router(organization_procurement_router)

from ml_prediction import router as ml_prediction_router
app.include_router(ml_prediction_router)

from organization_documents import router as organization_documents_router
app.include_router(organization_documents_router)

from school_washroom import router as school_washroom_router
app.include_router(school_washroom_router)

from organization_food_source import router as organization_food_source_router
app.include_router(organization_food_source_router)
