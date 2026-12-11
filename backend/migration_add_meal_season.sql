-- PostgreSQL migration; back up first.
ALTER TABLE meal ADD COLUMN IF NOT EXISTS season VARCHAR(30) DEFAULT 'all';
UPDATE meal SET season = 'all' WHERE season IS NULL OR BTRIM(season) = '';
