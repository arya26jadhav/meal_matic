-- Add ingredient.is_allowed (forbidden ingredient control) and ensure state_profile
-- and ingredient_region_season tables exist for seasonal ingredient filtering.

BEGIN;

ALTER TABLE ingredient
    ADD COLUMN IF NOT EXISTS is_allowed BOOLEAN NOT NULL DEFAULT TRUE;

CREATE TABLE IF NOT EXISTS state_profile (
    state_id BIGSERIAL PRIMARY KEY,
    state_code VARCHAR(20) UNIQUE,
    state_name VARCHAR(100) NOT NULL UNIQUE,
    is_union_territory BOOLEAN NOT NULL DEFAULT FALSE,
    official_menu_source_url TEXT,
    source_checked_at DATE,
    menu_approval_status VARCHAR(24) NOT NULL DEFAULT 'not_verified',
    notes TEXT
);

CREATE TABLE IF NOT EXISTS ingredient_region_season (
    id BIGSERIAL PRIMARY KEY,
    ingredient_id BIGINT NOT NULL REFERENCES ingredient(ingredient_id) ON DELETE CASCADE,
    state_id BIGINT NOT NULL REFERENCES state_profile(state_id) ON DELETE CASCADE,
    season_name VARCHAR(20) NOT NULL,
    available_from_month SMALLINT CHECK (available_from_month BETWEEN 1 AND 12),
    available_to_month SMALLINT CHECK (available_to_month BETWEEN 1 AND 12),
    availability_level VARCHAR(20) NOT NULL DEFAULT 'seasonal',
    source_url TEXT,
    evidence_status VARCHAR(24) NOT NULL DEFAULT 'needs_local_validation',
    UNIQUE (ingredient_id, state_id, season_name)
);

COMMIT;
