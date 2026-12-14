-- Phase 00: read-only inventory. Does not create tables or enable extensions.
SELECT
    current_setting('server_version') AS postgres_version,
    pg_size_pretty(pg_database_size(current_database())) AS database_size,
    (
        SELECT coalesce(jsonb_agg(jsonb_build_object(
            'name', name,
            'available_version', default_version,
            'installed_version', installed_version
        ) ORDER BY name), '[]'::jsonb)
        FROM pg_available_extensions
        WHERE name IN ('vector', 'pgmq')
    ) AS extensions;
