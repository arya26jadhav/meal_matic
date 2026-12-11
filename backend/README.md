# MealMatic regional and seasonal recipe data pack

## Included
- `schema_pm_poshan_recipes.sql`: PostgreSQL migration, PM POSHAN standard table, indexes and portion-check view.
- `seed_india_recipes.py`: idempotent seed script using the existing SQLAlchemy `Ingredient`, `IngredientNutrition`, `Meal`, and `MealIngredient` models in your backend.
- Creates 28-state starter coverage, three seasons (summer/monsoon/winter), and primary/upper-primary recipe variants: up to 168 recipes.

## Run
1. Back up PostgreSQL (you said your database is already backed up; still create a fresh backup before applying schema changes).
2. Copy both files into the backend directory where `database.py` and `models.py` live.
3. Check that `Meal` in `models.py` includes `season = Column(String(30), nullable=True, default="all")` and `region`.
4. Apply the SQL schema using pgAdmin Query Tool or `psql` against the same database configured in the backend.
5. Activate the backend virtual environment and run:
   `python seed_india_recipes.py`
6. Verify:
   `SELECT region, season, COUNT(*) FROM meal GROUP BY region, season ORDER BY region, season;`
   `SELECT * FROM pm_poshan_recipe_portion_check ORDER BY state_name, season, meal_name;`
7. Run your meal-plan optimizer and inspect generated recommendations.

## Important integration notes
- The seeder creates records in the existing `meal` and `meal_ingredient` tables that the current optimizer already reads. It does not create fake schools, organisations, attendance, inventory or login users.
- Quantities are kg of raw ingredients per child. The food norms are portion targets, not proof that every recipe hits the calorie/protein target. A complete meal's actual energy/protein must be computed from validated ingredient nutrition data and cooking yields.
- The script's food-composition values are approximate placeholders for development. Replace/validate them against authoritative Indian food-composition data (e.g. ICMR-NIN) and have a qualified nutrition professional or state menu authority approve recipes before operational use.
- Regional dish labels are menu inspirations, not a substitute for the relevant State/UT approved menu circular. Local district, tribal/remote-area availability, allergies, religious/cultural constraints, budget, and inventory should be applied at school level.
- This starter pack covers the 28 states, not union territories. Add UT-specific menu records if your deployed schools include UTs.
- Seeded oil is labelled `Fortified vegetable oil`, and salt is `Double fortified salt` to support the scheme's fortification emphasis. Actual procurement should only use these where supplied/approved and recorded in inventory.

## Known code issue to check
Your existing `MealCreate` schema may not include `season`, even though the SQLAlchemy model does. That is okay for this seeder, but if the API must create/edit seasonal recipes, add `season: Optional[str] = "all"` to `MealCreate` and `MealUpdate`, and ensure `MealOut` returns it. The optimizer must filter by `Meal.season` using the plan date and by `Meal.region` matching the school's state; otherwise seasonal tags won't affect recommendations.
