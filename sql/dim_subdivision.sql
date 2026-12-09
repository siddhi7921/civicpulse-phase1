-- Holds recognized subdivisions and the Unallocated catch-all. Grain: one row per subdivision. Sources: raw_dockets_stage. Key columns: subdivision_key, subdivision_name.
CREATE TABLE IF NOT EXISTS dim_subdivision (
    subdivision_key BIGINT PRIMARY KEY,
    subdivision_name VARCHAR NOT NULL UNIQUE,
    area_type VARCHAR NOT NULL,
    is_allocated BOOLEAN NOT NULL,
    valid_from DATE NOT NULL,
    valid_to DATE
);

DELETE FROM dim_subdivision;
INSERT INTO dim_subdivision
    (subdivision_key, subdivision_name, area_type, is_allocated, valid_from, valid_to)
WITH names AS (
    SELECT DISTINCT trim(subdivision) AS subdivision_name
    FROM raw_dockets_stage
    UNION SELECT 'Unallocated'
), keyed AS (
    SELECT CASE WHEN subdivision_name = 'Unallocated' THEN 0
                ELSE row_number() OVER (ORDER BY subdivision_name) END AS subdivision_key,
           subdivision_name
    FROM names
)
SELECT subdivision_key, subdivision_name, 'MIXED', subdivision_name <> 'Unallocated',
       DATE '1900-01-01', NULL
FROM keyed
ON CONFLICT (subdivision_name) DO UPDATE SET
    subdivision_key = excluded.subdivision_key,
    area_type = excluded.area_type,
    is_allocated = excluded.is_allocated,
    valid_from = excluded.valid_from,
    valid_to = excluded.valid_to;

CREATE OR REPLACE VIEW dim_geography AS
SELECT subdivision_key AS geography_key, subdivision_name AS geography_name,
       area_type, is_allocated, valid_from, valid_to
FROM dim_subdivision;
