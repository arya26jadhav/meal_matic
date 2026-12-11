"""
MealMatic PM POSHAN regional + seasonal recipe seeder (PostgreSQL / SQLAlchemy).

Run from the backend directory after applying schema_pm_poshan_recipes.sql:
    python seed_india_recipes.py

Uses existing models: Ingredient, IngredientNutrition, Meal, MealIngredient.
Idempotent by recipe name + ingredient name. Nutrient values are approximate raw-ingredient
reference values per 100 g and must be validated against authoritative food-composition data.
"""
from decimal import Decimal
from sqlalchemy import inspect
from database import SessionLocal
from models import Ingredient, IngredientNutrition, Meal, MealIngredient

# name: category, unit, kcal, protein_g, fat_g, carbs_g, iron_mg, calcium_mg per 100g
INGREDIENTS = {
    "Rice": ("grain", "kg", 360, 7.0, 0.6, 80.0, 0.8, 10),
    "Wheat": ("grain", "kg", 340, 12.0, 1.7, 72.0, 3.5, 30),
    "Jowar": ("grain", "kg", 329, 10.4, 3.5, 72.6, 4.1, 25),
    "Bajra": ("grain", "kg", 361, 11.6, 5.0, 67.5, 8.0, 42),
    "Ragi": ("grain", "kg", 336, 7.3, 1.3, 72.0, 3.9, 344),
    "Wheat daliya": ("grain", "kg", 342, 12.0, 1.7, 75.0, 3.5, 30),
    "Maize": ("grain", "kg", 365, 9.4, 4.7, 74.3, 2.7, 7),
    "Toor dal": ("pulse", "kg", 335, 22.3, 1.7, 57.6, 5.0, 73),
    "Moong dal": ("pulse", "kg", 347, 24.0, 1.2, 59.9, 6.7, 124),
    "Masoor dal": ("pulse", "kg", 352, 25.1, 1.1, 60.1, 7.5, 35),
    "Chana dal": ("pulse", "kg", 360, 20.8, 5.6, 60.9, 4.6, 56),
    "Urad dal": ("pulse", "kg", 341, 25.2, 1.6, 58.9, 7.6, 138),
    "Cowpea": ("pulse", "kg", 336, 23.5, 1.3, 60.0, 8.3, 110),
    "Soybean": ("pulse", "kg", 446, 36.5, 19.9, 30.2, 15.7, 277),
    "Potato": ("vegetable", "kg", 77, 2.0, 0.1, 17.5, 0.8, 12),
    "Carrot": ("vegetable", "kg", 41, 0.9, 0.2, 9.6, 0.3, 33),
    "Pumpkin": ("vegetable", "kg", 26, 1.0, 0.1, 6.5, 0.8, 21),
    "Spinach": ("vegetable", "kg", 23, 2.9, 0.4, 3.6, 2.7, 99),
    "Amaranth leaves": ("vegetable", "kg", 23, 2.5, 0.3, 4.0, 2.3, 215),
    "Drumstick leaves": ("vegetable", "kg", 64, 9.4, 1.4, 8.3, 4.0, 185),
    "Tomato": ("vegetable", "kg", 18, 0.9, 0.2, 3.9, 0.3, 10),
    "Onion": ("vegetable", "kg", 40, 1.1, 0.1, 9.3, 0.2, 23),
    "Peas": ("vegetable", "kg", 81, 5.4, 0.4, 14.5, 1.5, 25),
    "Cabbage": ("vegetable", "kg", 25, 1.3, 0.1, 5.8, 0.5, 40),
    "Bottle gourd": ("vegetable", "kg", 14, 0.6, 0.0, 3.4, 0.2, 20),
    "Green beans": ("vegetable", "kg", 31, 1.8, 0.2, 7.0, 1.0, 37),
    "Cauliflower": ("vegetable", "kg", 25, 1.9, 0.3, 5.0, 0.4, 22),
    "Sweet potato": ("vegetable", "kg", 86, 1.6, 0.1, 20.1, 0.6, 30),
    "Groundnut oil": ("oil", "kg", 884, 0, 100, 0, 0, 0),
    "Mustard oil": ("oil", "kg", 884, 0, 100, 0, 0, 0),
    "Fortified vegetable oil": ("oil", "kg", 884, 0, 100, 0, 0, 0),
    "Double fortified salt": ("condiment", "kg", 0, 0, 0, 0, 0, 0),
    "Turmeric": ("condiment", "kg", 312, 9.7, 3.3, 67.1, 55.0, 168),
    "Cumin": ("condiment", "kg", 375, 17.8, 22.3, 44.2, 66.4, 931),
}

# State, broad food tradition, preferred staple, pulse, all-season vegetable.
# This is a practical starting menu taxonomy, not a claim that every district eats identically.
STATE_PROFILES = [
("Andhra Pradesh","South","Rice","Toor dal","Drumstick leaves","Andhra-style pappu rice"),
("Arunachal Pradesh","North East","Rice","Cowpea","Cabbage","Rice with local greens and dal"),
("Assam","North East","Rice","Masoor dal","Pumpkin","Assam-style rice and dal"),
("Bihar","East","Rice","Masoor dal","Potato","Rice, dal and seasonal tarkari"),
("Chhattisgarh","Central","Rice","Chana dal","Amaranth leaves","Rice and leafy-green dal"),
("Goa","West Coast","Rice","Moong dal","Bottle gourd","Goan-style vegetable khichdi"),
("Gujarat","West","Wheat daliya","Moong dal","Bottle gourd","Gujarati dalia khichdi"),
("Haryana","North","Wheat","Chana dal","Carrot","Wheat daliya with dal and vegetables"),
("Himachal Pradesh","Himalayan","Wheat daliya","Masoor dal","Spinach","Himachali-style dalia and greens"),
("Jharkhand","East","Rice","Chana dal","Pumpkin","Rice with chana dal and pumpkin"),
("Karnataka","South","Ragi","Toor dal","Drumstick leaves","Ragi-dal meal with greens"),
("Kerala","South West Coast","Rice","Moong dal","Green beans","Kerala-style rice, dal and vegetables"),
("Madhya Pradesh","Central","Wheat","Chana dal","Spinach","Wheat-dalia and dal with greens"),
("Maharashtra","West","Jowar","Toor dal","Pumpkin","Maharashtrian varan and seasonal bhaji"),
("Manipur","North East","Rice","Cowpea","Cabbage","Rice with pulses and local greens"),
("Meghalaya","North East","Rice","Cowpea","Green beans","Rice, pulses and seasonal vegetables"),
("Mizoram","North East","Rice","Cowpea","Cabbage","Rice and mild vegetable-pulse stew"),
("Nagaland","North East","Rice","Cowpea","Cabbage","Rice with local greens and pulses"),
("Odisha","East Coast","Rice","Moong dal","Pumpkin","Odia-style dalma-inspired rice"),
("Punjab","North","Wheat","Chana dal","Cauliflower","Wheat daliya with chana dal"),
("Rajasthan","West Dry","Bajra","Moong dal","Bottle gourd","Bajra-moong khichdi"),
("Sikkim","Himalayan","Rice","Masoor dal","Cabbage","Rice, lentils and seasonal greens"),
("Tamil Nadu","South","Rice","Toor dal","Drumstick leaves","Sambar-rice style vegetable meal"),
("Telangana","Deccan","Rice","Toor dal","Bottle gourd","Telangana-style pappu and rice"),
("Tripura","North East","Rice","Masoor dal","Pumpkin","Rice with dal and seasonal greens"),
("Uttar Pradesh","North","Wheat daliya","Masoor dal","Potato","Dalia, dal and seasonal sabzi"),
("Uttarakhand","Himalayan","Wheat","Masoor dal","Spinach","Wheat and lentil meal with greens"),
("West Bengal","East","Rice","Masoor dal","Potato","Bengali-style rice, dal and tarkari"),
]

SEASON_VEG = {
    "summer": ["Bottle gourd", "Pumpkin", "Drumstick leaves"],
    "monsoon": ["Pumpkin", "Amaranth leaves", "Bottle gourd"],
    "winter": ["Carrot", "Peas", "Cauliflower", "Spinach", "Cabbage"],
}
SEASONS = ["summer", "monsoon", "winter"]

def ensure_season_column(db):
    insp = inspect(db.get_bind())
    if "meal" not in insp.get_table_names():
        raise RuntimeError("meal table not found. Run your existing migrations first.")
    cols = {c["name"] for c in insp.get_columns("meal")}
    if "season" not in cols:
        raise RuntimeError("meal.season is missing. Apply migration_add_meal_season.sql first.")

def get_or_create_ingredient(db, name, values):
    category, unit, kcal, protein, fat, carbs, iron, calcium = values
    obj = db.query(Ingredient).filter(Ingredient.name == name).first()
    if not obj:
        obj = Ingredient(name=name, category=category, unit=unit,
                         description="Seeded reference ingredient; validate local sourcing.",
                         status="active")
        db.add(obj); db.flush()
    nutrition = db.query(IngredientNutrition).filter(
        IngredientNutrition.ingredient_id == obj.ingredient_id).first()
    if not nutrition:
        nutrition = IngredientNutrition(
            ingredient_id=obj.ingredient_id, calories=Decimal(str(kcal)),
            protein=Decimal(str(protein)), fat=Decimal(str(fat)),
            carbohydrates=Decimal(str(carbs)), iron=Decimal(str(iron)),
            calcium=Decimal(str(calcium)))
        db.add(nutrition)
    return obj

def main():
    db = SessionLocal()
    try:
        ensure_season_column(db)
        ingredient_rows = {name: get_or_create_ingredient(db, name, vals)
                           for name, vals in INGREDIENTS.items()}
        db.flush()
        created = 0
        # Separate recipes for primary and upper-primary make per-student portions explicit.
        for state, region, grain, pulse, base_veg, dish in STATE_PROFILES:
            for season in SEASONS:
                seasonal_veg = next((v for v in SEASON_VEG[season] if v != base_veg),
                                    SEASON_VEG[season][0])
                veg = base_veg if season == "summer" else seasonal_veg
                for level, quantities in [
                    ("primary", {"grain": .100, "pulse": .020, "veg": .050, "oil": .005}),
                    ("upper-primary", {"grain": .150, "pulse": .030, "veg": .075, "oil": .0075}),
                ]:
                    recipe_name = f"{dish} - {level.replace('-', ' ').title()} - {season.title()}"
                    meal = db.query(Meal).filter(Meal.meal_name == recipe_name).first()
                    if not meal:
                        meal = Meal(meal_name=recipe_name, meal_type="lunch",
                                    region=state, season=season, preparation_time=45,
                                    estimated_cost=None)
                        db.add(meal); db.flush(); created += 1
                    else:
                        # Keep the current recipe mapping idempotent; don't overwrite user edits.
                        continue
                    rows = [
                        (grain, quantities["grain"]),
                        (pulse, quantities["pulse"]),
                        (veg, quantities["veg"] * .60),
                        ("Onion", quantities["veg"] * .20),
                        ("Tomato", quantities["veg"] * .20),
                        ("Fortified vegetable oil", quantities["oil"]),
                        ("Double fortified salt", .001),
                        ("Turmeric", .0005),
                        ("Cumin", .0005),
                    ]
                    for ingredient_name, qty_kg in rows:
                        db.add(MealIngredient(meal_id=meal.meal_id,
                            ingredient_id=ingredient_rows[ingredient_name].ingredient_id,
                            unit="kg", quantity_per_student=Decimal(str(qty_kg))))
        db.commit()
        print(f"Seed complete. Recipes newly created: {created}; states: {len(STATE_PROFILES)}.")
        print("Important: quantities are raw-ingredient kg/student; nutrition values are estimates.")
        print("Run your nutrition validator before production and confirm local state menu circulars.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    main()
