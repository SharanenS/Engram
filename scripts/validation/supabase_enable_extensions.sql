-- Phase 00 infrastructure setup, not an application migration history.
-- Run in the dedicated Engram project after reviewing the inventory.
-- Enables extensions persistently; does not create application tables or queues.
BEGIN;
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
CREATE EXTENSION IF NOT EXISTS pgmq;
COMMIT;

SELECT
    e.extname AS name,
    e.extversion AS installed_version,
    n.nspname AS extension_schema
FROM pg_extension AS e
JOIN pg_namespace AS n ON n.oid = e.extnamespace
WHERE e.extname IN ('vector', 'pgmq')
ORDER BY e.extname;
