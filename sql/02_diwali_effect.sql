-- Finding 2: The Diwali effect
-- Question: How much did PM2.5 rise during Diwali, and how fast did it come back down?
-- Method: average and peak PM2.5 per city in three windows (Indian dates):
--   Before = 31 Oct - 6 Nov 2026, Diwali = 7 - 10 Nov 2026, After = 11 - 17 Nov 2026.
with tagged as (
    select
        s.city,
        r.pm25,
        case
            when (r.ts at time zone 'Asia/Kolkata')::date between '2026-10-31' and '2026-11-06' then '1. Before'
            when (r.ts at time zone 'Asia/Kolkata')::date between '2026-11-07' and '2026-11-10' then '2. Diwali'
            when (r.ts at time zone 'Asia/Kolkata')::date between '2026-11-11' and '2026-11-17' then '3. After'
        end as period
    from readings r
    join stations s using (station_id)
    where r.pm25 is not null
)
select
    city,
    period,
    round(avg(pm25)::numeric, 1) as avg_pm25,
    round(max(pm25)::numeric, 0) as peak_pm25,
    count(*)                     as readings
from tagged
where period is not null
group by city, period
order by city, period;
