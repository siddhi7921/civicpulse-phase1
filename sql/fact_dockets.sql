-- Holds one canonical, valid in-scope docket with its dimensional, closure, and SLA attributes. Grain: one row per docket_id. Sources: raw_dockets_stage, dim_calendar, dim_subdivision, dim_category. Key columns: docket_id, date_key, subdivision_key, category_key.
CREATE TABLE IF NOT EXISTS fact_dockets (
    docket_id VARCHAR PRIMARY KEY,
    date_key INTEGER NOT NULL,
    subdivision_key BIGINT NOT NULL,
    category_key BIGINT NOT NULL,
    feeder_id VARCHAR,
    outage_event_id UUID,
    cons_cat VARCHAR,
    logged_at TIMESTAMP NOT NULL,
    closed_at TIMESTAMP,
    resolution_hours DECIMAL(12,4),
    sla_target_hours DECIMAL(8,2),
    is_sla_breach BOOLEAN,
    is_planned_shutdown BOOLEAN NOT NULL,
    source_file VARCHAR NOT NULL,
    source_row_number BIGINT NOT NULL,
    file_checksum VARCHAR NOT NULL
);

DELETE FROM fact_dockets;
INSERT INTO fact_dockets
    (docket_id, date_key, subdivision_key, category_key, feeder_id, outage_event_id,
     cons_cat, logged_at, closed_at, resolution_hours, sla_target_hours, is_sla_breach,
     is_planned_shutdown, source_file, source_row_number, file_checksum)
SELECT s.docket_id, c.date_key, g.subdivision_key, d.category_key,
       s.feeder_id, NULL, s.cons_cat, s.logged_at, s.closed_at,
       CASE WHEN s.closed_at IS NOT NULL
            THEN cast(date_diff('microsecond', s.logged_at, s.closed_at) / 3600000000.0 AS DECIMAL(12,4)) END,
       CASE g.area_type WHEN 'URBAN' THEN d.urban_sla_hours
                        WHEN 'RURAL' THEN d.rural_sla_hours END,
       CASE WHEN s.closed_at IS NULL OR
                 (CASE g.area_type WHEN 'URBAN' THEN d.urban_sla_hours
                                   WHEN 'RURAL' THEN d.rural_sla_hours END) IS NULL
            THEN NULL
            ELSE s.closed_at > s.logged_at +
                 (CASE g.area_type WHEN 'URBAN' THEN d.urban_sla_hours
                                   WHEN 'RURAL' THEN d.rural_sla_hours END) * INTERVAL '1 hour' END,
       FALSE, s.source_file, s.source_row_number, s.file_checksum
FROM raw_dockets_stage AS s
JOIN dim_calendar AS c ON c.full_date = cast(s.logged_at AS DATE)
JOIN dim_subdivision AS g ON g.subdivision_name = s.subdivision
JOIN dim_category AS d ON d.nature = upper(trim(s.nature))
ON CONFLICT (docket_id) DO UPDATE SET
    date_key = excluded.date_key,
    subdivision_key = excluded.subdivision_key,
    category_key = excluded.category_key,
    feeder_id = excluded.feeder_id,
    cons_cat = excluded.cons_cat,
    logged_at = excluded.logged_at,
    closed_at = excluded.closed_at,
    resolution_hours = excluded.resolution_hours,
    sla_target_hours = excluded.sla_target_hours,
    is_sla_breach = excluded.is_sla_breach,
    source_file = excluded.source_file,
    source_row_number = excluded.source_row_number,
    file_checksum = excluded.file_checksum;
