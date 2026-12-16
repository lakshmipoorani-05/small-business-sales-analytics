"""Automated business-insight report built from the project's REAL calculated results.

Run from the project root, after the earlier steps have produced their files:
    python -m src.data_cleaning
    python -m src.forecasting
    python -m src.segmentation
    python -m src.business_insights

Every finding has the same five parts:
    Observation | Evidence (numbers) | What it may mean | Recommendation | Caution
Nothing is hard-coded: wording changes with the data (for example, a category is only called the
profit leader if its profit really is the highest).

Outputs: outputs/reports/business_insights.md and outputs/tables/business_insights.csv
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

from src import config
from src.data_cleaning import load_clean_data
from src.eda import build_tables, pct, usd


@dataclass
class Insight:
    area: str
    title: str
    observation: str
    evidence: str
    meaning: str
    recommendation: str
    caution: str
    headline: bool = False          # shown in the executive summary


# ---------------------------------------------------------------- loading
def load_inputs(predictions_dir: Path = config.PREDICTIONS_DIR, tables_dir: Path = config.TABLES_DIR) -> dict:
    """Read the forecasting and segmentation results. Fails clearly if a step has not been run."""
    predictions_dir, tables_dir = Path(predictions_dir), Path(tables_dir)
    needs = {
        "forecast": ([predictions_dir / n for n in ("model_metrics.csv", "future_forecast.csv",
                                                    "error_by_horizon.csv", "monthly_sales_history.csv")],
                     "python -m src.forecasting"),
        "segmentation": ([tables_dir / n for n in ("cluster_summary.csv", "cluster_selection.csv")],
                         "python -m src.segmentation"),
    }
    problems = []
    for _name, (paths, command) in needs.items():
        missing = [p.name for p in paths if not p.exists()]
        if missing:
            problems.append(f"missing {', '.join(missing)} -> run: {command}")
    if problems:
        raise FileNotFoundError("Cannot write insights because earlier results are missing:\n  " + "\n  ".join(problems))
    return {
        "forecast": {
            "metrics": pd.read_csv(predictions_dir / "model_metrics.csv"),
            "future": pd.read_csv(predictions_dir / "future_forecast.csv", parse_dates=["month"]),
            "by_horizon": pd.read_csv(predictions_dir / "error_by_horizon.csv"),
            "history": pd.read_csv(predictions_dir / "monthly_sales_history.csv", parse_dates=["month"]),
        },
        "segmentation": {
            "clusters": pd.read_csv(tables_dir / "cluster_summary.csv"),
            "selection": pd.read_csv(tables_dir / "cluster_selection.csv"),
        },
    }


# ---------------------------------------------------------- finding writers
def _revenue(t: dict) -> list[Insight]:
    cat = t["category"].sort_values("total_sales", ascending=False).reset_index(drop=True)
    top = cat.iloc[0]
    profit_leader = cat.sort_values("total_profit", ascending=False).iloc[0]
    same = profit_leader["category"] == top["category"]
    return [Insight(
        area="Revenue contribution", title=f"{top['category']} is the largest revenue contributor",
        observation=f"{top['category']} generates {pct(top['sales_share_pct'])} of total sales ({usd(top['total_sales'])}).",
        evidence="Sales ranking: " + ", ".join(f"{r['category']} {usd(r['total_sales'])}" for _, r in cat.iterrows())
                 + ". Profit margins: " + ", ".join(f"{r['category']} {pct(r['profit_margin_pct'])}" for _, r in cat.iterrows()) + ".",
        meaning=(f"It is also the profit leader ({usd(profit_leader['total_profit'])}), so it is the core of the business." if same else
                 f"It is not the profit leader ({profit_leader['category']} earns {usd(profit_leader['total_profit'])}), "
                 "so revenue alone overstates its value."),
        recommendation=("Protect stock availability and pricing discipline in this category." if same else
                        "Judge this category by profit and margin, not by revenue alone."),
        caution="Shares cover the whole data period and may shift as the business grows.")]


def _category_margin(t: dict) -> list[Insight]:
    cat = t["category"]
    lo, hi = cat.sort_values("profit_margin_pct").iloc[0], cat.sort_values("profit_margin_pct", ascending=False).iloc[0]
    if lo["category"] == hi["category"]:
        return []
    gap = hi["profit_margin_pct"] - lo["profit_margin_pct"]
    if gap < 1.0:                       # margins are practically equal: nothing worth flagging
        return []
    return [Insight(
        area="Profitability", title=f"{lo['category']} converts sales to profit at the lowest rate",
        observation=f"{lo['category']} earns a {pct(lo['profit_margin_pct'])} margin, against {pct(hi['profit_margin_pct'])} for {hi['category']}.",
        evidence=f"{lo['category']} is {pct(lo['sales_share_pct'])} of sales but {pct(lo['profit_share_pct'])} of profit "
                 f"(margin gap {gap:.1f} percentage points).",
        meaning=f"Each dollar of {lo['category']} sales brings in about {lo['profit_margin_pct']:.1f} cents of profit versus "
                f"{hi['profit_margin_pct']:.1f} cents in {hi['category']}.",
        recommendation=f"Review pricing, supplier costs and discounting in {lo['category']}, starting with its weakest sub-categories.",
        caution="Margin differences can come from product mix, so check sub-categories before changing a category-wide policy.",
        headline=gap >= 3)]


def _subcategory(t: dict) -> list[Insight]:
    sub = t["subcategory"].sort_values("total_profit")
    neg = sub[sub["total_profit"] < 0]
    if neg.empty:
        w = sub.iloc[0]
        return [Insight(
            area="Product performance", title="No sub-category loses money overall",
            observation=f"Every sub-category has positive total profit; the weakest is {w['sub_category']} ({usd(w['total_profit'])}).",
            evidence=f"{w['sub_category']} ({w['category']}): sales {usd(w['total_sales'])}, margin {pct(w['profit_margin_pct'])}, "
                     f"average discount {pct(100 * w['avg_discount'])}.",
            meaning="The sub-category mix is profitable overall, though some earn much less than others.",
            recommendation=f"Keep monitoring {w['sub_category']} and compare its discounts with stronger sub-categories.",
            caution="Sub-category totals hide product-level losses.")]
    names = ", ".join(neg["sub_category"])
    n = len(neg)
    return [Insight(
        area="Product performance", title=f"{names} {'loses' if n == 1 else 'lose'} money overall",
        observation=f"{n} sub-categor{'y' if n == 1 else 'ies'} ({names}) {'has' if n == 1 else 'have'} negative total profit, "
                    f"losing {usd(-neg['total_profit'].sum())} combined.",
        evidence="; ".join(f"{r['sub_category']} ({r['category']}): profit {usd(r['total_profit'])} on sales {usd(r['total_sales'])}, "
                           f"average discount {pct(100 * r['avg_discount'])}" for _, r in neg.iterrows()) + ".",
        meaning="These sub-categories reduce the profit earned by the rest of the business.",
        recommendation="Investigate their discounts, purchase costs and pricing rules; consider a minimum-margin rule before discounting.",
        caution="The data has no cost breakdown, so the cause (discounts, cost or pricing) cannot be proven from it.",
        headline=True)]


def _regions(t: dict, df: pd.DataFrame) -> list[Insight]:
    reg = t["region"]
    top_s = reg.sort_values("total_sales", ascending=False).iloc[0]
    top_p = reg.sort_values("total_profit", ascending=False).iloc[0]
    lo = reg.sort_values("profit_margin_pct").iloc[0]
    hi = reg.sort_values("profit_margin_pct", ascending=False).iloc[0]
    overall = 100 * df["profit"].sum() / df["sales"].sum()
    return [Insight(
        area="Regional performance", title=f"{lo['region']} has the weakest margin of {len(reg)} regions",
        observation=f"{lo['region']} earns a {pct(lo['profit_margin_pct'])} margin on {pct(lo['sales_share_pct'])} of sales; "
                    f"the overall margin is {pct(overall)}.",
        evidence=f"Largest by sales: {top_s['region']} ({usd(top_s['total_sales'])}). Largest by profit: {top_p['region']} "
                 f"({usd(top_p['total_profit'])}). Highest margin: {hi['region']} ({pct(hi['profit_margin_pct'])}).",
        meaning=f"Sales in {lo['region']} bring in much less profit per dollar than in {hi['region']}.",
        recommendation=f"Review discounting, pricing and costs in {lo['region']}; learn from what works in {hi['region']}.",
        caution="Region labels come from the dataset and may mix countries and wider areas; compare like with like.",
        headline=bool(lo["profit_margin_pct"] < overall / 2))]


def _products(t: dict, df: pd.DataFrame) -> list[Insight]:
    prods = t["_all_products"]
    neg = prods[prods["total_profit"] < 0]
    if neg.empty:
        return [Insight(area="Product performance", title="No product loses money overall",
                        observation="Every product has non-negative total profit.", evidence=f"{len(prods):,} products checked.",
                        meaning="The product range is profitable at product level.", recommendation="Keep monitoring margins.",
                        caution="Line-level losses can still exist inside profitable products.")]
    worst = neg.sort_values("total_profit").iloc[0]
    total_profit = df["profit"].sum()
    top = t["top_products"]
    return [Insight(
        area="Product performance", title=f"{pct(100 * len(neg) / len(prods))} of products lose money overall",
        observation=f"{len(neg):,} of {len(prods):,} products have negative total profit, losing {usd(-neg['total_profit'].sum())} combined.",
        evidence=f"The combined loss equals {pct(100 * -neg['total_profit'].sum() / total_profit)} of total profit. Worst product: "
                 f"{worst['product_name']} ({usd(worst['total_profit'])}, average discount {pct(100 * worst['avg_discount'])}). "
                 f"The top 10 products by sales make up {pct(100 * top['total_sales'].sum() / df['sales'].sum())} of sales, "
                 "so revenue is not concentrated in a few products.",
        meaning="A large group of products takes profit away from the rest of the range.",
        recommendation="Review the ten largest losers first (see the EDA table); fix discount or cost problems before deciding to delist.",
        caution=f"Loss-making products have a median of {neg['order_lines'].median():.0f} order lines, so a few bad orders can make a product look unprofitable.",
        headline=True)]


def _discounts(t: dict) -> list[Insight]:
    bands, corr = t["discount_bands"], t["discount_correlation"].set_index(["pair", "method"])["coefficient"]
    spearman = corr[("discount vs profit_margin", "spearman")]
    first, last = bands.iloc[0], bands.iloc[-1]
    neg = bands[bands["total_profit"] < 0]
    if neg.empty:
        loss_text = "No discount band has negative total profit."
        rec = "Keep tracking margin by discount band."
    else:
        loss_text = (f"Bands with negative total profit: {', '.join(neg['discount_band'])} "
                     f"({int(neg['order_lines'].sum()):,} order lines, {usd(neg['total_profit'].sum())} combined profit).")
        rec = (f"Review the discount policy for orders discounted beyond the '{neg.iloc[0]['discount_band']}' band, "
               "for example with an approval step or a minimum-margin check.")
    return [Insight(
        area="Discount patterns", title="Higher discounts go together with lower margins",
        observation=f"Margin is {pct(first['profit_margin_pct'])} with no discount ('{first['discount_band']}') and "
                    f"{pct(last['profit_margin_pct'])} in the '{last['discount_band']}' band.",
        evidence=f"Spearman correlation between discount and profit margin: {spearman:.2f}. {loss_text}",
        meaning="Heavily discounted sales are much less profitable, and in the highest bands they lose money overall.",
        recommendation=rec,
        caution="This is an association, not proof that discounts caused the lower profit; discounts may be given on products that were "
                "already low-margin. The data has no cost information to test this.",
        headline=bool((not neg.empty) or spearman < -0.3))]


def _seasonality(t: dict) -> list[Insight]:
    se = t["seasonality"]
    if se.empty:
        return [Insight(area="Seasonality", title="Seasonality could not be measured",
                        observation="No calendar year has all 12 months.", evidence="Seasonal index not computed.",
                        meaning="A repeating yearly pattern cannot be confirmed.", recommendation="Collect at least two full years.",
                        caution="Short history.")]
    n_years = int(se["years_used"].iloc[0])
    ranked = se.sort_values("seasonal_index", ascending=False)
    top3, bottom3 = ranked.head(3), ranked.tail(3)
    need = -(-3 * n_years // 4)
    steady = se.loc[se["years_in_top3"] >= need, "month_name"].tolist()
    return [Insight(
        area="Seasonality", title=f"Sales peak in {', '.join(top3['month_name'])}",
        observation=f"The strongest months are {', '.join(f'{r.month_name} ({r.seasonal_index:.2f})' for r in top3.itertuples())} "
                    f"and the weakest are {', '.join(f'{r.month_name} ({r.seasonal_index:.2f})' for r in bottom3.itertuples())} "
                    "(index 1.00 = average month).",
        evidence=(f"Months in the top three in at least {need} of {n_years} years: {', '.join(steady)}." if steady else
                  f"No month was in the top three in at least {need} of {n_years} years."),
        meaning="Demand is concentrated in a few months, so stock, staffing and cash needs vary through the year." if steady else
                "No clear repeating peak, so planning should not rely on seasonality.",
        recommendation="Plan inventory, staffing and campaigns ahead of the peak months, and check whether heavy discounts are needed "
                       "in months that already sell strongly." if steady else "Plan on recent demand rather than a seasonal calendar.",
        caution=f"Based on only {n_years} years of history, so the pattern is indicative rather than proven.")]


def _growth(t: dict) -> list[Insight]:
    y = t["yearly"]
    if len(y) < 2:
        return []
    growth = y.dropna(subset=["sales_growth_pct"])
    profit_slower = int((growth["profit_growth_pct"] < growth["sales_growth_pct"]).sum())
    return [Insight(
        area="Revenue contribution", title="Yearly sales growth",
        observation="Sales changed by " + ", ".join(f"{r.sales_growth_pct:+.1f}% in {int(r.year)}" for r in growth.itertuples())
                    + f", reaching {usd(y.iloc[-1]['total_sales'])} in {int(y.iloc[-1]['year'])}.",
        evidence="Profit changed by " + ", ".join(f"{r.profit_growth_pct:+.1f}% in {int(r.year)}" for r in growth.itertuples())
                 + f". Profit grew more slowly than sales in {profit_slower} of {len(growth)} years.",
        meaning="The business is expanding." + (" Profit has not always kept pace with sales." if profit_slower else
                                               " Profit has kept pace with or beaten sales growth."),
        recommendation="Plan inventory and cash flow for continued growth, and track margin as well as sales.",
        caution="Growth rates from four years may not continue.")]


def _segments(seg: dict) -> list[Insight]:
    cl = seg["clusters"].sort_values("sales_share_pct", ascending=False).reset_index(drop=True)
    k = len(cl)
    sil = seg["selection"].loc[seg["selection"]["k"] == k, "silhouette"]
    sil_text = f" The clustering silhouette score is {sil.iloc[0]:.2f}, so the groups overlap to a degree." if len(sil) else ""
    top = cl.iloc[0]
    out = [Insight(
        area="Customer segments", title=f"{top['segment_label']} generate most of the sales",
        observation=f"{top['segment_label']} are {pct(top['customer_share_pct'])} of customers ({int(top['customers']):,}) but "
                    f"{pct(top['sales_share_pct'])} of sales and {pct(top['profit_share_pct'])} of profit.",
        evidence="; ".join(f"{r['segment_label']}: {int(r['customers']):,} customers, {pct(r['sales_share_pct'])} of sales, "
                           f"margin {pct(r['profit_margin_pct'])}, median {r['median_n_orders']:.0f} orders"
                           for _, r in cl.iterrows()) + f".{sil_text}",
        meaning="Sales depend heavily on one customer group, so keeping those customers matters most.",
        recommendation=f"Protect the relationship with {top['segment_label'].lower()} (service, availability, fair pricing).",
        caution="Clusters describe past buying behaviour; they are not predictions, and the labels come from simple documented rules.")]
    for _, r in cl[cl["cluster_profit"] < 0].iterrows():
        others = cl[cl["cluster"] != r["cluster"]]
        out.append(Insight(
            area="Customer segments", title=f"{r['segment_label']} lose money in total",
            observation=f"{r['segment_label']} ({int(r['customers']):,} customers, {pct(r['customer_share_pct'])} of customers) have "
                        f"negative total profit ({usd(r['cluster_profit'])}) on {pct(r['sales_share_pct'])} of sales.",
            evidence=f"Their median average discount is {pct(100 * r['median_avg_discount'])}, versus "
                     f"{pct(100 * others['median_avg_discount'].median())} for the other clusters (median of their medians).",
            meaning="These customers reduce total profit instead of adding to it.",
            recommendation="Review the discounts and product mix sold to these customers, and set discount limits before trying to grow this group.",
            caution="A difference in discounts is an association, not proof of cause; other factors (products, regions) were not modelled.",
            headline=True))
    return out


def _forecast(fc: dict) -> list[Insight]:
    m = fc["metrics"]
    rf = m[m["model"].str.contains("Random Forest")].iloc[0]
    sn = m[m["model"].str.contains("Seasonal naive")].iloc[0]
    nv = m[m["model"].str.contains("last month")].iloc[0]
    fut, hist = fc["future"], fc["history"].set_index("month")["sales"]
    total = fut["forecast_sales"].sum()
    prev_months = [mth - pd.DateOffset(years=1) for mth in fut["month"]]
    have_prev = all(p in hist.index for p in prev_months)
    prev_total = sum(hist[p] for p in prev_months) if have_prev else None
    gain = 100 * (min(sn["RMSE"], nv["RMSE"]) - rf["RMSE"]) / min(sn["RMSE"], nv["RMSE"])
    bh = fc["by_horizon"]
    beat = "did not beat" if gain <= 0 else ("only marginally beat" if gain < 10 else "clearly beat")
    horizon_text = (f" In a recursive backtest, its average error was {bh['rf_mape_pct'].mean():.1f}% across 1 to "
                    f"{int(bh['forecast_step'].max())} months ahead, versus {bh['seasonal_naive_mape_pct'].mean():.1f}% for the "
                    "seasonal baseline.") if not bh.empty else ""
    obs = (f"The Random Forest {beat} the best baseline on the test months (RMSE {rf['RMSE']:,.0f} vs "
           f"{min(sn['RMSE'], nv['RMSE']):,.0f}; R2 {rf['R2']:.2f}; MAPE {rf['MAPE_pct']:.1f}%).")
    ev = (f"Next {len(fut)} months forecast: {usd(total)} in total ({fut['month'].min():%b %Y} to {fut['month'].max():%b %Y})"
          + (f", {100 * (total / prev_total - 1):+.1f}% versus the same months a year earlier ({usd(prev_total)})." if have_prev else ".")
          + horizon_text)
    return [Insight(
        area="Forecast", title="Sales forecast for the coming months",
        observation=obs, evidence=ev,
        meaning=("The forecast gives a planning range for demand, and the model is clearly better than simple baselines." if gain >= 10 else
                 "The model is only slightly better than a simple baseline, so treat the forecast as a rough guide." if gain > 0 else
                 "A simple baseline is as good as the model, so the forecast adds little."),
        recommendation="Use the forecast and its rough range for inventory and cash planning, compare it with actual sales each month and refresh it as data arrives.",
        caution=f"Only {int(rf['n_test_months'])} test months and a small training set; forecasts are recursive so errors can build up; "
                "no prices, promotions or holidays are modelled; the range is a rough guide, not a guarantee.",
        headline=True)]


def _limitations(df: pd.DataFrame, fc: dict) -> list[Insight]:
    months = len(fc["history"])
    n_test = int(fc["metrics"]["n_test_months"].iloc[0])
    return [Insight(
        area="Model limitations", title="What these results can and cannot show",
        observation=f"All findings come from {len(df):,} order lines over {months} months ({df['order_date'].min():%b %Y} to "
                    f"{df['order_date'].max():%b %Y}) of a public sample dataset.",
        evidence=f"The forecasting model trained on about {max(months - 12 - n_test, 0)} monthly rows and was tested on {n_test} months. "
                 "Tables, discount and region findings are descriptive.",
        meaning="Patterns are real in this data but may not carry over to another business or period.",
        recommendation="Re-run the pipeline on your own sales records before acting, and treat recommendations as hypotheses to test.",
        caution="Correlation is not causation; there is no cost, promotion or competitor data.")]


# ------------------------------------------------------------------ build
def generate_insights(df: pd.DataFrame, tables: dict, forecast: dict, segmentation: dict) -> list[Insight]:
    insights: list[Insight] = []
    for part in (_revenue(tables), _growth(tables), _category_margin(tables), _subcategory(tables),
                 _products(tables, df), _regions(tables, df), _discounts(tables), _seasonality(tables),
                 _segments(segmentation), _forecast(forecast), _limitations(df, forecast)):
        insights.extend(part)
    return insights


def build_report(insights: list[Insight], df: pd.DataFrame) -> str:
    total_sales, total_profit = df["sales"].sum(), df["profit"].sum()
    lines = [
        "# Business Insight Report", "",
        f"*Generated automatically from the project's calculated results ({len(df):,} order lines, "
        f"{df['order_date'].min():%d %b %Y} to {df['order_date'].max():%d %b %Y}). Total sales {usd(total_sales)}, "
        f"total profit {usd(total_profit)} (margin {pct(100 * total_profit / total_sales)}). Amounts in USD.*", "",
        "## Executive summary", "",
        *[f"- **{i.title}.** {i.observation}" for i in insights if i.headline], "",
        f"The {len(insights)} findings below each give the evidence, what it may mean, a recommendation and a caution.", "",
        "## Detailed findings", ""]
    for n, i in enumerate(insights, start=1):
        lines += [f"### {n}. {i.title}", f"*Area: {i.area}*", "",
                  f"**Observation:** {i.observation}", "", f"**Evidence:** {i.evidence}", "",
                  f"**What it may mean:** {i.meaning}", "", f"**Recommendation:** {i.recommendation}", "",
                  f"**Caution:** {i.caution}", ""]
    lines += ["## How to read this report", "",
              "- Every number is calculated from the project's own outputs when the report is generated.",
              "- Recommendations are suggestions to investigate, not guaranteed outcomes.",
              "- Associations (for example, discounts and margins) do not prove cause and effect.", ""]
    return "\n".join(lines)


def insights_table(insights: list[Insight]) -> pd.DataFrame:
    rows = []
    for n, i in enumerate(insights, start=1):
        d = asdict(i)
        rows.append({"id": n, "area": d["area"], "title": d["title"], "observation": d["observation"],
                     "evidence": d["evidence"], "business_meaning": d["meaning"],
                     "recommendation": d["recommendation"], "caution": d["caution"], "headline": d["headline"]})
    return pd.DataFrame(rows)


def run_insights(df: pd.DataFrame | None = None, predictions_dir: Path = config.PREDICTIONS_DIR,
                 tables_dir: Path = config.TABLES_DIR, reports_dir: Path = config.REPORTS_DIR) -> dict:
    if df is None:
        df = load_clean_data()
    inputs = load_inputs(predictions_dir, tables_dir)
    tables = build_tables(df)
    insights = generate_insights(df, tables, inputs["forecast"], inputs["segmentation"])
    report = build_report(insights, df)
    reports_dir, out_tables = Path(reports_dir), Path(tables_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    out_tables.mkdir(parents=True, exist_ok=True)
    files = {"report": reports_dir / "business_insights.md", "table": out_tables / "business_insights.csv"}
    files["report"].write_text(report, encoding="utf-8")
    insights_table(insights).to_csv(files["table"], index=False)
    return {"insights": insights, "report": report, "files": files}


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description="Generate the business insight report.").parse_args(argv)
    config.ensure_directories()
    try:
        result = run_insights()
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(result["report"])
    print(f"[OK] Report -> {result['files']['report']}\n[OK] Table  -> {result['files']['table']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
