-- Holds canonical complaint categories and applicable restoration targets. Grain: one row per standardized nature. Sources: raw_dockets_stage. Key columns: category_key, nature.
CREATE TABLE IF NOT EXISTS dim_category (
    category_key BIGINT PRIMARY KEY,
    nature VARCHAR NOT NULL UNIQUE,
    is_in_scope BOOLEAN NOT NULL,
    urban_sla_hours DECIMAL(8,2),
    rural_sla_hours DECIMAL(8,2),
    target_source VARCHAR,
    valid_from DATE NOT NULL,
    valid_to DATE
);

DELETE FROM dim_category;
INSERT INTO dim_category
    (category_key, nature, is_in_scope, urban_sla_hours, rural_sla_hours,
     target_source, valid_from, valid_to)
WITH categories AS (
    SELECT DISTINCT upper(trim(nature)) AS nature
    FROM raw_dockets_stage
), keyed AS (
    SELECT row_number() OVER (ORDER BY nature) AS category_key, nature
    FROM categories
)
SELECT category_key, nature, TRUE,
       CASE WHEN nature LIKE '%NO SUPPLY%' THEN 4.00 END,
       CASE WHEN nature LIKE '%NO SUPPLY%' THEN 24.00 END,
       CASE WHEN nature LIKE '%NO SUPPLY%' THEN 'project_spec.md default' END,
       DATE '1900-01-01', NULL
FROM keyed
ON CONFLICT (nature) DO UPDATE SET
    category_key = excluded.category_key,
    is_in_scope = excluded.is_in_scope,
    urban_sla_hours = excluded.urban_sla_hours,
    rural_sla_hours = excluded.rural_sla_hours,
    target_source = excluded.target_source,
    valid_from = excluded.valid_from,
    valid_to = excluded.valid_to;

CREATE OR REPLACE VIEW dim_fault_category AS
SELECT category_key AS fault_category_key, nature AS fault_category,
       is_in_scope, urban_sla_hours, rural_sla_hours, target_source,
       valid_from, valid_to
FROM dim_category;
