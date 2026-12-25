# T20 Chase Win Probability

[![tests](https://github.com/Devarsh-04/cricket-analytics/actions/workflows/tests.yml/badge.svg)](https://github.com/Devarsh-04/cricket-analytics/actions/workflows/tests.yml)

Ball-by-ball win probability for T20 chases (IPL, BBL and men's T20Is) built from 1.27M deliveries. It is a tested SQL pipeline feeding a calibrated model, with player value built on top.

**Live app:** [devarsh-cricket-winprob.streamlit.app](https://devarsh-cricket-winprob.streamlit.app) · **Findings:** [MEMO.md](MEMO.md)

If the app is asleep, click the wake button. It takes about a minute to start.

![Match page: win chance through a chase, with wickets and turning points](docs/match-page.jpg)

## Results

The win-chance model was trained on matches before 2025 and tested on 40,387 balls from the 358 matches in 2025 and 2026.

| | Brier ↓ | Log loss ↓ | AUC ↑ |
|---|---|---|---|
| Baseline (logistic regression) | 0.139 | 0.430 | 0.909 |
| **Model (LightGBM, monotone)** | **0.129** | **0.393** | **0.923** |

The win-chance model beats the baseline in every competition: IPL 0.148 vs 0.160, BBL 0.149 vs 0.156, T20I 0.104 vs 0.112.

A second model projects the first-innings total at every ball, with a likely range. On the same 358 test matches:

| Average miss (runs) | All balls | After 10 overs |
|---|---|---|
| Current run rate | 26.3 | 20.7 |
| Linear model with interactions | 16.7 | 16.8 |
| Projection model (LightGBM quantiles) | 16.8 | 16.9 |

LightGBM and a well-specified linear model tie on average miss. What the projection model adds is a range you can trust: built to hold the real total 80% of the time, it held it 79.5% of the time.

Headline findings (details in the [memo](MEMO.md)):
- Since 2023, IPL teams chase 200+ successfully 32% of the time, up from 15%. Even retrained through 2024, the model underrates 2025–26 chasers (IPL: 41% predicted vs 56% won), in line with the Impact Player rule and still-rising scores.
- Death-over balls swing a chase 1.6× more than earlier balls, but the middle overs carry the largest share of total swing (42%).
- Venue and season made the model *worse* on validation data. This is likely because the target already reflects them, and because venue is sparse enough to overfit.

## How it works

```
Cricsheet JSON ──ingest.py──▶ DuckDB raw tables
                                 │
                                dbt: stg_all_matches → stg_matches → stg_deliveries → chase_states,
                                 │   first_innings_states
                                 │   (25 data tests: unique balls, targets reconcile, full
                                 │    20-over chases, runs add up, no stale team names, …)
                                 ▼
                          winprob.py  ── baseline + LightGBM, time split, calibration
                                 │
                          first_innings.py  ── projected total with a range, two baselines
                                 │
                          player_value.py  ── win probability added per batter / bowler
                                 │
                          export_app.py  ── matches, both innings ball by ball, findings
                                 ▼
                     app/data/ ──▶ Streamlit app (Home · Matches · Teams · About)
```

- **Cleaning:** renamed teams (e.g. Royal Challengers Bangalore → Bengaluru) and grounds are merged via dbt seeds, so records don't split.
- **Scope:** T20 only. T20Is are limited to matches between ICC full members. DLS, tied, no-result and pre-shortened chases are excluded from both models, but team records count every match (won–lost–tied–no result).
- **No leakage:** the train/test split is by date, and every feature describes the match state *after* that ball using only earlier balls. The projection also uses average totals from earlier matches, never the same day.
- **Model:** a LightGBM model on runs needed, balls left, wickets in hand and required rate. Monotone constraints keep it consistent with cricket logic (more balls left can never lower win probability). Terminal states, such as the target reached or the side all out, are fixed at exactly 1 or 0.
- **Projected score:** LightGBM quantile models (10%, 50%, 90%) predict the runs still to come as a share of the competition's average first-innings total over the previous year. Trees can't predict beyond totals they were trained on, so this lets the projection keep up as scoring rises.
- **Player value:** each ball's change in win probability is credited to the batter (+) and the bowler (−). This is chase-only.

## Run it yourself

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 ingest.py                 # downloads Cricsheet data (~22 MB) into data/
cd dbt && dbt build && cd ..      # builds and tests the models
python3 winprob.py                # trains, evaluates, writes app/data/
python3 first_innings.py          # projected first-innings scores
python3 player_value.py
python3 export_app.py             # writes the app's match, ball and findings files
streamlit run app/streamlit_app.py
pytest                            # 63 tests
```

## Limits

- Win chance covers the second innings only. The first innings has a projected score, not a win chance.
- The projected score is no more accurate on average than a well-specified linear model. IPL projections for 2025–26 run about 4.5 runs too high.
- The win-chance model learns from cricket before 2025 and still underestimates 2025–26 chasers, most in the IPL and BBL. This is reported rather than tuned away (see the memo).
- Economy rates include byes and leg-byes. Run-outs of the non-striker are credited to the striker.

## Data

Match data comes from [Cricsheet](https://cricsheet.org) and is licensed under the [Open Data Commons Attribution License](https://opendatacommons.org/licenses/by/1-0/).
