# Projected first-innings score: design

**Why:** a second, different model (predicting a number with an honest range) for analyst interviews. The app covers only the chase today.

**What:** at every ball of a first innings, a low, middle and high projected final score, shown on the match page.

**Goals:** beat a run-rate projection and a linear model on 2025–26 matches; about 80% of real totals inside the range; no future information in any input.

**Non-goals:** win chance in the first innings, player value over both innings. The chase model, player rankings and their published numbers do not change.

## Approaches
1. **Projected score with a range (chosen).** New skill, easy to read on a chart. Recent scoring inflation makes it hard.
2. **First-innings win chance** (the original Task 7). Reuses the classifier, but early balls say little about the winner. Can follow later.

## Design
- `first_innings_states` (dbt): one row per first-innings ball in `stg_matches`. Runs so far, balls left, wickets in hand, final total, and `recent_avg_total`: the average first-innings total in that competition over the previous 365 days, excluding the match day itself.
- `first_innings.py`: LightGBM quantile models (10%, 50%, 90%) predict the runs still to come. Added to runs so far, so a projection can never be below the current score.
- Inputs are chosen on 2024 matches with a model trained on matches before 2024. The 2025–26 test set is scored once, after that choice.
- Venue and season are left out: they hurt the chase model.
- If the model does not beat both baselines on the test set, it does not go in the app.

## Outcome
It beat the two baselines planned here. A review then showed the linear one was too weak: with interactions and the same scaling it ties the model. That stronger version is now the published baseline. The model is kept for its range, which held 79.5% of real totals.
