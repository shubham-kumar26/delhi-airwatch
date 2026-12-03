-- Finding 3: How different is the air inside the same city?
-- Question: Within one city, how much cleaner is the cleanest station than the dirtiest one?
-- Method: average PM2.5 per station over the last 14 days (Diwali is outside this window),
--         keeping only stations with at least 100 hourly readings so the averages are reliable.
select
    s.city,
    s.name                        as station,
    round(avg(r.pm25)::numeric, 1) as avg_pm25,
    count(*)                      as readings
from readings r
join stations s using (station_id)
where r.pm25 is not null
  and r.ts > now() - interval '14 days'
group by s.city, s.name
having count(*) >= 100
order by s.city, avg_pm25 desc;
