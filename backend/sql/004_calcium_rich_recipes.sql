-- Seed calcium-rich Maharashtra PM POSHAN recipes using existing database ingredients
-- (Ragi, Soybean, Drumstick leaves, Amaranth leaves, Moong dal, Spinach, Rice, Wheat, Groundnut oil)
-- so all 4 government targets (calories, protein, iron, calcium) can be satisfied without lowering thresholds.

BEGIN;

-- 1. Ragi Amaranth Bhakri & Moong Dal (~455 kcal, 14.3g protein, 6.28mg Fe, 419.9mg Ca per serving)
INSERT INTO meal (meal_name, meal_type, region, season, preparation_time)
SELECT 'Ragi Amaranth Bhakri & Moong Dal', 'lunch', 'Maharashtra', 'all', 40
WHERE NOT EXISTS (SELECT 1 FROM meal WHERE meal_name = 'Ragi Amaranth Bhakri & Moong Dal');

INSERT INTO meal_ingredient (meal_id, ingredient_id, unit, quantity_per_student)
SELECT m.meal_id, i.ingredient_id, v.unit, v.qty
FROM meal m
JOIN (VALUES
    ('Ragi', 'kg', 0.080),
    ('Moong dal', 'kg', 0.030),
    ('Amaranth leaves', 'kg', 0.050),
    ('Groundnut oil', 'litre', 0.008)
) AS v(ing_name, unit, qty) ON TRUE
JOIN ingredient i ON LOWER(i.ingredient_name) = LOWER(v.ing_name)
WHERE m.meal_name = 'Ragi Amaranth Bhakri & Moong Dal'
  AND NOT EXISTS (
      SELECT 1 FROM meal_ingredient mi WHERE mi.meal_id = m.meal_id AND mi.ingredient_id = i.ingredient_id
  );

-- 2. Soybean Drumstick Khichdi (~461 kcal, 20.5g protein, 8.8mg Fe, 320.2mg Ca per serving)
INSERT INTO meal (meal_name, meal_type, region, season, preparation_time)
SELECT 'Soybean Drumstick Khichdi', 'lunch', 'Maharashtra', 'all', 45
WHERE NOT EXISTS (SELECT 1 FROM meal WHERE meal_name = 'Soybean Drumstick Khichdi');

INSERT INTO meal_ingredient (meal_id, ingredient_id, unit, quantity_per_student)
SELECT m.meal_id, i.ingredient_id, v.unit, v.qty
FROM meal m
JOIN (VALUES
    ('Rice', 'kg', 0.070),
    ('Ragi', 'kg', 0.040),
    ('Soybean', 'kg', 0.030),
    ('Drumstick leaves', 'kg', 0.050),
    ('Groundnut oil', 'litre', 0.008)
) AS v(ing_name, unit, qty) ON TRUE
JOIN ingredient i ON LOWER(i.ingredient_name) = LOWER(v.ing_name)
WHERE m.meal_name = 'Soybean Drumstick Khichdi'
  AND NOT EXISTS (
      SELECT 1 FROM meal_ingredient mi WHERE mi.meal_id = m.meal_id AND mi.ingredient_id = i.ingredient_id
  );

-- 3. Nachni Satva & Spinach Dal Bowl (~489 kcal, 16.6g protein, 6.77mg Fe, 298.9mg Ca per serving)
INSERT INTO meal (meal_name, meal_type, region, season, preparation_time)
SELECT 'Nachni Satva & Spinach Dal Bowl', 'lunch', 'Maharashtra', 'all', 35
WHERE NOT EXISTS (SELECT 1 FROM meal WHERE meal_name = 'Nachni Satva & Spinach Dal Bowl');

INSERT INTO meal_ingredient (meal_id, ingredient_id, unit, quantity_per_student)
SELECT m.meal_id, i.ingredient_id, v.unit, v.qty
FROM meal m
JOIN (VALUES
    ('Ragi', 'kg', 0.060),
    ('Wheat', 'kg', 0.040),
    ('Moong dal', 'kg', 0.025),
    ('Spinach', 'kg', 0.050),
    ('Groundnut oil', 'litre', 0.006)
) AS v(ing_name, unit, qty) ON TRUE
JOIN ingredient i ON LOWER(i.ingredient_name) = LOWER(v.ing_name)
WHERE m.meal_name = 'Nachni Satva & Spinach Dal Bowl'
  AND NOT EXISTS (
      SELECT 1 FROM meal_ingredient mi WHERE mi.meal_id = m.meal_id AND mi.ingredient_id = i.ingredient_id
  );

-- Also ensure shared/neutral all-region menu option has a calcium-rich recipe using existing ingredients
INSERT INTO meal (meal_name, meal_type, region, season, preparation_time)
SELECT 'Ragi Moong & Greens Khichdi', 'lunch', 'all', 'all', 40
WHERE NOT EXISTS (SELECT 1 FROM meal WHERE meal_name = 'Ragi Moong & Greens Khichdi');

INSERT INTO meal_ingredient (meal_id, ingredient_id, unit, quantity_per_student)
SELECT m.meal_id, i.ingredient_id, v.unit, v.qty
FROM meal m
JOIN (VALUES
    ('Ragi', 'kg', 0.080),
    ('Moong dal', 'kg', 0.030),
    ('Spinach', 'kg', 0.060),
    ('Groundnut oil', 'litre', 0.008)
) AS v(ing_name, unit, qty) ON TRUE
JOIN ingredient i ON LOWER(i.ingredient_name) = LOWER(v.ing_name)
WHERE m.meal_name = 'Ragi Moong & Greens Khichdi'
  AND NOT EXISTS (
      SELECT 1 FROM meal_ingredient mi WHERE mi.meal_id = m.meal_id AND mi.ingredient_id = i.ingredient_id
  );

COMMIT;
