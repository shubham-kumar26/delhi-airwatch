-- Week 3: Signup funnel by source
-- Question: Of people who sign up for alerts, how many confirm, get a welcome email, and receive an alert?
-- Source is taken from the signup event detail (e.g. "... | src=whatsapp"); no source = 'direct'.
-- Counts unique subscribers. Test accounts are excluded.
with signups as (
    select e.subscriber_id,
           coalesce(substring(e.detail from 'src=([a-z0-9_-]+)'), 'direct') as source,
           e.created_at as signed_up_at
    from events e
    join subscribers s on s.subscriber_id = e.subscriber_id
    where e.event_type = 'signup'
      and s.is_test is not true
),
steps as (
    select
        g.source,
        g.subscriber_id,
        exists (select 1 from events x where x.subscriber_id = g.subscriber_id and x.event_type = 'confirmation_sent') as confirmation_sent,
        exists (select 1 from events x where x.subscriber_id = g.subscriber_id and x.event_type = 'confirmed')          as confirmed,
        exists (select 1 from events x where x.subscriber_id = g.subscriber_id and x.event_type = 'welcome_sent')      as welcomed,
        exists (select 1 from events x where x.subscriber_id = g.subscriber_id and x.event_type = 'alert_sent')        as got_alert
    from signups g
)
select
    source,
    count(*)                                                    as signups,
    round(100.0 * avg(confirmed::int), 1)                       as pct_confirmed,
    round(100.0 * avg(welcomed::int), 1)                        as pct_welcomed,
    round(100.0 * avg(got_alert::int), 1)                       as pct_got_alert
from steps
group by source
having count(*) >= 10
order by signups desc;
