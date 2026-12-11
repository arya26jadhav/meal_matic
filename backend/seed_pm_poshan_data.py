
"""
Idempotently seed synthetic PM POSHAN demonstration data.

Run from the backend folder:
    python seed_pm_poshan_data.py

IMPORTANT:
- These are synthetic demo records, not verified real institutions.
- Nutritional values are indicative estimates.
- Quantities are stored in kg per student, except liquids in litres.
- Validate nutrition and state-specific menus before operational use.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import inspect
from database import SessionLocal

from models import (
    School,
    Organization,
    Enrollment,
    OrganizationSchoolAssignment,
    Ingredient,
    IngredientNutrition,
    Meal,
    MealIngredient,
)


STATES = [
    ("Maharashtra", [
        ("Pune", "Haveli"),
        ("Nashik", "Nashik"),
        ("Nagpur", "Nagpur"),
        ("Kolhapur", "Karvir"),
        ("Satara", "Satara"),
    ]),
    ("Karnataka", [
        ("Bengaluru Urban", "Bengaluru South"),
        ("Mysuru", "Mysuru"),
        ("Belagavi", "Belagavi"),
        ("Dharwad", "Hubballi"),
        ("Udupi", "Udupi"),
    ]),
    ("Tamil Nadu", [
        ("Chennai", "Ambattur"),
        ("Madurai", "Madurai East"),
        ("Coimbatore", "Coimbatore North"),
        ("Salem", "Salem"),
        ("Tiruchirappalli", "Srirangam"),
    ]),
    ("Gujarat", [
        ("Ahmedabad", "Daskroi"),
        ("Vadodara", "Savli"),
        ("Surat", "Choryasi"),
        ("Rajkot", "Rajkot"),
        ("Bhavnagar", "Sihor"),
    ]),
    ("Odisha", [
        ("Khordha", "Bhubaneswar"),
        ("Cuttack", "Cuttack Sadar"),
        ("Puri", "Pipili"),
        ("Sambalpur", "Sambalpur"),
        ("Ganjam", "Chhatrapur"),
    ]),
]


# Ingredient data:
# category, unit, kcal/100g, protein g/100g, iron mg/100g, calcium mg/100g
#
# These are approximate raw-food reference values, not laboratory values.
INGREDIENTS = {
    "Rice": ("grain", "kg", 360, 7.0, 0.8, 10),
    "Wheat": ("grain", "kg", 340, 12.0, 3.5, 30),
    "Jowar": ("grain", "kg", 329, 10.4, 4.1, 25),
    "Ragi": ("grain", "kg", 336, 7.3, 3.9, 344),

    "Toor dal": ("pulse", "kg", 335, 22.3, 5.0, 73),
    "Moong dal": ("pulse", "kg", 347, 24.0, 6.7, 124),
    "Chana dal": ("pulse", "kg", 360, 20.8, 4.6, 56),
    "Soybean": ("pulse", "kg", 446, 36.5, 15.7, 277),

    "Potato": ("vegetable", "kg", 77, 2.0, 0.8, 12),
    "Carrot": ("vegetable", "kg", 41, 0.9, 0.3, 33),
    "Pumpkin": ("vegetable", "kg", 26, 1.0, 0.8, 21),
    "Spinach": ("vegetable", "kg", 23, 2.9, 2.7, 99),
    "Drumstick leaves": ("vegetable", "kg", 64, 9.4, 4.0, 185),
    "Tomato": ("vegetable", "kg", 18, 0.9, 0.3, 10),
    "Onion": ("vegetable", "kg", 40, 1.1, 0.2, 23),
    "Peas": ("vegetable", "kg", 81, 5.4, 1.5, 25),
    "Cabbage": ("vegetable", "kg", 25, 1.3, 0.5, 40),

    "Groundnut oil": ("oil", "litre", 884, 0, 0, 0),
    "Jaggery": ("sweetener", "kg", 383, 0.4, 11, 80),
    "Banana": ("fruit", "kg", 89, 1.1, 0.3, 5),
}


REGIONAL_MEALS = [
    (
        "Maharashtra",
        "Varan-bhaat with seasonal vegetables",
        ["Rice", "Toor dal", "Pumpkin", "Onion", "Groundnut oil"],
        "all",
    ),
    (
        "Maharashtra",
        "Jowar khichdi with spinach",
        ["Jowar", "Moong dal", "Spinach", "Tomato", "Groundnut oil"],
        "winter",
    ),
    (
        "Maharashtra",
        "Rice and moong dal khichdi",
        ["Rice", "Moong dal", "Carrot", "Peas", "Groundnut oil"],
        "monsoon",
    ),
    (
        "Karnataka",
        "Bisi bele bath style rice and dal",
        ["Rice", "Toor dal", "Carrot", "Peas", "Groundnut oil"],
        "all",
    ),
    (
        "Karnataka",
        "Ragi mudde style ragi meal with dal",
        ["Ragi", "Toor dal", "Spinach", "Tomato", "Groundnut oil"],
        "winter",
    ),
    (
        "Tamil Nadu",
        "Sambar rice with vegetables",
        ["Rice", "Toor dal", "Drumstick leaves", "Pumpkin", "Groundnut oil"],
        "all",
    ),
    (
        "Tamil Nadu",
        "Vegetable rice with moong dal",
        ["Rice", "Moong dal", "Carrot", "Cabbage", "Groundnut oil"],
        "summer",
    ),
    (
        "Gujarat",
        "Vegetable khichdi with dal",
        ["Rice", "Moong dal", "Potato", "Carrot", "Groundnut oil"],
        "all",
    ),
    (
        "Gujarat",
        "Wheat-jowar vegetable khichdi",
        ["Wheat", "Jowar", "Chana dal", "Spinach", "Groundnut oil"],
        "winter",
    ),
    (
        "Odisha",
        "Rice dalma-style lentil vegetables",
        ["Rice", "Toor dal", "Pumpkin", "Potato", "Groundnut oil"],
        "all",
    ),
    (
        "Odisha",
        "Rice and moong dal with greens",
        ["Rice", "Moong dal", "Spinach", "Tomato", "Groundnut oil"],
        "monsoon",
    ),
]


def ensure_season_column(db):
    """Fail clearly if the database migration has not been applied."""
    inspector = inspect(db.get_bind())

    if "meal" not in inspector.get_table_names():
        raise RuntimeError(
            "The meal table does not exist in the connected database."
        )

    columns = {
        column["name"]
        for column in inspector.get_columns("meal")
    }

    if "season" not in columns:
        raise RuntimeError(
            "The meal.season column is missing. "
            "Apply migration_add_meal_season.sql first."
        )


def location_for(index):
    """Return a deterministic state, district, and block."""
    state, districts = STATES[index % len(STATES)]
    district, block = districts[
        (index // len(STATES)) % len(districts)
    ]
    return state, district, block


def seed_organizations(db):
    organizations = []

    for i in range(1, 101):
        state, district, block = location_for(i - 1)
        name = f"DEMO- PM POSHAN Cooking Agency {i:03d}"

        obj = (
            db.query(Organization)
            .filter(
                Organization.organization_name == name
            )
            .first()
        )

        if obj is None:
            obj = Organization(
                organization_name=name,
                organization_type="Cooking Agency / NGO (demo)",
                registration_number=f"DEMO-REG-{i:04d}",
                address=f"{block}, {district}, {state}, India",
                organization_contact=None,
                organization_email=(
                    f"demo.org{i:03d}@example.invalid"
                ),
                contact_person_name=f"Demo Coordinator {i:03d}",
                status="demo_seed",
            )
            db.add(obj)
            db.flush()

        organizations.append(obj)

    return organizations


def seed_schools_and_enrollment(db, organizations):
    schools = []

    for i in range(1, 101):
        state, district, block = location_for(i - 1)
        name = f"DEMO- PM POSHAN Government School {i:03d}"

        school = (
            db.query(School)
            .filter(School.school_name == name)
            .first()
        )

        if school is None:
            school = School(
                school_name=name,
                udise_code=f"DEMO-UDISE-{i:06d}",
                school_type="Government Primary / Upper Primary (demo)",
                location=f"{block}, {district}, {state}, India",
                region=state,
                school_email=(
                    f"demo.school{i:03d}@example.invalid"
                ),
                status="demo_seed",
            )
            db.add(school)
            db.flush()

        schools.append(school)

        academic_year = "2026-27"

        existing_enrollment = (
            db.query(Enrollment)
            .filter_by(
                school_id=school.school_id,
                academic_year=academic_year,
            )
            .first()
        )

        if existing_enrollment is None:
            for grade in range(1, 9):
                boys = 18 + ((i * 7 + grade * 3) % 28)
                girls = 17 + ((i * 5 + grade * 4) % 29)

                db.add(
                    Enrollment(
                        school_id=school.school_id,
                        academic_year=academic_year,
                        class_grade=str(grade),
                        age_group=(
                            "6-10" if grade <= 5 else "11-14"
                        ),
                        boys_count=boys,
                        girls_count=girls,
                    )
                )

        assignment = (
            db.query(OrganizationSchoolAssignment)
            .filter_by(
                organization_id=organizations[i - 1].organization_id,
                school_id=school.school_id,
            )
            .first()
        )

        if assignment is None:
            db.add(
                OrganizationSchoolAssignment(
                    organization_id=organizations[
                        i - 1
                    ].organization_id,
                    school_id=school.school_id,
                    operation_start_date=date(2026, 6, 1),
                    service_status="active",
                )
            )

    return schools


def seed_ingredients(db):
    ingredients = {}

    for name, details in INGREDIENTS.items():
        category, unit, kcal, protein, iron, calcium = details

        ingredient = (
            db.query(Ingredient)
            .filter(Ingredient.name == name)
            .first()
        )

        if ingredient is None:
            ingredient = Ingredient(
                name=name,
                category=category,
                unit=unit,
                description=(
                    "Indicative raw-food composition; "
                    "validate against a reliable food-composition source."
                ),
                status="active",
            )
            db.add(ingredient)
            db.flush()

        ingredients[name] = ingredient

        nutrition = (
            db.query(IngredientNutrition)
            .filter_by(ingredient_id=ingredient.ingredient_id)
            .first()
        )

        if nutrition is None:
            nutrition = IngredientNutrition(
                ingredient_id=ingredient.ingredient_id,
                calories=kcal,
                protein=protein,
                iron=iron,
                calcium=calcium,
            )
            db.add(nutrition)
            db.flush()

        # Update the two optional columns only if the model supports them.
        nutrition_columns = {
            column["name"]
            for column in inspect(db.get_bind()).get_columns(
                "ingredient_nutrition"
            )
        }

        if "fat" in nutrition_columns:
            nutrition.fat = (
                884 if name == "Groundnut oil" else 0
            )

        if "carbohydrates" in nutrition_columns:
            nutrition.carbohydrates = 0

    return ingredients


def seed_meals(db, ingredients):
    for region, meal_name, parts, season in REGIONAL_MEALS:
        meal = (
            db.query(Meal)
            .filter(Meal.meal_name == meal_name)
            .first()
        )

        if meal is None:
            meal = Meal(
                meal_name=meal_name,
                meal_type="lunch",
                region=region,
                season=season,
                preparation_time=45,
                estimated_cost=Decimal("8.00"),
            )
            db.add(meal)
            db.flush()
        else:
            meal.region = region
            meal.season = season

        # Do not duplicate recipe ingredients when rerunning.
        existing_rows = (
            db.query(MealIngredient)
            .filter_by(meal_id=meal.meal_id)
            .all()
        )

        existing_ingredient_ids = {
            row.ingredient_id for row in existing_rows
        }

        # Use the component quantities as a starting template.
        # These are not a claim of full nutritional compliance.
        vegetable_count = sum(
            1
            for name in parts
            if INGREDIENTS[name][0] == "vegetable"
        )

        for name in parts:
            ingredient = ingredients[name]

            if ingredient.ingredient_id in existing_ingredient_ids:
                continue

            category, unit = INGREDIENTS[name][0:2]

            if category == "grain":
                quantity = Decimal("0.100")
            elif category == "pulse":
                quantity = Decimal("0.020")
            elif category == "vegetable":
                quantity = (
                    Decimal("0.050")
                    / Decimal(max(1, vegetable_count))
                )
            elif category == "oil":
                # 5 ml oil per student.
                quantity = Decimal("0.005")
            elif category == "fruit":
                quantity = Decimal("0.050")
            elif category == "sweetener":
                quantity = Decimal("0.005")
            else:
                quantity = Decimal("0.010")

            db.add(
                MealIngredient(
                    meal_id=meal.meal_id,
                    ingredient_id=ingredient.ingredient_id,
                    quantity_per_student=quantity.quantize(
                        Decimal("0.0001")
                    ),
                    unit=unit,
                )
            )


def main():
    db = SessionLocal()

    try:
        ensure_season_column(db)

        organizations = seed_organizations(db)
        seed_schools_and_enrollment(db, organizations)

        ingredients = seed_ingredients(db)
        seed_meals(db, ingredients)

        db.commit()

        print(
            {
                "schools_seeded": len(organizations),
                "organizations_seeded": len(organizations),
                "regional_seasonal_recipes": len(REGIONAL_MEALS),
                "ingredients": len(INGREDIENTS),
                "note": (
                    "Synthetic demo data only. "
                    "Not verified real institutions or "
                    "validated nutrition plans."
                ),
            }
        )

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
