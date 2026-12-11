-- Add nullable piece_weight_g column on ingredient and seed documented piece weights
-- for count-based ingredients where piece_weight_g is not yet populated.

BEGIN;

ALTER TABLE ingredient
    ADD COLUMN IF NOT EXISTS piece_weight_g NUMERIC(8, 2);

-- Documented seed weights (grams per piece)
UPDATE ingredient
SET piece_weight_g = CASE
    WHEN LOWER(ingredient_name) LIKE '%egg%' THEN 50.0
    WHEN LOWER(ingredient_name) LIKE '%banana%' THEN 100.0
    WHEN LOWER(ingredient_name) LIKE '%apple%' THEN 150.0
    WHEN LOWER(ingredient_name) LIKE '%orange%' THEN 130.0
    WHEN LOWER(ingredient_name) LIKE '%lemon%' THEN 50.0
    WHEN LOWER(ingredient_name) LIKE '%potato%' THEN 100.0
    WHEN LOWER(ingredient_name) LIKE '%tomato%' THEN 80.0
    WHEN LOWER(ingredient_name) LIKE '%onion%' THEN 80.0
    WHEN LOWER(ingredient_name) LIKE '%roti%' OR LOWER(ingredient_name) LIKE '%chapati%' THEN 40.0
    WHEN LOWER(ingredient_name) LIKE '%bread%' THEN 30.0
    ELSE piece_weight_g
END
WHERE piece_weight_g IS NULL;

COMMIT;
