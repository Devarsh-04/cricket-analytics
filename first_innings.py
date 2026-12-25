import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler

from winprob import OUT_DIR, time_split

SITUATION = ["runs_so_far", "balls_remaining", "wickets_in_hand", "run_rate"]
LINEAR_FEATURES = ["runs_so_far", "balls_remaining", "wickets_in_hand"]
QUANTILES = {"low": 0.1, "mid": 0.5, "high": 0.9}
AFTER_OVERS = [6, 10, 15]


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    balls = 120 - df.balls_remaining
    return df.assign(
        run_rate=df.runs_so_far * 6 / balls.where(balls > 0),
        runs_to_come=df.final_total - df.runs_so_far,
    )


def load_states(db_path: Path) -> pd.DataFrame:
    with duckdb.connect(str(db_path), read_only=True) as con:
        df = con.sql("""SELECT * FROM first_innings_states WHERE recent_avg_total IS NOT NULL
                        ORDER BY match_id, over, ball_seq""").df()
    return add_features(df.assign(start_date=pd.to_datetime(df.start_date)))


def _total(df: pd.DataFrame, runs_to_come) -> np.ndarray:
    innings_over = (df.balls_remaining == 0) | (df.wickets_in_hand == 0)
    return df.runs_so_far.to_numpy() + np.where(innings_over, 0, np.clip(runs_to_come, 0, None))


def fit_model(train: pd.DataFrame, features: list[str] = SITUATION, scaled: bool = True) -> dict:
    """One model per quantile. Scaled models learn runs to come as a share of the recent average total,
    because trees cannot predict beyond the totals they were trained on."""
    y = train.runs_to_come / train.recent_avg_total if scaled else train.runs_to_come
    return {
        "scaled": scaled,
        "models": {
            name: LGBMRegressor(
                objective="quantile", alpha=q, n_estimators=300, learning_rate=0.05,
                min_child_samples=500, verbose=-1,
            ).fit(train[features], y)
            for name, q in QUANTILES.items()
        },
    }


def predict(model: dict, df: pd.DataFrame) -> pd.DataFrame:
    scale = df.recent_avg_total.to_numpy() if model["scaled"] else 1
    totals = [_total(df, m.predict(df[list(m.feature_name_)]) * scale) for m in model["models"].values()]
    return pd.DataFrame(np.sort(totals, axis=0).T, columns=list(QUANTILES), index=df.index)


def run_rate_projection(df: pd.DataFrame) -> np.ndarray:
    return _total(df, df.run_rate.fillna(df.recent_avg_total / 20) * df.balls_remaining / 6)


def linear_projection(train: pd.DataFrame, df: pd.DataFrame) -> np.ndarray:
    """Linear regression with squares and interactions, scaled by recent scoring like the main model."""
    model = make_pipeline(StandardScaler(), PolynomialFeatures(2, include_bias=False), LinearRegression())
    model.fit(train[LINEAR_FEATURES], train.runs_to_come / train.recent_avg_total)
    return _total(df, model.predict(df[LINEAR_FEATURES]) * df.recent_avg_total)


def score(df: pd.DataFrame, mid, low=None, high=None) -> dict:
    error = pd.Series(np.asarray(mid), index=df.index) - df.final_total
    result = {"mae": float(error.abs().mean()), "bias": float(error.mean())}
    for overs in AFTER_OVERS:
        at = df[df.balls_remaining == 120 - overs * 6].groupby("match_id").head(1).index
        result[f"mae_after_{overs}"] = float(error[at].abs().mean())
    if low is not None:
        result["in_range"] = float(((df.final_total >= low) & (df.final_total <= high)).mean())
        result["range_width"] = float((high - low).mean())
    return result | {"balls": len(df), "matches": int(df.match_id.nunique())}


def evaluate(train: pd.DataFrame, test: pd.DataFrame, model: dict) -> dict:
    p = predict(model, test)
    return {
        "run_rate": score(test, run_rate_projection(test)),
        "linear": score(test, linear_projection(train, test)),
        "model": score(test, p.mid, p.low, p.high),
    }


def validation(train: pd.DataFrame, cutoff: str = "2024-01-01") -> dict:
    fit_part, valid = time_split(train, cutoff)
    variants = {
        "situation only": fit_model(fit_part, scaled=False),
        "+ recent scoring as an input": fit_model(fit_part, SITUATION + ["recent_avg_total"], scaled=False),
    }
    result = evaluate(fit_part, valid, fit_model(fit_part))
    for name, m in variants.items():
        p = predict(m, valid)
        result[name] = score(valid, p.mid, p.low, p.high)
    return result


def main() -> None:
    states = load_states(Path("data/cricket.duckdb"))
    train, test = time_split(states)
    model = fit_model(train)
    p = predict(model, test)
    metrics = {
        "test": evaluate(train, test, model),
        "test_by_competition": {
            c: {"model": score(g, p.mid[g.index], p.low[g.index], p.high[g.index]),
                "linear": score(g, linear_projection(train, g))}
            for c, g in test.groupby("competition")
        },
        "validation_2024": validation(train),
    }
    (OUT_DIR / "projection_metrics.json").write_text(json.dumps(metrics, indent=2))
    projections = predict(model, states).round().astype("int16")
    pd.concat([states[["match_id", "over", "ball_seq"]], projections], axis=1).to_parquet(
        OUT_DIR / "projections.parquet", index=False)
    for part in ("validation_2024", "test"):
        print(part, pd.DataFrame(metrics[part]).T.round(3).to_string(), sep="\n")
    print(pd.DataFrame({(c, k): v for c, m in metrics["test_by_competition"].items() for k, v in m.items()}).T.round(3).to_string())


if __name__ == "__main__":
    main()
