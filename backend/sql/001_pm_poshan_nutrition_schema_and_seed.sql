-- MealMatic PM POSHAN nutrition reference extension
-- Target DB: PostgreSQL. Take a backup and verify existing table/column names first.
-- Existing core tables expected: ingredient(ingredient_id), meal(meal_id), meal_ingredient.
-- This script adds reference tables; it does not replace or delete existing data.

BEGIN;

CREATE TABLE IF NOT EXISTS data_source_registry (
    source_id BIGSERIAL PRIMARY KEY,
    entity_type VARCHAR(40) NOT NULL,
    source_name VARCHAR(200) NOT NULL,
    source_url TEXT NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    verification_status VARCHAR(30) NOT NULL DEFAULT 'official_reference',
    notes TEXT
);

CREATE TABLE IF NOT EXISTS meal_nutrition_target (
    target_id BIGSERIAL PRIMARY KEY,
    scheme_name VARCHAR(80) NOT NULL DEFAULT 'PM POSHAN',
    effective_from DATE,
    effective_to DATE,
    school_stage VARCHAR(30) NOT NULL CHECK (school_stage IN ('bal_vatika_primary','primary','upper_primary')),
    calories_kcal NUMERIC(8,2) NOT NULL CHECK (calories_kcal >= 0),
    protein_g NUMERIC(8,2) NOT NULL CHECK (protein_g >= 0),
    food_grains_g NUMERIC(8,2) NOT NULL CHECK (food_grains_g >= 0),
    pulses_g NUMERIC(8,2) NOT NULL CHECK (pulses_g >= 0),
    vegetables_g NUMERIC(8,2) NOT NULL CHECK (vegetables_g >= 0),
    oil_fat_g NUMERIC(8,2) NOT NULL CHECK (oil_fat_g >= 0),
    salt_condiments_note TEXT NOT NULL DEFAULT 'As per need under applicable guidance',
    source_id BIGINT REFERENCES data_source_registry(source_id),
    source_url TEXT NOT NULL,
    verified_at DATE NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'official_reference' CHECK (status IN ('draft','official_reference','superseded')),
    UNIQUE (scheme_name, effective_from, school_stage)
);

CREATE TABLE IF NOT EXISTS state_profile (
    state_id BIGSERIAL PRIMARY KEY,
    state_code VARCHAR(20) UNIQUE,
    state_name VARCHAR(100) NOT NULL UNIQUE,
    is_union_territory BOOLEAN NOT NULL DEFAULT FALSE,
    official_menu_source_url TEXT,
    source_checked_at DATE,
    menu_approval_status VARCHAR(24) NOT NULL DEFAULT 'not_verified'
        CHECK (menu_approval_status IN ('not_verified','draft','under_review','state_approved')),
    notes TEXT
);

CREATE TABLE IF NOT EXISTS ingredient_region_season (
    id BIGSERIAL PRIMARY KEY,
    ingredient_id BIGINT NOT NULL REFERENCES ingredient(ingredient_id) ON DELETE CASCADE,
    state_id BIGINT NOT NULL REFERENCES state_profile(state_id) ON DELETE CASCADE,
    season_name VARCHAR(20) NOT NULL CHECK (season_name IN ('summer','monsoon','winter','all_year')),
    available_from_month SMALLINT CHECK (available_from_month BETWEEN 1 AND 12),
    available_to_month SMALLINT CHECK (available_to_month BETWEEN 1 AND 12),
    availability_level VARCHAR(20) NOT NULL CHECK (availability_level IN ('common','seasonal','limited','unknown')),
    source_url TEXT,
    evidence_status VARCHAR(24) NOT NULL DEFAULT 'needs_local_validation'
        CHECK (evidence_status IN ('official','verified_local','needs_local_validation','demo')),
    UNIQUE (ingredient_id, state_id, season_name)
);

CREATE TABLE IF NOT EXISTS meal_region_profile (
    profile_id BIGSERIAL PRIMARY KEY,
    meal_id BIGINT NOT NULL REFERENCES meal(meal_id) ON DELETE CASCADE,
    state_id BIGINT NOT NULL REFERENCES state_profile(state_id) ON DELETE CASCADE,
    local_name VARCHAR(200),
    season_name VARCHAR(20) NOT NULL DEFAULT 'all_year'
        CHECK (season_name IN ('summer','monsoon','winter','all_year')),
    dietary_notes TEXT,
    approval_status VARCHAR(24) NOT NULL DEFAULT 'draft'
        CHECK (approval_status IN ('draft','nutrition_review','state_approved','retired')),
    source_url TEXT,
    UNIQUE (meal_id, state_id, season_name)
);

CREATE TABLE IF NOT EXISTS ingredient_substitution (
    substitution_id BIGSERIAL PRIMARY KEY,
    meal_id BIGINT REFERENCES meal(meal_id) ON DELETE CASCADE,
    original_ingredient_id BIGINT NOT NULL REFERENCES ingredient(ingredient_id),
    substitute_ingredient_id BIGINT NOT NULL REFERENCES ingredient(ingredient_id),
    state_id BIGINT REFERENCES state_profile(state_id),
    season_name VARCHAR(20) CHECK (season_name IN ('summer','monsoon','winter','all_year')),
    original_quantity_g NUMERIC(10,3) NOT NULL CHECK (original_quantity_g > 0),
    substitute_quantity_g NUMERIC(10,3) NOT NULL CHECK (substitute_quantity_g > 0),
    reason VARCHAR(40) NOT NULL CHECK (reason IN ('seasonal_availability','local_preference','supply_shortage','cost','nutrition_improvement','other')),
    nutrition_delta_kcal NUMERIC(10,3),
    nutrition_delta_protein_g NUMERIC(10,3),
    allergen_warning TEXT,
    requires_approval BOOLEAN NOT NULL DEFAULT TRUE,
    approval_status VARCHAR(24) NOT NULL DEFAULT 'proposed'
        CHECK (approval_status IN ('proposed','nutrition_review','approved','rejected')),
    source_url TEXT,
    CHECK (original_ingredient_id <> substitute_ingredient_id)
);

CREATE TABLE IF NOT EXISTS meal_recipe_nutrition (
    recipe_nutrition_id BIGSERIAL PRIMARY KEY,
    meal_id BIGINT NOT NULL REFERENCES meal(meal_id) ON DELETE CASCADE,
    serving_basis VARCHAR(24) NOT NULL CHECK (serving_basis IN ('per_student','per_100g_cooked')),
    serving_size_g NUMERIC(10,3),
    calories_kcal NUMERIC(10,3),
    protein_g NUMERIC(10,3),
    fat_g NUMERIC(10,3),
    carbohydrates_g NUMERIC(10,3),
    iron_mg NUMERIC(10,4),
    calcium_mg NUMERIC(10,4),
    calculation_method VARCHAR(20) NOT NULL CHECK (calculation_method IN ('calculated','lab','imported')),
    source_url TEXT,
    review_status VARCHAR(28) NOT NULL DEFAULT 'estimated'
        CHECK (review_status IN ('estimated','nutritionist_reviewed','approved','lab_verified')),
    calculated_at TIMESTAMPTZ,
    notes TEXT
);

-- Nutrition basis/provenance columns: existing values should be audited before assigning a basis.
ALTER TABLE ingredient_nutrition ADD COLUMN IF NOT EXISTS basis_quantity_g NUMERIC(10,3);
ALTER TABLE ingredient_nutrition ADD COLUMN IF NOT EXISTS basis_state VARCHAR(24);
ALTER TABLE ingredient_nutrition ADD COLUMN IF NOT EXISTS source_name VARCHAR(200);
ALTER TABLE ingredient_nutrition ADD COLUMN IF NOT EXISTS source_url TEXT;
ALTER TABLE ingredient_nutrition ADD COLUMN IF NOT EXISTS source_version VARCHAR(100);
ALTER TABLE ingredient_nutrition ADD COLUMN IF NOT EXISTS verified_at DATE;
ALTER TABLE ingredient_nutrition ADD COLUMN IF NOT EXISTS data_quality_status VARCHAR(24) NOT NULL DEFAULT 'pending_review';

-- Recipe quantities need a declared state/basis. Existing rows remain NULL until audited.
ALTER TABLE meal_ingredient ADD COLUMN IF NOT EXISTS quantity_basis VARCHAR(24);
ALTER TABLE meal_ingredient ADD COLUMN IF NOT EXISTS is_optional BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE meal_ingredient ADD COLUMN IF NOT EXISTS notes TEXT;

INSERT INTO data_source_registry (entity_type, source_name, source_url, verification_status, notes)
SELECT 'nutrition_standard', 'Ministry of Education / PM POSHAN scheme nutrition norms',
       'https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=2290055&lang=2&reg=48',
       'official_reference', 'Per-child, per-school-day energy, protein and food-quantity norms; retrieved for MealMatic reference data.'
WHERE NOT EXISTS (
    SELECT 1 FROM data_source_registry WHERE source_url = 'https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=2290055&lang=2&reg=48'
);

-- Effective date is intentionally NULL because this is a continuing scheme norm, not a newly asserted start date.
INSERT INTO meal_nutrition_target
    (scheme_name, effective_from, school_stage, calories_kcal, protein_g, food_grains_g, pulses_g,
     vegetables_g, oil_fat_g, salt_condiments_note, source_url, verified_at, status)
SELECT 'PM POSHAN', NULL, 'primary', 450, 12, 100, 20, 50, 5,
       'As per need under applicable guidance',
       'https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=2290055&lang=2&reg=48', CURRENT_DATE, 'official_reference'
WHERE NOT EXISTS (SELECT 1 FROM meal_nutrition_target WHERE scheme_name='PM POSHAN' AND effective_from IS NULL AND school_stage='primary');

INSERT INTO meal_nutrition_target
    (scheme_name, effective_from, school_stage, calories_kcal, protein_g, food_grains_g, pulses_g,
     vegetables_g, oil_fat_g, salt_condiments_note, source_url, verified_at, status)
SELECT 'PM POSHAN', NULL, 'upper_primary', 700, 20, 150, 30, 75, 7.5,
       'As per need under applicable guidance',
       'https://www.pib.gov.in/PressReleaseIframePage.aspx?PRID=2290055&lang=2&reg=48', CURRENT_DATE, 'official_reference'
WHERE NOT EXISTS (SELECT 1 FROM meal_nutrition_target WHERE scheme_name='PM POSHAN' AND effective_from IS NULL AND school_stage='upper_primary');

-- Bal Vatika is covered by the same primary-stage quantities in the PM POSHAN guideline PDF.
INSERT INTO meal_nutrition_target
    (scheme_name, effective_from, school_stage, calories_kcal, protein_g, food_grains_g, pulses_g,
     vegetables_g, oil_fat_g, salt_condiments_note, source_url, verified_at, status)
SELECT 'PM POSHAN', NULL, 'bal_vatika_primary', 450, 12, 100, 20, 50, 5,
       'As per need under applicable guidance',
       'https://pmposhan.education.gov.in/Files/Guidelines/2023/Guidelines%20on%20PM%20POSHAN%20SCHEME.pdf', CURRENT_DATE, 'official_reference'
WHERE NOT EXISTS (SELECT 1 FROM meal_nutrition_target WHERE scheme_name='PM POSHAN' AND effective_from IS NULL AND school_stage='bal_vatika_primary');

COMMIT;

-- IMPORTANT:
-- 1) This seeds official scheme norms only. It does NOT claim a meal recipe meets those norms.
-- 2) PM POSHAN's scheme table specifies calories/protein and food quantities; it does not set numerical per-meal
--    iron/calcium/carbohydrate/fat targets in this table. Keep such values NULL unless separately sourced.
-- 3) Verify actual FK/PK names and DB engine before running; if your deployment is SQLite/MySQL, translate this migration.
