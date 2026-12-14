-- Read-only tabular output so extension versions are easy to inspect.
SELECT
    name,
    default_version AS available_version,
    installed_version
FROM pg_available_extensions
WHERE name IN ('vector', 'pgmq')
ORDER BY name;
