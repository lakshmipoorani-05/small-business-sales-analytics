"""Phase 7 tests: insights are complete, data-driven and carefully worded.

Inputs are produced by running the real forecasting and segmentation code on small artificial data.
"""
import copy

import pytest

from src.business_insights import generate_insights, insights_table, load_inputs, run_insights
from src.eda import build_tables
from tests.test_eda import make_clean


@pytest.fixture(scope="module")
def inputs(workspace):
    return load_inputs(workspace / "pred", workspace / "tables")


def find(insights, area=None, text=None):
    return [i for i in insights if (area is None or i.area == area) and (text is None or text in i.title)]


def test_every_insight_has_all_five_parts_and_numbers(df, inputs):
    insights = generate_insights(df, build_tables(df), inputs["forecast"], inputs["segmentation"])
    assert len(insights) >= 9
    for i in insights:
        for part in (i.observation, i.evidence, i.meaning, i.recommendation, i.caution):
            assert isinstance(part, str) and len(part) > 15
        assert any(ch.isdigit() for ch in i.observation + i.evidence)
    areas = {i.area for i in insights}
    assert {"Revenue contribution", "Product performance", "Regional performance", "Customer segments",
            "Discount patterns", "Forecast", "Model limitations"} <= areas


def test_no_overclaiming_words(df, inputs):
    insights = generate_insights(df, build_tables(df), inputs["forecast"], inputs["segmentation"])
    text = " ".join(f"{i.title} {i.observation} {i.evidence} {i.meaning} {i.recommendation} {i.caution}" for i in insights).lower()
    for banned in ("at-risk", "guarantee", "will definitely", "proves that"):
        assert banned not in text.replace("not a guarantee", "").replace("not proof", "")
    discount = find(insights, "Discount patterns")[0]
    assert "association" in discount.caution and "not proof" in discount.caution
    assert "caused" not in (discount.observation + discount.meaning).lower()


def test_revenue_insight_follows_the_data(inputs):
    for winner in ("Technology", "Furniture"):
        d = make_clean(winner=winner)
        insights = generate_insights(d, build_tables(d), inputs["forecast"], inputs["segmentation"])
        assert winner in find(insights, "Revenue contribution", "largest revenue")[0].observation


def test_revenue_leader_is_not_called_profit_leader_when_it_is_not(df, inputs):
    d = df.copy()
    top_cat = d.groupby("category")["sales"].sum().idxmax()
    d.loc[d["category"] == top_cat, "profit"] = -d.loc[d["category"] == top_cat, "profit"].abs() - 1
    d["is_loss_making"] = d["profit"] < 0
    insight = find(generate_insights(d, build_tables(d), inputs["forecast"], inputs["segmentation"]),
                   "Revenue contribution", "largest revenue")[0]
    assert top_cat in insight.observation and "not the profit leader" in insight.meaning
    assert "not by revenue alone" in insight.recommendation


def test_loss_making_cluster_insight_only_when_a_cluster_loses_money(df, inputs):
    seg = copy.deepcopy(inputs["segmentation"])
    seg["clusters"]["cluster_profit"] = seg["clusters"]["cluster_profit"].abs()
    base = generate_insights(df, build_tables(df), inputs["forecast"], seg)
    assert not find(base, "Customer segments", "lose money")
    seg["clusters"].loc[seg["clusters"].index[-1], "cluster_profit"] = -5000.0
    losing = generate_insights(df, build_tables(df), inputs["forecast"], seg)
    hit = find(losing, "Customer segments", "lose money")
    assert len(hit) == 1 and hit[0].headline and "-$5,000" in hit[0].observation
    assert "association" in hit[0].caution


def test_forecast_insight_uses_the_supplied_numbers(df, inputs):
    insight = find(generate_insights(df, build_tables(df), inputs["forecast"], inputs["segmentation"]), "Forecast")[0]
    rf = inputs["forecast"]["metrics"].query("model.str.contains('Random Forest')", engine="python").iloc[0]
    assert f"{rf['RMSE']:,.0f}" in insight.observation
    assert f"{inputs['forecast']['future']['forecast_sales'].sum():,.0f}" in insight.evidence
    assert "same months a year earlier" in insight.evidence
    assert "guarantee" in insight.caution


def test_forecast_insight_admits_when_model_does_not_beat_baseline(df, inputs):
    fc = copy.deepcopy(inputs["forecast"])
    m = fc["metrics"]
    m.loc[m["model"].str.contains("Random Forest"), "RMSE"] = 10 * m["RMSE"].max()
    insight = find(generate_insights(df, build_tables(df), fc, inputs["segmentation"]), "Forecast")[0]
    assert "did not beat" in insight.observation and "adds little" in insight.meaning


def test_run_insights_writes_report_and_csv(workspace, df):
    result = run_insights(df, workspace / "pred", workspace / "tables", workspace / "reports")
    text = result["files"]["report"].read_text(encoding="utf-8")
    for heading in ("# Business Insight Report", "## Executive summary", "## Detailed findings", "**Recommendation:**",
                    "**Caution:**"):
        assert heading in text
    table = insights_table(result["insights"])
    saved = __import__("pandas").read_csv(result["files"]["table"])
    assert len(saved) == len(result["insights"]) == len(table)
    assert {"id", "area", "title", "observation", "evidence", "business_meaning", "recommendation", "caution"} <= set(saved.columns)
    for i in result["insights"]:
        if i.headline:
            assert i.title in text.split("## Detailed findings")[0]          # headlines appear in the summary


def test_missing_earlier_results_give_clear_error(tmp_path, df):
    with pytest.raises(FileNotFoundError) as err:
        run_insights(df, tmp_path / "pred", tmp_path / "tables", tmp_path / "reports")
    assert "python -m src.forecasting" in str(err.value) and "python -m src.segmentation" in str(err.value)


def test_category_margin_insight_skipped_when_margins_are_equal(df, inputs):
    d = df.copy()
    d["profit"] = 0.2 * d["sales"]
    d["is_loss_making"] = False
    insights = generate_insights(d, build_tables(d), inputs["forecast"], inputs["segmentation"])
    assert not find(insights, "Profitability")


def test_small_forecast_gain_is_called_marginal(df, inputs):
    fc = copy.deepcopy(inputs["forecast"])
    m = fc["metrics"]
    best_base = m.loc[~m["model"].str.contains("Random Forest|Linear"), "RMSE"].min()
    m.loc[m["model"].str.contains("Random Forest"), "RMSE"] = best_base * 0.97        # only 3% better
    insight = find(generate_insights(df, build_tables(df), fc, inputs["segmentation"]), "Forecast")[0]
    assert "only marginally beat" in insight.observation and "slightly better" in insight.meaning


def test_category_margin_insight_appears_for_a_large_margin_gap(df, inputs):
    d = df.copy()
    d.loc[d["category"] == "Furniture", "profit"] = 0.02 * d.loc[d["category"] == "Furniture", "sales"]
    d.loc[d["category"] != "Furniture", "profit"] = 0.25 * d.loc[d["category"] != "Furniture", "sales"]
    d["is_loss_making"] = d["profit"] < 0
    hit = find(generate_insights(d, build_tables(d), inputs["forecast"], inputs["segmentation"]), "Profitability")
    assert len(hit) == 1 and "Furniture" in hit[0].title and hit[0].headline
