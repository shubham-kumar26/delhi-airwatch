-- Finding 5: Why do different AQI apps show different numbers for the same city?
-- Question: How far apart are the hourly readings and the 24-hour averages that official AQI uses?
-- Method: for each city over the last 7 days, compare the average of hourly PM2.5, the highest single
--         hour, and the share of hours above 250 ug/m3 (the range where the scales diverge most).
--         Official CPCB AQI uses 24-hour averages capped at 500; apps using the US scale use hourly values.
select
    s.city,
    round(avg(r.pm25)::numeric, 1)                                     as avg_hourly_pm25,
    round(max(r.pm25)::numeric, 1)                                     as highest_hour_pm25,
    round(100.0 * avg((r.pm25 > 250)::int)::numeric, 1)               as pct_hours_above_250,
    count(*)                                                           as readings
from readings r
join stations s using (station_id)
where r.pm25 is not null
  and r.ts > now() - interval '7 days'
group by s.city
order by avg_hourly_pm25 desc;
