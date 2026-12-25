select *
from {{ ref('first_innings_states') }}
where balls_remaining not between 0 and 120
    or wickets_in_hand not between 0 and 10
    or runs_so_far > final_total
