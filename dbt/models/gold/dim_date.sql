SELECT
    TO_CHAR(d, 'YYYYMMDD')::integer AS date_key,
    d::date AS full_date,
    EXTRACT(YEAR FROM d)::integer AS year,
    EXTRACT(QUARTER FROM d)::integer AS quarter,
    EXTRACT(MONTH FROM d)::integer AS month,
    TRIM(TO_CHAR(d, 'Month')) AS month_name,
    EXTRACT(WEEK FROM d)::integer AS week_of_year,
    EXTRACT(ISODOW FROM d)::integer AS day_of_week,
    TRIM(TO_CHAR(d, 'Day')) AS day_name,
    (EXTRACT(ISODOW FROM d) IN (6, 7)) AS is_weekend
FROM generate_series('2024-01-01'::date, '2028-12-31'::date, interval '1 day') AS d
