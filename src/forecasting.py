"""Monthly sales forecasting: baselines vs Linear Regression vs Random Forest.

Run from the project root (after `python -m src.data_cleaning`):
    python -m src.forecasting
    python -m src.forecasting --horizon 6 --test-months 12

Key design decisions (all explained in outputs/predictions/forecast_summary.md)
* Transaction data is first aggregated to ONE sales total per month.
* The split is CHRONOLOGICAL: the last `test_months` months are the test set. Nothing is shuffled.
* Features use only PAST months (lags 1, 2, 3, 12 and rolling means built with shift(1)),
  so a month's own sales never leak into its features.
* Sales grew strongly from 2011 to 2014. Tree models cannot predict values above the range
  they were trained on, so the models predict a RATIO: sales / (average of the previous 12 months).
  The ratio is multiplied back by the recent average to give USD, which lets the model follow growth.
* Test predictions are "one step ahead" (each month is predicted from the real previous months).
  FUTURE forecasts are recursive: month 2 uses the forecast for month 1, and so on, so errors build up.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt                      # noqa: E402
import numpy as np                                   # noqa: E402
import pandas as pd                                  # noqa: E402
from matplotlib.ticker import FuncFormatter          # noqa: E402
from sklearn.ensemble import RandomForestRegressor   # noqa: E402
from sklearn.linear_model import LinearRegression    # noqa: E402
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score  # noqa: E402

from src import config                               # noqa: E402
from src.data_cleaning import load_clean_data        # noqa: E402
from src.eda import money, save_fig                  # noqa: E402

FEATURE_COLUMNS = ["lag_1_ratio", "lag_2_ratio", "lag_3_ratio", "lag_12_ratio",
                   "rolling_3_ratio", "month_sin", "month_cos"]
MIN_MONTHS = 36            # 12 months of lag history + at least 12 training rows + 12 test months
DEFAULT_TEST_MONTHS = 12
DEFAULT_HORIZON = 6
RF_PARAMS = {"n_estimators": 500, "min_samples_leaf": 2, "random_state": config.RANDOM_SEED, "n_jobs": 1}
MODEL_LABELS = {
    "naive_last_month": "Naive baseline (last month)",
    "seasonal_naive": "Seasonal naive baseline (same month last year)",
    "linear_regression": "Linear Regression",
    "random_forest": "Random Forest (main model)",
}
BASELINES = ["naive_last_month", "seasonal_naive"]
BLUE, RED, GREEN, ORANGE, GREY = "#2a6f97", "#e63946", "#2a9d8f", "#f4a261", "#9aa5b1"


class InsufficientHistoryError(ValueError):
    """Raised when there are too few months of history for a trustworthy forecast."""


# ------------------------------------------------------------ data prep
def monthly_series(df: pd.DataFrame) -> tuple[pd.Series, list[str]]:
    """Total sales per month (month-start index). Returns (series, notes about what was adjusted)."""
    missing = [c for c in ("order_date", "order_month", "sales") if c not in df.columns]
    if missing:
        raise ValueError(f"Cleaned data is missing columns {missing}. Re-run: python -m src.data_cleaning")
    if df.empty:
        raise ValueError("Cleaned data has no rows.")
    notes: list[str] = []
    data = df
    last_date = data["order_date"].max()
    month_end = last_date + pd.offsets.MonthEnd(0)
    if (month_end - last_date).days > 5:                      # last month looks only partly recorded
        partial = last_date.to_period("M").to_timestamp()
        data = data[data["order_month"] < partial]
        notes.append(f"Last month ({partial:%B %Y}) ends on {last_date:%d %b}, so it looks incomplete and was excluded.")
    series = data.groupby("order_month")["sales"].sum().sort_index().astype(float)
    full = series.asfreq("MS")
    gaps = int(full.isna().sum())
    if gaps:
        notes.append(f"{gaps} month(s) had no sales records and were set to 0.")
    series = full.fillna(0.0)
    series.name = "sales"
    return series, notes


def build_feature_table(series: pd.Series) -> pd.DataFrame:
    """One row per month with features that use ONLY earlier months (no leakage).

    base = average of the previous 12 months. All features and the target are divided by it.
    """
    s = series.astype(float)
    base = s.shift(1).rolling(12).mean()
    table = pd.DataFrame({"sales": s, "base": base})
    for k in (1, 2, 3, 12):
        table[f"lag_{k}_ratio"] = s.shift(k) / base
    table["rolling_3_ratio"] = s.shift(1).rolling(3).mean() / base
    table["month_sin"] = np.sin(2 * np.pi * s.index.month / 12)
    table["month_cos"] = np.cos(2 * np.pi * s.index.month / 12)
    table["target_ratio"] = s / base
    return table.replace([np.inf, -np.inf], np.nan).dropna()


def next_month_features(history: pd.Series) -> pd.DataFrame:
    """Features for the month AFTER the last month in `history` (used for future forecasts)."""
    if len(history) < 12:
        raise InsufficientHistoryError("At least 12 months of history are needed to build features.")
    values = history.to_numpy(dtype=float)
    base = values[-12:].mean()
    if base <= 0:
        raise InsufficientHistoryError("The previous 12 months have no sales, so a ratio cannot be built.")
    month = history.index[-1] + pd.offsets.MonthBegin(1)
    row = {
        "lag_1_ratio": values[-1] / base, "lag_2_ratio": values[-2] / base, "lag_3_ratio": values[-3] / base,
        "lag_12_ratio": values[-12] / base, "rolling_3_ratio": values[-3:].mean() / base,
        "month_sin": np.sin(2 * np.pi * month.month / 12), "month_cos": np.cos(2 * np.pi * month.month / 12),
        "base": base,
    }
    return pd.DataFrame([row], index=[month])


def chronological_split(table: pd.DataFrame, test_months: int = DEFAULT_TEST_MONTHS) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Last `test_months` rows = test set, everything earlier = training. No shuffling."""
    if test_months < 1 or len(table) <= test_months:
        raise InsufficientHistoryError("Not enough rows to hold out a test period.")
    train, test = table.iloc[:-test_months], table.iloc[-test_months:]
    assert train.index.max() < test.index.min()
    return train, test


def check_history(series: pd.Series, test_months: int) -> None:
    needed = max(MIN_MONTHS, 12 + 12 + test_months)
    if len(series) < needed:
        raise InsufficientHistoryError(
            f"Only {len(series)} months of data; at least {needed} are needed (12 months for lag features, "
            f"12 training rows and {test_months} test months). Use a longer history or the simple baselines only.")


# --------------------------------------------------------------- models
def make_models() -> dict:
    return {"linear_regression": LinearRegression(), "random_forest": RandomForestRegressor(**RF_PARAMS)}


def predict_usd(model, rows: pd.DataFrame) -> np.ndarray:
    """Predict the ratio, convert back to USD with `base`, never below zero."""
    return np.clip(model.predict(rows[FEATURE_COLUMNS]) * rows["base"].to_numpy(), 0, None)


def regression_metrics(actual, predicted) -> dict:
    """MAE, RMSE, R2 and MAPE. MAPE skips months where actual sales are (almost) zero."""
    a, p = np.asarray(actual, dtype=float), np.asarray(predicted, dtype=float)
    mask = np.abs(a) > 1e-9
    mape = float(np.mean(np.abs((a[mask] - p[mask]) / a[mask])) * 100) if mask.any() else float("nan")
    return {"MAE": float(mean_absolute_error(a, p)), "RMSE": float(np.sqrt(mean_squared_error(a, p))),
            "R2": float(r2_score(a, p)) if len(a) > 1 else float("nan"), "MAPE_pct": mape}


def evaluate_on_test(series: pd.Series, train: pd.DataFrame, test: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Fit on training months, predict the test months. Returns (predictions, metrics, fitted models)."""
    models = make_models()
    for model in models.values():
        model.fit(train[FEATURE_COLUMNS], train["target_ratio"])
    preds = pd.DataFrame({"month": test.index, "actual_sales": test["sales"].to_numpy()})
    preds["naive_last_month"] = series.shift(1).loc[test.index].to_numpy()
    preds["seasonal_naive"] = series.shift(12).loc[test.index].to_numpy()
    for name, model in models.items():
        preds[name] = predict_usd(model, test)
    rows = []
    for key, label in MODEL_LABELS.items():
        m = regression_metrics(preds["actual_sales"], preds[key])
        rows.append({"model": label, "type": "Baseline" if key in BASELINES else "Machine learning", **m})
    metrics = pd.DataFrame(rows)
    seasonal_rmse = metrics.loc[metrics["model"] == MODEL_LABELS["seasonal_naive"], "RMSE"].iloc[0]
    metrics["rmse_improvement_vs_seasonal_naive_pct"] = (100 * (seasonal_rmse - metrics["RMSE"]) / seasonal_rmse)
    metrics["n_test_months"] = len(test)
    metrics = metrics.sort_values("RMSE").reset_index(drop=True)
    for col in ("MAE", "RMSE", "MAPE_pct", "rmse_improvement_vs_seasonal_naive_pct"):
        metrics[col] = metrics[col].round(2)
    metrics["R2"] = metrics["R2"].round(3)
    return preds, metrics, models


def forecast_future(model, series: pd.Series, horizon: int) -> pd.DataFrame:
    """Recursive forecast: each new month is predicted from earlier months, INCLUDING earlier forecasts.

    No actual future sales are used (there are none). Errors can accumulate with the horizon.
    """
    history = series.astype(float).copy()
    out = []
    for step in range(1, horizon + 1):
        row = next_month_features(history)
        pred = float(predict_usd(model, row)[0])
        history.loc[row.index[0]] = pred
        out.append({"month": row.index[0], "forecast_step": step, "forecast_sales": pred})
    return pd.DataFrame(out)


def horizon_backtest(series: pd.Series, table: pd.DataFrame, test_months: int,
                     horizon: int = DEFAULT_HORIZON) -> pd.DataFrame:
    """Backtest the RECURSIVE multi-month forecast, the way the future forecast is really produced.

    For every origin inside the test period: train only on months before the origin, forecast
    `horizon` months ahead recursively, then compare with what actually happened.
    """
    test_index = table.index[-test_months:]
    rows = []
    for pos, origin in enumerate(test_index):
        if pos + horizon > len(test_index):
            break                                              # the forecast would run past the known data
        train_rows = table.loc[table.index < origin]
        model = make_models()["random_forest"].fit(train_rows[FEATURE_COLUMNS], train_rows["target_ratio"])
        history = series.loc[series.index < origin]            # only months before the origin are visible
        forecast = forecast_future(model, history, horizon)
        for _, r in forecast.iterrows():
            month = r["month"]
            rows.append({"last_known_month": history.index[-1], "forecast_step": int(r["forecast_step"]),
                         "month": month, "actual_sales": float(series.loc[month]),
                         "forecast_sales": float(r["forecast_sales"]),
                         "seasonal_naive": float(series.shift(12).loc[month])})
    return pd.DataFrame(rows)


def error_by_horizon(backtest: pd.DataFrame) -> pd.DataFrame:
    """Average error of the recursive forecast for 1, 2, ... months ahead."""
    if backtest.empty:
        return pd.DataFrame(columns=["forecast_step", "n_forecasts", "rf_mae", "rf_rmse", "rf_mape_pct",
                                     "seasonal_naive_mape_pct"])
    rows = []
    for step, g in backtest.groupby("forecast_step"):
        rf = regression_metrics(g["actual_sales"], g["forecast_sales"])
        sn = regression_metrics(g["actual_sales"], g["seasonal_naive"])
        rows.append({"forecast_step": step, "n_forecasts": len(g), "rf_mae": round(rf["MAE"], 2),
                     "rf_rmse": round(rf["RMSE"], 2), "rf_mape_pct": round(rf["MAPE_pct"], 2),
                     "seasonal_naive_mape_pct": round(sn["MAPE_pct"], 2)})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------- charts
def _style(ax, title: str) -> None:
    ax.yaxis.set_major_formatter(FuncFormatter(money))
    ax.set_title(title, fontsize=13, fontweight="bold")
    ax.set_xlabel("Month")
    ax.set_ylabel("Sales (USD)")


def chart_actual_vs_predicted(series, preds, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(11, 5.5))
    ax.plot(series.index, series.values, color=GREY, lw=1.5, label="Actual (history)")
    ax.plot(preds["month"], preds["actual_sales"], color=BLUE, marker="o", lw=2, label="Actual (test period)")
    ax.plot(preds["month"], preds["random_forest"], color=RED, marker="s", ls="--", lw=2, label="Random Forest (test prediction)")
    ax.plot(preds["month"], preds["linear_regression"], color=GREEN, ls=":", lw=2, label="Linear Regression (test prediction)")
    ax.plot(preds["month"], preds["seasonal_naive"], color=ORANGE, ls="-.", lw=1.5, label="Seasonal naive baseline")
    ax.axvspan(preds["month"].min(), preds["month"].max(), color=BLUE, alpha=0.07)
    _style(ax, "Test period: actual vs predicted monthly sales")
    ax.legend(loc="upper left", fontsize=9)
    return save_fig(fig, path)


def chart_forecast(series, future, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(11, 5.5))
    ax.plot(series.index, series.values, color=BLUE, marker="o", ms=3, lw=1.8, label="Actual sales")
    x = [series.index[-1]] + list(future["month"])
    y = [series.iloc[-1]] + list(future["forecast_sales"])
    ax.plot(x, y, color=RED, marker="o", ls="--", lw=2, label="Forecast (not actual data)")
    ax.fill_between(future["month"], future["rough_lower"], future["rough_upper"], color=RED, alpha=0.15,
                    label="Rough range (±1.96 × test RMSE)")
    ax.axvline(future["month"].min(), color="black", lw=0.8, ls=":")
    _style(ax, "Future monthly sales forecast")
    ax.legend(loc="upper left", fontsize=9)
    return save_fig(fig, path)


def chart_importance(importance: pd.DataFrame, path: Path) -> Path:
    d = importance.sort_values("importance")
    fig, ax = plt.subplots(figsize=(8, 4.8))
    bars = ax.barh(d["feature"], d["importance"], color=BLUE)
    ax.bar_label(bars, labels=[f"{v:.2f}" for v in d["importance"]], padding=3, fontsize=9)
    ax.margins(x=0.12)
    ax.grid(axis="y", visible=False)
    ax.set_title("Random Forest feature importance", fontsize=13, fontweight="bold")
    ax.set_xlabel("Importance (share of total; higher = used more by the model)")
    return save_fig(fig, path)


# ---------------------------------------------------------------- summary
def _horizon_section(by_horizon: pd.DataFrame | None, horizon: int) -> list[str]:
    """Text for the recursive backtest (empty list when it could not be run)."""
    if by_horizon is None or by_horizon.empty:
        return ["## Accuracy of multi-month forecasts", "",
                "The recursive backtest could not be run because the test period is shorter than the horizon.", ""]
    first, last = by_horizon.iloc[0], by_horizon.iloc[-1]
    trend = ("The error grows as the forecast looks further ahead, so trust the early months most."
             if last["rf_mape_pct"] > first["rf_mape_pct"] * 1.1 else
             "The error did not grow noticeably with the horizon in this backtest.")
    return [
        "## Accuracy of multi-month forecasts (recursive backtest)", "",
        f"The test table above is one month ahead. To check the {horizon}-month recursive forecast itself, the model was "
        "re-trained at several start points inside the test period (using only earlier months) and forecast "
        f"{horizon} months ahead each time.", "",
        "| Months ahead | Forecasts checked | Random Forest MAE | Random Forest MAPE % | Seasonal naive MAPE % |",
        "|---|---|---|---|---|",
        *[f"| {int(r['forecast_step'])} | {int(r['n_forecasts'])} | {r['rf_mae']:,.0f} | {r['rf_mape_pct']:.1f} | "
          f"{r['seasonal_naive_mape_pct']:.1f} |" for _, r in by_horizon.iterrows()], "",
        f"{trend} Each row averages only a handful of forecasts, so it is indicative, not precise.", ""]


def build_summary(series, notes, train, test, metrics, horizon, future, by_horizon=None) -> str:
    rf_label, sn_label, nv_label = (MODEL_LABELS[k] for k in ("random_forest", "seasonal_naive", "naive_last_month"))
    m = metrics.set_index("model")
    rf, sn, nv = m.loc[rf_label], m.loc[sn_label], m.loc[nv_label]
    best = metrics.iloc[0]["model"]
    best_baseline_rmse = min(sn["RMSE"], nv["RMSE"])
    gain = 100 * (best_baseline_rmse - rf["RMSE"]) / best_baseline_rmse
    if gain >= 10:
        verdict = (f"The Random Forest clearly beat both baselines on RMSE ({rf['RMSE']:,.0f} vs {sn['RMSE']:,.0f} for the "
                   f"seasonal naive and {nv['RMSE']:,.0f} for the last-month naive), a {gain:.0f}% improvement over the better baseline.")
    elif gain > 0:
        verdict = (f"The Random Forest beat both baselines on RMSE, but only marginally ({rf['RMSE']:,.0f} vs "
                   f"{best_baseline_rmse:,.0f} for the better baseline, {gain:.1f}% better). With only {len(test)} test months "
                   "this small difference could be due to chance.")
    else:
        verdict = (f"The Random Forest did NOT beat the best baseline on RMSE ({rf['RMSE']:,.0f} vs "
                   f"{best_baseline_rmse:,.0f}). Treat its forecast with extra caution; a simpler method is as good.")
    rank = f"The lowest RMSE on the test months belongs to: **{best}**."
    yoy = series.groupby(series.index.year).sum()
    lines = [
        "# Sales Forecasting - Summary", "",
        f"*Generated automatically. History: {len(series)} months ({series.index.min():%b %Y} to {series.index.max():%b %Y}), "
        f"total monthly sales in USD.*", "",
        "## Setup", "",
        f"- Training months: {train.index.min():%b %Y} to {train.index.max():%b %Y} ({len(train)} rows). "
        f"The first 12 months are used only to build lag features.",
        f"- Test months (never used for training): {test.index.min():%b %Y} to {test.index.max():%b %Y} ({len(test)} rows).",
        "- Split is chronological (no shuffling). Features use only earlier months, so there is no data leakage.",
        "- Models predict sales divided by the previous 12-month average, then convert back to USD. This lets "
        "tree models follow a growing business.",
        *[f"- Note: {n}" for n in notes], "",
        "## Test-period results", "",
        "| Model | MAE | RMSE | R2 | MAPE % | RMSE vs seasonal naive % |", "|---|---|---|---|---|---|",
        *[f"| {r['model']} | {r['MAE']:,.0f} | {r['RMSE']:,.0f} | {r['R2']:.3f} | {r['MAPE_pct']:.1f} | "
          f"{r['rmse_improvement_vs_seasonal_naive_pct']:+.1f} |" for _, r in metrics.iterrows()], "",
        verdict, "", rank, "",
        "A positive R2 means the model explains more variation than simply predicting the test-period average; "
        "with only 12 test months these numbers are noisy.", "",
        "## Test predictions versus future forecasts", "",
        "- **Test-period predictions** compare the model with sales that really happened. They measure accuracy and "
        "each month is predicted from the real previous months.",
        f"- **Future forecasts** ({horizon} months after {series.index.max():%b %Y}) have no actual values to compare with. "
        "They are recursive: later months use earlier forecasts as inputs, so uncertainty grows with each step.",
        "- The rough range is the forecast plus or minus 1.96 times the Random Forest test RMSE. It is a simple "
        "guide, not a statistical guarantee.", "",
        *_horizon_section(by_horizon, horizon),
        "## Future forecast (Random Forest)", "",
        "| Month | Forecast sales | Rough lower | Rough upper |", "|---|---|---|---|",
        *[f"| {r['month']:%b %Y} | {r['forecast_sales']:,.0f} | {r['rough_lower']:,.0f} | {r['rough_upper']:,.0f} |"
          for _, r in future.iterrows()], "",
        "## Limitations", "",
        f"- Only {len(series)} months of history ({len(train)} training rows): small for machine learning. Results may change a lot with new data.",
        f"- Yearly sales in the data: " + "; ".join(f"{y}: ${v:,.0f}" for y, v in yoy.items()) + ". Strong growth makes the future harder to predict.",
        "- The model sees only past sales and the calendar month: no prices, promotions, holidays or economy.",
        "- Forecast errors accumulate over the horizon; use the first months with more confidence.",
        "- No hyper-parameter tuning was done; fixed settings are used to keep the project simple and reproducible.", ""]
    return "\n".join(lines)


# -------------------------------------------------------------------- run
def run_forecasting(df: pd.DataFrame | None = None, output_dir: Path = config.PREDICTIONS_DIR,
                    horizon: int = DEFAULT_HORIZON, test_months: int = DEFAULT_TEST_MONTHS) -> dict:
    if df is None:
        df = load_clean_data()
    series, notes = monthly_series(df)
    check_history(series, test_months)

    table = build_feature_table(series)
    train, test = chronological_split(table, test_months)
    preds, metrics, models = evaluate_on_test(series, train, test)

    # Final model for the future: refit the main model on ALL usable months
    final_rf = make_models()["random_forest"].fit(table[FEATURE_COLUMNS], table["target_ratio"])
    future = forecast_future(final_rf, series, horizon)
    rf_rmse = float(metrics.loc[metrics["model"] == MODEL_LABELS["random_forest"], "RMSE"].iloc[0])
    future["rough_lower"] = (future["forecast_sales"] - 1.96 * rf_rmse).clip(lower=0)
    future["rough_upper"] = future["forecast_sales"] + 1.96 * rf_rmse
    future["model"] = "Random Forest"
    future["record_type"] = "Future forecast (not actual data)"
    for col in ("forecast_sales", "rough_lower", "rough_upper"):
        future[col] = future[col].round(2)

    backtest = horizon_backtest(series, table, test_months, horizon)
    by_horizon = error_by_horizon(backtest)

    importance = pd.DataFrame({"feature": FEATURE_COLUMNS, "importance": models["random_forest"].feature_importances_})
    importance = importance.sort_values("importance", ascending=False).round(4).reset_index(drop=True)

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    history = pd.DataFrame({"month": series.index, "sales": series.round(2).values})
    test_out = preds.copy()
    for col in test_out.columns[1:]:
        test_out[col] = test_out[col].round(2)
    combined = pd.concat([
        pd.DataFrame({"month": series.index, "record_type": "Actual", "sales": series.round(2).values,
                      "rough_lower": np.nan, "rough_upper": np.nan, "model": ""}),
        pd.DataFrame({"month": preds["month"], "record_type": "Test prediction", "sales": preds["random_forest"].round(2),
                      "rough_lower": np.nan, "rough_upper": np.nan, "model": "Random Forest"}),
        pd.DataFrame({"month": future["month"], "record_type": "Future forecast", "sales": future["forecast_sales"],
                      "rough_lower": future["rough_lower"], "rough_upper": future["rough_upper"], "model": "Random Forest"}),
    ], ignore_index=True)

    files = {
        "history": out / "monthly_sales_history.csv", "test_predictions": out / "test_predictions.csv",
        "metrics": out / "model_metrics.csv", "future_forecast": out / "future_forecast.csv",
        "importance": out / "feature_importance.csv", "combined": out / "forecast_combined.csv",
        "horizon_backtest": out / "horizon_backtest.csv", "error_by_horizon": out / "error_by_horizon.csv",
        "summary": out / "forecast_summary.md", "chart_test": out / "actual_vs_predicted.png",
        "chart_forecast": out / "future_forecast.png", "chart_importance": out / "feature_importance.png",
    }
    history.to_csv(files["history"], index=False)
    test_out.to_csv(files["test_predictions"], index=False)
    metrics.to_csv(files["metrics"], index=False)
    future.to_csv(files["future_forecast"], index=False)
    importance.to_csv(files["importance"], index=False)
    combined.to_csv(files["combined"], index=False)
    backtest_out = backtest.copy()
    num_cols = backtest_out.select_dtypes("number").columns
    backtest_out[num_cols] = backtest_out[num_cols].round(2)
    backtest_out.to_csv(files["horizon_backtest"], index=False)
    by_horizon.to_csv(files["error_by_horizon"], index=False)
    summary = build_summary(series, notes, train, test, metrics, horizon, future, by_horizon)
    files["summary"].write_text(summary, encoding="utf-8")
    chart_actual_vs_predicted(series, preds, files["chart_test"])
    chart_forecast(series, future, files["chart_forecast"])
    chart_importance(importance, files["chart_importance"])
    return {"files": files, "metrics": metrics, "future": future, "predictions": preds,
            "summary": summary, "series": series, "backtest": backtest, "by_horizon": by_horizon}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train and evaluate the monthly sales forecasting models.")
    parser.add_argument("--horizon", type=int, default=DEFAULT_HORIZON, help="months to forecast (default 6)")
    parser.add_argument("--test-months", type=int, default=DEFAULT_TEST_MONTHS, help="months held out for testing")
    args = parser.parse_args(argv)
    config.ensure_directories()
    try:
        result = run_forecasting(horizon=args.horizon, test_months=args.test_months)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(result["summary"])
    print("[OK] Files written to", config.PREDICTIONS_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
