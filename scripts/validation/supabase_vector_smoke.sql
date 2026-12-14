-- Read-only synthetic 768-dimensional cosine test. No tables or AI requests.
WITH vectors AS (
    SELECT
        array_prepend(1::real, array_fill(0::real, ARRAY[767]))::extensions.vector AS a,
        (ARRAY[0, 1]::real[] || array_fill(0::real, ARRAY[766]))::extensions.vector AS b
)
SELECT
    extensions.vector_dims(a) AS dimensions,
    a OPERATOR(extensions.<=>) a AS identical_distance,
    a OPERATOR(extensions.<=>) b AS orthogonal_distance,
    (
        extensions.vector_dims(a) = 768
        AND abs(a OPERATOR(extensions.<=>) a) < 0.000001
        AND abs((a OPERATOR(extensions.<=>) b) - 1) < 0.000001
    ) AS passed
FROM vectors;
