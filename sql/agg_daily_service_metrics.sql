-- Holds additive daily docket volumes and end-of-day backlog. Grain: one row per date, subdivision, and category. Sources: fact_dockets. Key columns: date_key, subdivision_key, category_key.
CREATE TABLE IF NOT EXISTS daily_service_summary (
    date_key INTEGER NOT NULL,
    subdivision_key BIGINT NOT NULL,
    category_key BIGINT NOT NULL,
    dockets_opened BIGINT NOT NULL,
    dockets_closed BIGINT NOT NULL,
    open_backlog_eod BIGINT NOT NULL,
    built_at TIMESTAMP NOT NULL,
    PRIMARY KEY (date_key, subdivision_key, category_key)
);

DELETE FROM daily_service_summary;
INSERT INTO daily_service_summary
    (date_key, subdivision_key, category_key, dockets_opened,
     dockets_closed, open_backlog_eod, built_at)
WITH daily AS (
    SELECT date_key, subdivision_key, category_key, count(*) AS dockets_opened,
           count(*) FILTER (WHERE closed_at IS NOT NULL) AS dockets_closed
    FROM fact_dockets
    GROUP BY date_key, subdivision_key, category_key
), backlog AS (
    SELECT date_key, subdivision_key, category_key, dockets_opened, dockets_closed,
           sum(dockets_opened - dockets_closed) OVER (
               PARTITION BY subdivision_key, category_key ORDER BY date_key
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS open_backlog_eod
    FROM daily
)
SELECT date_key, subdivision_key, category_key, dockets_opened, dockets_closed,
       open_backlog_eod, current_timestamp
FROM backlog
ON CONFLICT (date_key, subdivision_key, category_key) DO UPDATE SET
    dockets_opened = excluded.dockets_opened,
    dockets_closed = excluded.dockets_closed,
    open_backlog_eod = excluded.open_backlog_eod,
    built_at = excluded.built_at;
