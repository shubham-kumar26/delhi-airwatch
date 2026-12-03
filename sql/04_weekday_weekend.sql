-- Finding 4: Is the air worse on weekdays than on weekends?
-- Question: Do weekdays (office traffic, construction, industry) have higher PM2.5 than weekends in each city?
-- Method: average PM2.5 by city and day type (Indian time), last 60 days,
--         leaving out the Diwali period (7-10 Nov 2026) so festival spikes do not distort it.
--         Keeps only city and day-type groups with at least 1,000 readings.
select
    s.city,
    case when extract(isodow from r.ts at time zone 'Asia/Kolkata') in (6, 7)
         then 'Weekend' else 'Weekday' end                      as day_type,
    round(avg(r.pm25)::numeric, 1)                            as avg_pm25,
    count(*)                                                  as readings
from readings r
join stations s using (station_id)
where r.pm25 is not null
  and r.ts > now() - interval '60 days'
  and (r.ts at time zone 'Asia/Kolkata')::date not between '2026-11-07' and '2026-11-10'
group by s.city, day_type
having count(*) >= 1000
order by s.city, day_type;
