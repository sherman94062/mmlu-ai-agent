{{ config(materialized='table') }}

-- Time spine for MetricFlow semantic layer
-- MMLU is a static benchmark, so we use a minimal time spine

with dates as (
    select generate_series(
        '2024-01-01'::date,
        '2024-12-31'::date,
        interval '1 day'
    )::date as date_day
)

select date_day
from dates
