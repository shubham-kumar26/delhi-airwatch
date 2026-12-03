-- Finding 1: Daily pollution cycle (Diwali excluded)
-- Question: At what hours of the day is PM2.5 highest and lowest in each city?
-- Method: average PM2.5 by hour of day (Indian time) across all stations,
--         leaving out the Diwali period (7-10 Nov 2026) so festival spikes do not distort it.
select
    s.city,
    extract(hour from r.ts at time zone 'Asia/Kolkata')::int as hour_ist,
    round(avg(r.pm25)::numeric, 1)                            as avg_pm25,
    count(*)                                                  as readings
from readings r
join stations s using (station_id)
where r.pm25 is not null
  and (r.ts at time zone 'Asia/Kolkata')::date not between '2026-11-07' and '2026-11-10'
group by s.city, hour_ist
order by s.city, hour_ist;
