-- Remove the tables created by 007 and 008. The planner reads meal_nutrition_target and
-- nutrition_micronutrient_norm instead, so these two are no longer needed.
-- Run once from the backend folder:
--   python -c "from database import SessionLocal; db = SessionLocal(); db.connection().exec_driver_sql(open(r'sql\009_remove_guideline_tables.sql', encoding='utf-8').read()); db.commit(); db.close(); print('Done')"

DROP TABLE IF EXISTS guideline_rule;
DROP TABLE IF EXISTS guideline_document;
