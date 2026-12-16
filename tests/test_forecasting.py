"""Phase 5 tests: chronological split, no leakage, metrics and forecast outputs.

All data below is artificial and exists only to test the code.
"""
import numpy as np
import pandas as pd
import pytest

from src import forecasting
from src.forecasting import (FEATURE_COLUMNS, error_by_horizon, horizon_backtest, MODEL_LABELS, InsufficientHistoryError, build_feature_table,
                             check_history, chronological_split, forecast_future, monthly_series,
                             next_month_features, regression_metrics, run_forecasting)


@pytest.fixture(autouse=True)
def fast_random_forest(monkeypatch):
    """Use fewer trees in tests so they run quickly (real runs use 500 trees)."""
    monkeypatch.setitem(forecasting.RF_PARAMS, "n_estimators", 40)


def make_series(n: int = 48, start: str = "2011-01-01") -> pd.Series:
    idx = pd.date_range(start, periods=n, freq="MS")
    rng = np.random.default_rng(0)
    seasonal = 1 + 0.3 * np.sin(2 * np.pi * idx.month / 12)
    values = 100_000 * (1 + 0.02 * np.arange(n)) * seasonal + rng.normal(0, 3000, n)
    return pd.Series(values, index=idx, name="sales")


def make_df(series: pd.Series, rows_per_month: int = 3) -> pd.DataFrame:
    rows = []
    for month, total in series.items():
        month_end = month + pd.offsets.MonthEnd(0)
        dates = [month + pd.Timedelta(days=3), month + pd.Timedelta(days=13), month_end][:rows_per_month]
        for d in dates:                                  # the last order of each month is on its last day
            rows.append({"order_month": month, "order_date": d, "sales": total / len(dates)})
    return pd.DataFrame(rows)


def test_monthly_series_sums_and_fills_missing_months():
    s = make_series(40)
    df = make_df(s)
    df = df[df["order_month"] != s.index[10]]                     # remove one whole month
    out, notes = monthly_series(df)
    assert len(out) == 40 and out.iloc[10] == 0.0
    assert any("no sales records" in n for n in notes)
    assert out.iloc[0] == pytest.approx(s.iloc[0])


def test_incomplete_last_month_is_excluded():
    s = make_series(40)
    df = make_df(s)
    last = s.index[-1]
    df = df[~((df["order_month"] == last) & (df["order_date"] > last + pd.Timedelta(days=20)))]   # nothing after day 21
    out, notes = monthly_series(df)
    assert len(out) == 39 and any("incomplete" in n for n in notes)


def test_features_use_only_past_months():
    s = make_series()
    table = build_feature_table(s)
    t = table.index[20]
    changed = s.copy()
    changed.loc[t:] = changed.loc[t:] * 10                         # change month t and everything after it
    table2 = build_feature_table(changed)
    pd.testing.assert_series_equal(table.loc[t, FEATURE_COLUMNS + ["base"]], table2.loc[t, FEATURE_COLUMNS + ["base"]])
    assert table.loc[t, "target_ratio"] == pytest.approx(s.loc[t] / table.loc[t, "base"])


def test_next_month_features_match_feature_table():
    s = make_series()
    table = build_feature_table(s)
    for i in (15, 30, 47):
        t = s.index[i]
        row = next_month_features(s.iloc[:i])
        assert row.index[0] == t
        np.testing.assert_allclose(row.loc[t, FEATURE_COLUMNS + ["base"]].to_numpy(dtype=float),
                                   table.loc[t, FEATURE_COLUMNS + ["base"]].to_numpy(dtype=float))


def test_split_is_chronological_and_not_shuffled():
    table = build_feature_table(make_series())
    train, test = chronological_split(table, 12)
    assert len(test) == 12 and len(train) == len(table) - 12
    assert train.index.max() < test.index.min()
    assert list(test.index) == sorted(test.index) and list(train.index) == sorted(train.index)
    with pytest.raises(InsufficientHistoryError):
        chronological_split(table, len(table))


def test_too_little_history_is_rejected():
    with pytest.raises(InsufficientHistoryError, match="at least"):
        check_history(make_series(30), 12)
    with pytest.raises(InsufficientHistoryError):
        next_month_features(make_series(8))
    check_history(make_series(48), 12)                              # enough: no error


def test_regression_metrics_known_values():
    m = regression_metrics([100, 200, 300], [110, 190, 330])
    assert m["MAE"] == pytest.approx(50 / 3)
    assert m["RMSE"] == pytest.approx(np.sqrt((100 + 100 + 900) / 3))
    assert m["R2"] == pytest.approx(1 - 1100 / 20000)
    assert m["MAPE_pct"] == pytest.approx(np.mean([10 / 100, 10 / 200, 30 / 300]) * 100)


def test_mape_ignores_zero_actuals():
    m = regression_metrics([0, 100], [5, 110])
    assert m["MAPE_pct"] == pytest.approx(10.0)
    assert np.isnan(regression_metrics([0, 0], [1, 2])["MAPE_pct"])


class ConstantRatioModel:
    """Always predicts ratio 1.0, so forecast = average of the previous 12 months."""
    def predict(self, X):
        return np.ones(len(X))


def test_future_forecast_is_recursive_and_uses_no_future_actuals():
    s = make_series(36)
    out = forecast_future(ConstantRatioModel(), s, 3)
    step1 = s.iloc[-12:].mean()
    step2 = (s.iloc[-11:].sum() + step1) / 12            # uses the step-1 FORECAST, not any actual value
    step3 = (s.iloc[-10:].sum() + step1 + out["forecast_sales"].iloc[1]) / 12
    assert out["forecast_sales"].tolist() == pytest.approx([step1, step2, step3])
    assert list(out["month"]) == list(pd.date_range(s.index[-1] + pd.offsets.MonthBegin(1), periods=3, freq="MS"))


def test_run_forecasting_outputs(tmp_path):
    s = make_series(48)
    result = run_forecasting(make_df(s), tmp_path, horizon=6, test_months=12)
    for path in result["files"].values():
        assert path.exists() and path.stat().st_size > 0

    metrics = result["metrics"]
    assert set(metrics["model"]) == set(MODEL_LABELS.values())
    assert np.isfinite(metrics[["MAE", "RMSE", "R2"]].to_numpy()).all()
    assert metrics["RMSE"].is_monotonic_increasing

    preds = result["predictions"]
    assert list(preds["month"]) == list(s.index[-12:])                       # test = the last 12 months
    value_cols = [c for c in preds.columns if c != "month"]
    assert np.isfinite(preds[value_cols].to_numpy()).all() and (preds[value_cols] >= 0).all().all()

    future = result["future"]
    assert len(future) == 6 and future["month"].min() == s.index[-1] + pd.offsets.MonthBegin(1)
    assert (future["forecast_sales"] >= 0).all() and (future["rough_lower"] <= future["forecast_sales"]).all()
    assert (future["forecast_sales"] <= future["rough_upper"]).all()


def test_powerbi_file_labels_actual_test_and_forecast(tmp_path):
    result = run_forecasting(make_df(make_series(48)), tmp_path)
    combined = pd.read_csv(result["files"]["combined"])
    assert set(combined["record_type"]) == {"Actual", "Test prediction", "Future forecast"}
    assert (combined["record_type"] == "Actual").sum() == 48
    assert (combined["record_type"] == "Test prediction").sum() == 12
    assert {"month", "record_type", "sales", "rough_lower", "rough_upper", "model"} <= set(combined.columns)


def test_summary_contains_split_dates_and_limitations(tmp_path):
    result = run_forecasting(make_df(make_series(48)), tmp_path)
    text = result["summary"]
    assert "Jan 2014 to Dec 2014" in text and "## Limitations" in text and "no data leakage" in text
    assert "Test predictions versus future forecasts" in text


def test_missing_columns_and_empty_data_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="missing columns"):
        run_forecasting(pd.DataFrame({"sales": [1.0]}), tmp_path)
    with pytest.raises(ValueError, match="no rows"):
        run_forecasting(pd.DataFrame({"order_date": [], "order_month": [], "sales": []}), tmp_path)
    with pytest.raises(InsufficientHistoryError):
        run_forecasting(make_df(make_series(30)), tmp_path)


def test_horizon_backtest_structure_and_no_leakage():
    s = make_series(48)
    table = build_feature_table(s)
    bt = horizon_backtest(s, table, 12, 6)
    assert bt["last_known_month"].nunique() == 7                       # origins Jan..Jul 2014
    assert sorted(bt["forecast_step"].unique()) == [1, 2, 3, 4, 5, 6]
    assert (bt["month"] > bt["last_known_month"]).all()
    assert np.isfinite(bt[["actual_sales", "forecast_sales", "seasonal_naive"]].to_numpy()).all()

    origin = bt["last_known_month"].min() + pd.offsets.MonthBegin(1)       # first origin: forecast starts here
    altered = s.copy()
    altered.loc[origin:] = altered.loc[origin:] * 5                      # change every month from the origin on
    bt2 = horizon_backtest(altered, build_feature_table(altered), 12, 6)
    first = lambda d: d[d["last_known_month"] == d["last_known_month"].min()]["forecast_sales"].to_numpy()  # noqa: E731
    np.testing.assert_allclose(first(bt), first(bt2))                   # forecasts cannot see months after the origin
    assert not np.allclose(bt[bt["last_known_month"] == bt["last_known_month"].min()]["actual_sales"].to_numpy(),
                           bt2[bt2["last_known_month"] == bt2["last_known_month"].min()]["actual_sales"].to_numpy())


def test_error_by_horizon_table(tmp_path):
    result = run_forecasting(make_df(make_series(48)), tmp_path, horizon=6, test_months=12)
    eh = result["by_horizon"]
    assert list(eh["forecast_step"]) == [1, 2, 3, 4, 5, 6]
    assert eh["n_forecasts"].iloc[0] == 7 and eh["n_forecasts"].iloc[-1] == 7
    assert np.isfinite(eh[["rf_mae", "rf_rmse", "rf_mape_pct"]].to_numpy()).all()
    assert "recursive backtest" in result["summary"]
    assert error_by_horizon(pd.DataFrame()).empty


def test_backtest_skipped_when_horizon_longer_than_test_period():
    s = make_series(48)
    assert horizon_backtest(s, build_feature_table(s), 4, 6).empty
