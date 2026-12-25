from functools import lru_cache

import numpy as np
import pandas as pd

from first_innings import SITUATION, add_features, fit_model, predict, run_rate_projection, score


@lru_cache
def _synthetic():
    rng = np.random.default_rng(0)
    rows = []
    for i in range(150):
        recent = float(rng.integers(150, 180))
        final = int(recent + rng.normal(0, 25))
        for ball in range(1, 121, 5):
            rows.append({
                "match_id": f"m{i}",
                "runs_so_far": int(final * ball / 120),
                "balls_remaining": 120 - ball,
                "wickets_in_hand": 10 - ball // 20,
                "recent_avg_total": recent,
                "final_total": final,
            })
    return add_features(pd.DataFrame(rows))


@lru_cache
def fitted_model():
    return fit_model(_synthetic())


def test_projection_is_ordered_and_never_below_score():
    df = _synthetic()
    p = predict(fitted_model(), df)
    assert (p.low <= p.mid).all() and (p.mid <= p.high).all()
    assert (p.low >= df.runs_so_far).all()


def test_finished_innings_projects_actual_score():
    df = _synthetic().head(2).assign(balls_remaining=[0, 30], wickets_in_hand=[4, 0], runs_so_far=[170, 99])
    p = predict(fitted_model(), df)
    assert p.low.tolist() == p.mid.tolist() == p.high.tolist() == [170, 99]


def test_projection_follows_recent_scoring():
    df = _synthetic().query("balls_remaining == 59")
    higher = predict(fitted_model(), df.assign(recent_avg_total=df.recent_avg_total * 1.2))
    assert (higher.mid > predict(fitted_model(), df).mid).all()


def test_final_total_is_not_an_input():
    assert not {"final_total", "runs_to_come"} & set(SITUATION)
    df = _synthetic().head(20)
    pd.testing.assert_frame_equal(predict(fitted_model(), df), predict(fitted_model(), df.assign(final_total=0)))


def test_run_rate_before_first_legal_ball():
    df = add_features(pd.DataFrame({"runs_so_far": [1], "balls_remaining": [120], "wickets_in_hand": [10],
                                    "recent_avg_total": [160.0], "final_total": [150]}))
    assert run_rate_projection(df).tolist() == [161.0]


def test_score_counts_totals_inside_range():
    df = pd.DataFrame({"match_id": ["a", "b"], "final_total": [150, 200], "balls_remaining": [84, 84]})
    s = score(df, [160, 180], pd.Series([140, 160]), pd.Series([170, 190]))
    assert s["mae"] == s["mae_after_6"] == 15
    assert s["in_range"] == 0.5
