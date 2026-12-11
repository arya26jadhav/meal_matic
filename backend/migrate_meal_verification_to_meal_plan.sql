-- Run once against PostgreSQL before deploying the updated quality.py/models.py.
-- Existing delivery-based verification rows remain intact; new rows link directly to meal_plan_item.
ALTER TABLE verification ALTER COLUMN delivery_id DROP NOT NULL;
ALTER TABLE verification ADD COLUMN IF NOT EXISTS meal_plan_item_id INTEGER NULL;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_verification_meal_plan_item_id'
    ) THEN
        ALTER TABLE verification
        ADD CONSTRAINT fk_verification_meal_plan_item_id
        FOREIGN KEY (meal_plan_item_id) REFERENCES meal_plan_item(meal_plan_item_id) ON DELETE CASCADE;
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS ix_verification_meal_plan_item_id ON verification(meal_plan_item_id);
