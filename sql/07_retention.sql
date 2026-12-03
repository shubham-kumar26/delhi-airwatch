-- Week 3: Weekly retention of confirmed subscribers
-- Question: Of subscribers who confirmed in a given week, how many are still active
--           and still receiving messages 7 and 30 days later?
-- Active = subscribers.active is true and they have not unsubscribed.
-- Test accounts are excluded.
with confirmed as (
    select e.subscriber_id, date_trunc('week', e.created_at) as cohort_week, e.created_at as confirmed_at
    from events e
    join subscribers s on s.subscriber_id = e.subscriber_id
    where e.event_type = 'confirmed'
      and s.is_test is not true
),
first_per_sub as (
    select subscriber_id, cohort_week, min(confirmed_at) as confirmed_at
    from confirmed
    group by subscriber_id, cohort_week
),
msg as (
    select subscriber_id, created_at
    from events
    where event_type in ('alert_sent', 'digest_sent')
),
flags as (
    select
        f.cohort_week,
        f.subscriber_id,
        exists (select 1 from msg m where m.subscriber_id = f.subscriber_id
                  and m.created_at between f.confirmed_at + interval '7 days' and f.confirmed_at + interval '14 days') as msg_week_2,
        exists (select 1 from msg m where m.subscriber_id = f.subscriber_id
                  and m.created_at >= f.confirmed_at + interval '30 days') as msg_after_30,
        exists (select 1 from events u where u.subscriber_id = f.subscriber_id and u.event_type = 'unsubscribe') as unsubscribed
    from first_per_sub f
)
select
    cohort_week::date                                              as cohort_week,
    count(*)                                                       as confirmed,
    round(100.0 * avg((not unsubscribed)::int), 1)                 as pct_still_subscribed,
    round(100.0 * avg(msg_week_2::int), 1)                         as pct_received_in_week_2,
    round(100.0 * avg(msg_after_30::int), 1)                       as pct_received_after_30_days
from flags
group by cohort_week
order by cohort_week;
