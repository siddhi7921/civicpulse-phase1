-- Holds grouped nonblank-feeder supply interruptions and links member dockets. Grain: one event per feeder/subdivision rolling cluster. Sources: fact_dockets, dim_category. Key columns: outage_event_id, feeder_id, event_start_at.
CREATE TABLE IF NOT EXISTS fact_feeder_events (
    outage_event_id UUID PRIMARY KEY,
    date_key INTEGER NOT NULL,
    subdivision_key BIGINT NOT NULL,
    feeder_id VARCHAR NOT NULL,
    event_start_at TIMESTAMP NOT NULL,
    event_restored_at TIMESTAMP,
    docket_count BIGINT NOT NULL,
    event_duration_hours DECIMAL(12,4),
    sla_target_hours DECIMAL(8,2),
    is_sla_breach BOOLEAN,
    is_planned_shutdown BOOLEAN NOT NULL,
    grouping_rule_version VARCHAR NOT NULL
);

DELETE FROM fact_feeder_events;
WITH supply AS (
    SELECT f.*, lag(f.logged_at) OVER (
        PARTITION BY f.feeder_id, f.subdivision_key ORDER BY f.logged_at, f.docket_id
    ) AS previous_logged_at
    FROM fact_dockets AS f
    JOIN dim_category AS c ON c.category_key = f.category_key
    WHERE f.feeder_id IS NOT NULL AND trim(f.feeder_id) <> ''
      AND c.nature LIKE '%NO SUPPLY%'
), marked AS (
    SELECT *, CASE WHEN previous_logged_at IS NULL
                         OR logged_at > previous_logged_at + INTERVAL '30 minutes'
                   THEN 1 ELSE 0 END AS starts_cluster
    FROM supply
), clustered AS (
    SELECT *, sum(starts_cluster) OVER (
        PARTITION BY feeder_id, subdivision_key ORDER BY logged_at, docket_id
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) AS cluster_number
    FROM marked
), grouped AS (
    SELECT feeder_id, subdivision_key, min(logged_at) AS event_start_at,
           max(closed_at) AS event_restored_at, count(*) AS docket_count,
           min(date_key) AS date_key,
           CASE WHEN count(closed_at) = count(*) THEN
                cast(date_diff('microsecond', min(logged_at), max(closed_at)) / 3600000000.0 AS DECIMAL(12,4)) END AS event_duration_hours,
           min(sla_target_hours) AS sla_target_hours,
           bool_or(coalesce(is_sla_breach, FALSE)) AS is_sla_breach,
           bool_or(is_planned_shutdown) AS is_planned_shutdown,
           cluster_number
    FROM clustered
    GROUP BY feeder_id, subdivision_key, cluster_number
), identified AS (
    SELECT *, cast(md5(feeder_id || '|' || cast(subdivision_key AS VARCHAR) || '|' ||
                        cast(event_start_at AS VARCHAR) || '|rolling-30m-v1') AS UUID) AS outage_event_id
    FROM grouped
)
INSERT INTO fact_feeder_events
SELECT outage_event_id, date_key, subdivision_key, feeder_id, event_start_at,
       event_restored_at, docket_count, event_duration_hours, sla_target_hours,
       is_sla_breach, is_planned_shutdown, 'rolling-30m-v1'
FROM identified
ON CONFLICT (outage_event_id) DO UPDATE SET
    date_key = excluded.date_key,
    subdivision_key = excluded.subdivision_key,
    feeder_id = excluded.feeder_id,
    event_start_at = excluded.event_start_at,
    event_restored_at = excluded.event_restored_at,
    docket_count = excluded.docket_count,
    event_duration_hours = excluded.event_duration_hours,
    sla_target_hours = excluded.sla_target_hours,
    is_sla_breach = excluded.is_sla_breach,
    is_planned_shutdown = excluded.is_planned_shutdown,
    grouping_rule_version = excluded.grouping_rule_version;

UPDATE fact_dockets AS f
SET outage_event_id = e.outage_event_id
FROM fact_feeder_events AS e
JOIN dim_subdivision AS g ON g.subdivision_key = e.subdivision_key
WHERE f.feeder_id = e.feeder_id
  AND f.subdivision_key = e.subdivision_key
  AND f.logged_at >= e.event_start_at
  AND f.logged_at <= e.event_start_at + INTERVAL '30 minutes'
  AND EXISTS (
      SELECT 1 FROM dim_category AS c
      WHERE c.category_key = f.category_key AND c.nature LIKE '%NO SUPPLY%'
  );
