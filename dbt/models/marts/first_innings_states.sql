with totals as (
    select
        m.match_id,
        m.competition,
        m.start_date,
        sum(d.runs_total) + max(d.penalty_runs) as final_total
    from {{ ref('stg_deliveries') }} d
    join {{ ref('stg_matches') }} m using (match_id)
    where d.innings = 1
    group by all
),

recent as (
    select
        *,
        coalesce(
            avg(final_total) over (
                partition by competition order by start_date
                range between interval 365 days preceding and interval 1 day preceding
            ),
            avg(final_total) over (
                order by start_date
                range between interval 365 days preceding and interval 1 day preceding
            )
        ) as recent_avg_total
    from totals
)

select
    match_id,
    r.competition,
    r.start_date,
    d.over,
    d.ball_seq,
    sum(d.runs_total) over w as runs_so_far,
    120 - sum(d.is_legal::int) over w as balls_remaining,
    10 - sum(d.is_wicket::int) over w as wickets_in_hand,
    r.recent_avg_total,
    r.final_total
from {{ ref('stg_deliveries') }} d
join recent r using (match_id)
where d.innings = 1
window w as (
    partition by d.match_id
    order by d.over, d.ball_seq
    rows between unbounded preceding and current row
)
