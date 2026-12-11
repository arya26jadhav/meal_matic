-- Add allergen/dietary tagging tables for ingredients and schools, and ensure
-- ingredient_substitution exists for approved state/meal substitutions.

BEGIN;

CREATE TABLE IF NOT EXISTS ingredient_dietary_tag (
    id SERIAL PRIMARY KEY,
    ingredient_id INTEGER NOT NULL REFERENCES ingredient(ingredient_id) ON DELETE CASCADE,
    tag_type VARCHAR(30) NOT NULL,
    tag_value VARCHAR(60) NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS school_dietary_restriction (
    restriction_id SERIAL PRIMARY KEY,
    school_id INTEGER NOT NULL REFERENCES school(school_id) ON DELETE CASCADE,
    restriction_type VARCHAR(30) NOT NULL,
    restriction_value VARCHAR(60) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS ingredient_substitution (
    substitution_id BIGSERIAL PRIMARY KEY,
    meal_id BIGINT REFERENCES meal(meal_id) ON DELETE CASCADE,
    original_ingredient_id BIGINT NOT NULL REFERENCES ingredient(ingredient_id),
    substitute_ingredient_id BIGINT NOT NULL REFERENCES ingredient(ingredient_id),
    state_id BIGINT REFERENCES state_profile(state_id),
    season_name VARCHAR(20),
    original_quantity_g NUMERIC(10,3) NOT NULL CHECK (original_quantity_g > 0),
    substitute_quantity_g NUMERIC(10,3) NOT NULL CHECK (substitute_quantity_g > 0),
    reason VARCHAR(40) NOT NULL DEFAULT 'supply_shortage',
    nutrition_delta_kcal NUMERIC(10,3),
    nutrition_delta_protein_g NUMERIC(10,3),
    allergen_warning TEXT,
    requires_approval BOOLEAN NOT NULL DEFAULT TRUE,
    approval_status VARCHAR(24) NOT NULL DEFAULT 'proposed',
    source_url TEXT,
    CHECK (original_ingredient_id <> substitute_ingredient_id)
);

COMMIT;
