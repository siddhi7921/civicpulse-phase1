-- Holds the calendar attributes for dates on which dockets were logged. Grain: one row per calendar date. Sources: raw_dockets_stage. Key columns: date_key, full_date.

CREATE TABLE IF NOT EXISTS dim_calendar (
    date_key INTEGER PRIMARY KEY,
    full_date DATE NOT NULL UNIQUE,
    year SMALLINT NOT NULL,
    month SMALLINT NOT NULL,
    week_ending DATE NOT NULL
);

DELETE FROM dim_calendar;

INSERT INTO dim_calendar (
    date_key,
    full_date,
    year,
    month,
    week_ending
)
SELECT DISTINCT
    CAST(strftime(logged_at, '%Y%m%d') AS INTEGER),
    CAST(logged_at AS DATE),
    year(logged_at),
    month(logged_at),
    CAST(logged_at AS DATE)
        + CAST(((7 - isodow(logged_at)) % 7) AS INTEGER)
FROM raw_dockets_stage
ON CONFLICT (date_key) DO UPDATE SET
    full_date = excluded.full_date,
    year = excluded.year,
    month = excluded.month,
    week_ending = excluded.week_ending;
