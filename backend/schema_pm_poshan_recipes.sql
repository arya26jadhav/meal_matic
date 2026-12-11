-- MealMatic PM POSHAN recipe-data support schema (PostgreSQL)
-- Back up the database before applying. Compatible with existing meal/ingredient tables.
-- Official PM POSHAN reference norms currently published by MoE:
-- Primary (I-V): 450 kcal, 12 g protein; 100g food grains, 20g pulses,
-- 50g vegetables, 5g oil/fat per child per school day.
-- Upper Primary (VI-VIII): 700 kcal, 20g protein; 150g grains, 30g pulses,
-- 75g vegetables, 7.5g oil/fat.
-- The recipe seeder uses kg per student and tags each recipe with state + season.

ALTER TABLE meal ADD COLUMN IF NOT EXISTS season VARCHAR(30) NOT NULL DEFAULT 'all';
ALTER TABLE meal ADD COLUMN IF NOT EXISTS region VARCHAR(100);
ALTER TABLE meal ADD COLUMN IF NOT EXISTS preparation_time INTEGER;
ALTER TABLE meal ADD COLUMN IF NOT EXISTS estimated_cost NUMERIC(12,2);

CREATE INDEX IF NOT EXISTS idx_meal_region_season ON meal(region, season);
CREATE INDEX IF NOT EXISTS idx_meal_name ON meal(meal_name);
CREATE INDEX IF NOT EXISTS idx_meal_ingredient_meal ON meal_ingredient(meal_id);
CREATE INDEX IF NOT EXISTS idx_meal_ingredient_ingredient ON meal_ingredient(ingredient_id);

CREATE TABLE IF NOT EXISTS pm_poshan_nutrition_standard (
    standard_id BIGSERIAL PRIMARY KEY,
    school_level VARCHAR(30) NOT NULL UNIQUE
        CHECK (school_level IN ('primary', 'upper_primary')),
    classes_label VARCHAR(20) NOT NULL,
    calories_kcal NUMERIC(8,2) NOT NULL CHECK (calories_kcal > 0),
    protein_g NUMERIC(8,2) NOT NULL CHECK (protein_g > 0),
    food_grains_g NUMERIC(8,2) NOT NULL CHECK (food_grains_g > 0),
    pulses_g NUMERIC(8,2) NOT NULL CHECK (pulses_g > 0),
    vegetables_g NUMERIC(8,2) NOT NULL CHECK (vegetables_g > 0),
    oil_fat_g NUMERIC(8,2) NOT NULL CHECK (oil_fat_g > 0),
    source_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    verified_on DATE NOT NULL DEFAULT CURRENT_DATE
);

INSERT INTO pm_poshan_nutrition_standard
(school_level, classes_label, calories_kcal, protein_g, food_grains_g, pulses_g,
 vegetables_g, oil_fat_g, source_name, source_url)
VALUES
('primary','Classes I-V',450,12,100,20,50,5,'Ministry of Education - PM POSHAN',
 'https://pmposhan.education.gov.in/Files/Guidelines/2023/Guidelines%20on%20PM%20POSHAN%20SCHEME.pdf'),
('upper_primary','Classes VI-VIII',700,20,150,30,75,7.5,'Ministry of Education - PM POSHAN',
 'https://pmposhan.education.gov.in/Files/Guidelines/2023/Guidelines%20on%20PM%20POSHAN%20SCHEME.pdf')
ON CONFLICT (school_level) DO UPDATE SET
 classes_label=EXCLUDED.classes_label,
 calories_kcal=EXCLUDED.calories_kcal,
 protein_g=EXCLUDED.protein_g,
 food_grains_g=EXCLUDED.food_grains_g,
 pulses_g=EXCLUDED.pulses_g,
 vegetables_g=EXCLUDED.vegetables_g,
 oil_fat_g=EXCLUDED.oil_fat_g,
 source_name=EXCLUDED.source_name,
 source_url=EXCLUDED.source_url,
 verified_on=CURRENT_DATE;

-- Optional validation view: ingredient quantities summed by category, in grams/student.
-- Category labels align with the seeder's ingredient categories.
CREATE OR REPLACE VIEW pm_poshan_recipe_portion_check AS
SELECT m.meal_id, m.meal_name, m.region AS state_name, m.season,
       ROUND(SUM(CASE WHEN LOWER(i.category) = 'grain' THEN mi.quantity_per_student * 1000 ELSE 0 END), 2) AS grains_g,
       ROUND(SUM(CASE WHEN LOWER(i.category) = 'pulse' THEN mi.quantity_per_student * 1000 ELSE 0 END), 2) AS pulses_g,
       ROUND(SUM(CASE WHEN LOWER(i.category) = 'vegetable' THEN mi.quantity_per_student * 1000 ELSE 0 END), 2) AS vegetables_g,
       ROUND(SUM(CASE WHEN LOWER(i.category) = 'oil' THEN mi.quantity_per_student * 1000 ELSE 0 END), 2) AS oil_fat_g
FROM meal m
JOIN meal_ingredient mi ON mi.meal_id = m.meal_id
JOIN ingredient i ON i.ingredient_id = mi.ingredient_id
GROUP BY m.meal_id, m.meal_name, m.region, m.season;
