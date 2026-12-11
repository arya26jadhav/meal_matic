-- Documented baseline seed for state_profile and ingredient_region_season across all served states
-- and active ingredients. Rows whose regional harvest calendar was not in an official state table are
-- marked with evidence_status = 'needs_local_validation' (documented agricultural estimates) so they are
-- distinguishable from verified state horticultural calendars.

BEGIN;

INSERT INTO state_profile (state_code, state_name, is_union_territory, official_menu_source_url, menu_approval_status, notes)
VALUES
    ('MH', 'Maharashtra', FALSE, 'https://pmposhan.education.gov.in', 'draft', 'Seeded served state'),
    ('KA', 'Karnataka', FALSE, 'https://pmposhan.education.gov.in', 'draft', 'Seeded served state'),
    ('GJ', 'Gujarat', FALSE, 'https://pmposhan.education.gov.in', 'draft', 'Seeded served state'),
    ('OD', 'Odisha', FALSE, 'https://pmposhan.education.gov.in', 'draft', 'Seeded served state'),
    ('TN', 'Tamil Nadu', FALSE, 'https://pmposhan.education.gov.in', 'draft', 'Seeded served state')
ON CONFLICT (state_name) DO NOTHING;

-- Cool-season vegetables: winter / cool months (Nov-Mar); marked needs_local_validation (estimate)
INSERT INTO ingredient_region_season (
    ingredient_id, state_id, season_name, available_from_month, available_to_month,
    availability_level, source_url, evidence_status
)
SELECT i.ingredient_id, sp.state_id, 'winter', 11, 3,
       'seasonal', 'https://nhb.gov.in (seasonal estimate - needs_local_validation)', 'needs_local_validation'
FROM ingredient i
CROSS JOIN state_profile sp
WHERE COALESCE(LOWER(i.status), 'active') <> 'inactive'
  AND LOWER(i.ingredient_name) IN ('cauliflower', 'peas', 'carrot')
  AND NOT EXISTS (
      SELECT 1 FROM ingredient_region_season irs
      WHERE irs.ingredient_id = i.ingredient_id AND irs.state_id = sp.state_id AND irs.season_name = 'winter'
  );

-- Year-round grains, pulses, oils, condiments, and widely available produce: marked needs_local_validation (estimate)
INSERT INTO ingredient_region_season (
    ingredient_id, state_id, season_name, available_from_month, available_to_month,
    availability_level, source_url, evidence_status
)
SELECT i.ingredient_id, sp.state_id, 'all_year', 1, 12,
       'common', 'https://pmposhan.education.gov.in (baseline estimate - needs_local_validation)', 'needs_local_validation'
FROM ingredient i
CROSS JOIN state_profile sp
WHERE COALESCE(LOWER(i.status), 'active') <> 'inactive'
  AND LOWER(i.ingredient_name) NOT IN ('cauliflower', 'peas', 'carrot')
  AND NOT EXISTS (
      SELECT 1 FROM ingredient_region_season irs
      WHERE irs.ingredient_id = i.ingredient_id AND irs.state_id = sp.state_id AND irs.season_name = 'all_year'
  );

COMMIT;
