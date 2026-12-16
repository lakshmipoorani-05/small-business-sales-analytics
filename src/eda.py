"""Exploratory data analysis: 12 business questions, charts, tables and a generated findings report.

Run from the project root (after `python -m src.data_cleaning`):
    python -m src.eda

Outputs
    outputs/charts/*.png          charts (16 files)
    outputs/tables/eda_*.csv      the aggregated numbers behind the charts
    outputs/reports/eda_findings.md   written answers, generated from the calculated numbers

Nothing in the findings text is hard-coded: every statement is built from the data.
"""
from __future__ import annotations

import argparse
import calendar
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")                      # draw to files only (no pop-up windows)
import matplotlib.dates as mdates          # noqa: E402
import matplotlib.pyplot as plt            # noqa: E402
import numpy as np                         # noqa: E402
import pandas as pd                        # noqa: E402
import seaborn as sns                      # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from src import config                     # noqa: E402
from src.data_cleaning import load_clean_data  # noqa: E402

sns.set_theme(style="whitegrid", context="notebook")
BLUE, GREEN, RED = "#2a6f97", "#2a9d8f", "#e63946"
DISCOUNT_BINS = [-0.001, 0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 1.0]
DISCOUNT_LABELS = ["0%", ">0-10%", ">10-20%", ">20-30%", ">30-40%", ">40-50%", ">50%"]

CHART_FILES = {
    "monthly_trend": "01_monthly_sales_trend.png",
    "category_sales": "02_category_sales.png",
    "category_profit": "03_category_profit.png",
    "region_sales": "04_region_sales.png",
    "region_profit": "05_region_profit.png",
    "segment_sales": "06_segment_sales.png",
    "segment_profit": "07_segment_profit.png",
    "top_products": "08_top10_products_by_sales.png",
    "discount_scatter": "09_discount_vs_profit_scatter.png",
    "sales_distribution": "10_sales_distribution.png",
    "profit_distribution": "11_profit_distribution.png",
    "quarterly": "12_quarterly_sales_by_year.png",
    "subcategory_profit": "13_subcategory_profit.png",
    "seasonality": "14_monthly_sales_by_year.png",
    "loss_products": "15_top10_loss_making_products.png",
    "discount_bands": "16_profit_margin_by_discount_band.png",
}


# ---------------------------------------------------------------- helpers
def money(value: float, _pos=None) -> str:
    """12345678 -> $12.3M, 45678 -> $46K, -250 -> -$250."""
    sign, v = ("-" if value < 0 else ""), abs(value)
    if v >= 1e6:
        return f"{sign}${v / 1e6:.1f}M"
    if v >= 1e4:
        return f"{sign}${v / 1e3:.0f}K"
    if v >= 1e3:
        return f"{sign}${v / 1e3:.1f}K"
    return f"{sign}${v:.0f}"


def usd(value: float) -> str:
    """12345.6 -> $12,346 ; -890 -> -$890"""
    return f"-${abs(value):,.0f}" if value < 0 else f"${value:,.0f}"


def pct(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}%"


def save_fig(fig, path: Path, rect=None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(rect=rect) if rect else fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def bar_chart(data: pd.DataFrame, label_col: str, value_col: str, title: str, path: Path, *,
              horizontal: bool = False, colour_by_sign: bool = False, xlabel: str = "", ylabel: str = "",
              max_label: int = 42) -> Path:
    d = data.copy()
    d[label_col] = d[label_col].astype(str).map(lambda s: s if len(s) <= max_label else s[:max_label - 1] + "…")
    colours = [(GREEN if v >= 0 else RED) if colour_by_sign else BLUE for v in d[value_col]]
    if horizontal:
        d, colours = d.iloc[::-1], colours[::-1]
        fig, ax = plt.subplots(figsize=(10, max(4.0, 0.45 * len(d) + 1.6)))
        bars = ax.barh(d[label_col], d[value_col], color=colours)
        ax.xaxis.set_major_formatter(FuncFormatter(money))
        ax.margins(x=0.15)
        lo, hi = ax.get_xlim()
        ax.set_xlim(lo, hi + 0.04 * (hi - lo))          # breathing room on the right (also when all bars are negative)
        ax.grid(axis="y", visible=False)               # no grid lines running through the labels
    else:
        fig, ax = plt.subplots(figsize=(9, 5.5))
        bars = ax.bar(d[label_col], d[value_col], color=colours)
        ax.yaxis.set_major_formatter(FuncFormatter(money))
        ax.margins(y=0.12)
        plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
        ax.grid(axis="x", visible=False)
    ax.bar_label(bars, labels=[money(v) for v in d[value_col]], padding=3, fontsize=9)
    ax.axvline(0, color="black", lw=0.8) if horizontal else ax.axhline(0, color="black", lw=0.8)
    ax.set_title(title, fontsize=13, fontweight="bold")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    return save_fig(fig, path)


# ------------------------------------------------------------------ tables
def summarise(df: pd.DataFrame, by) -> pd.DataFrame:
    """Sales, profit, margin and shares for each group."""
    g = df.groupby(by, observed=True).agg(
        total_sales=("sales", "sum"), total_profit=("profit", "sum"), total_quantity=("quantity", "sum"),
        order_lines=("order_id", "size"), orders=("order_id", "nunique"), avg_discount=("discount", "mean"),
    ).reset_index()
    g["profit_margin_pct"] = 100 * g["total_profit"] / g["total_sales"].where(g["total_sales"] > 0)
    g["sales_share_pct"] = 100 * g["total_sales"] / df["sales"].sum()
    g["profit_share_pct"] = 100 * g["total_profit"] / df["profit"].sum()
    return g.round(2)


def product_summary(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("product_key").agg(
        product_name=("product_name", "first"), category=("category", "first"),
        sub_category=("sub_category", "first"), total_sales=("sales", "sum"), total_profit=("profit", "sum"),
        total_quantity=("quantity", "sum"), order_lines=("order_id", "size"), avg_discount=("discount", "mean"),
    ).reset_index()
    g["profit_margin_pct"] = 100 * g["total_profit"] / g["total_sales"].where(g["total_sales"] > 0)
    return g.round(2)


def monthly_table(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(["year", "month", "order_month"]).agg(
        total_sales=("sales", "sum"), total_profit=("profit", "sum"), order_lines=("order_id", "size")).reset_index()
    g["profit_margin_pct"] = 100 * g["total_profit"] / g["total_sales"].where(g["total_sales"] > 0)
    num = g.select_dtypes("number").columns
    g[num] = g[num].round(2)
    return g.sort_values("order_month").reset_index(drop=True)


def yearly_table(df: pd.DataFrame) -> pd.DataFrame:
    g = summarise(df, "year").sort_values("year").reset_index(drop=True)
    g["sales_growth_pct"] = (100 * g["total_sales"].pct_change()).round(2)
    g["profit_growth_pct"] = (100 * g["total_profit"].pct_change()).round(2)
    return g


def seasonality_table(monthly: pd.DataFrame) -> pd.DataFrame:
    """Average sales per calendar month over COMPLETE years only (index 1.0 = average month)."""
    cols = ["month", "month_name", "avg_monthly_sales", "seasonal_index", "years_in_top3", "years_used"]
    counts = monthly.groupby("year")["month"].nunique()
    full_years = counts[counts == 12].index.tolist()
    if not full_years:
        return pd.DataFrame(columns=cols)
    pivot = monthly[monthly["year"].isin(full_years)].pivot(index="month", columns="year", values="total_sales")
    avg = pivot.mean(axis=1)
    top3 = pivot.apply(lambda col: col.rank(ascending=False) <= 3).sum(axis=1)
    return pd.DataFrame({
        "month": avg.index, "month_name": [calendar.month_name[m] for m in avg.index],
        "avg_monthly_sales": avg.round(2).values, "seasonal_index": (avg / avg.mean()).round(3).values,
        "years_in_top3": top3.values, "years_used": len(full_years),
    })


def quarterly_table(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(["year", "quarter"]).agg(total_sales=("sales", "sum"), total_profit=("profit", "sum")).reset_index()
    g["profit_margin_pct"] = 100 * g["total_profit"] / g["total_sales"].where(g["total_sales"] > 0)
    return g.round(2)


def discount_band_table(df: pd.DataFrame) -> pd.DataFrame:
    band = pd.cut(df["discount"].round(4), bins=DISCOUNT_BINS, labels=DISCOUNT_LABELS)
    g = df.assign(discount_band=band).groupby("discount_band", observed=True).agg(
        order_lines=("order_id", "size"), total_sales=("sales", "sum"), total_profit=("profit", "sum"),
        avg_line_profit=("profit", "mean"), loss_line_pct=("is_loss_making", lambda s: 100 * s.mean()),
    ).reset_index()
    g["profit_margin_pct"] = 100 * g["total_profit"] / g["total_sales"].where(g["total_sales"] > 0)
    g["discount_band"] = g["discount_band"].astype(str)
    return g.round(2)


def discount_correlation_table(df: pd.DataFrame) -> pd.DataFrame:
    m = df[["discount", "profit_margin"]].dropna()
    rows = []
    for method in ("pearson", "spearman"):
        rows.append({"pair": "discount vs profit", "method": method,
                     "coefficient": round(df["discount"].corr(df["profit"], method=method), 4)})
        rows.append({"pair": "discount vs profit_margin", "method": method,
                     "coefficient": round(m["discount"].corr(m["profit_margin"], method=method), 4)})
    return pd.DataFrame(rows)


def distribution_stats(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for col in ("sales", "profit"):
        s = df[col]
        q1, q3 = s.quantile(0.25), s.quantile(0.75)
        iqr = q3 - q1
        rows.append({
            "column": col, "count": len(s), "mean": s.mean(), "median": s.median(), "std": s.std(),
            "min": s.min(), "p1": s.quantile(0.01), "p5": s.quantile(0.05), "p25": q1, "p75": q3,
            "p95": s.quantile(0.95), "p99": s.quantile(0.99), "max": s.max(), "skewness": s.skew(),
            "pct_negative": 100 * (s < 0).mean(),
            "iqr_outliers": int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum()),
        })
    return pd.DataFrame(rows).round(2)


def build_tables(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    monthly = monthly_table(df)
    products = product_summary(df)
    return {
        "category": summarise(df, "category").sort_values("total_sales", ascending=False).reset_index(drop=True),
        "region": summarise(df, "region").sort_values("total_sales", ascending=False).reset_index(drop=True),
        "segment": summarise(df, "customer_segment").sort_values("total_sales", ascending=False).reset_index(drop=True),
        "subcategory": summarise(df, ["category", "sub_category"]).sort_values("total_profit", ascending=False).reset_index(drop=True),
        "monthly": monthly,
        "yearly": yearly_table(df),
        "quarterly": quarterly_table(df),
        "seasonality": seasonality_table(monthly),
        "top_products": products.sort_values("total_sales", ascending=False).head(10).reset_index(drop=True),
        "low_profit_products": products[products["total_profit"] < 0].sort_values("total_profit").head(10).reset_index(drop=True),
        "discount_bands": discount_band_table(df),
        "discount_correlation": discount_correlation_table(df),
        "distribution_stats": distribution_stats(df),
        "_all_products": products,          # used for the findings only, not saved
    }


# ------------------------------------------------------------------ charts
def make_charts(df: pd.DataFrame, t: dict[str, pd.DataFrame], charts_dir: Path) -> list[Path]:
    P = lambda key: Path(charts_dir) / CHART_FILES[key]      # noqa: E731
    paths: list[Path] = []

    # 1. monthly trend
    m = t["monthly"]
    fig, ax = plt.subplots(figsize=(11, 5.5))
    ax.plot(m["order_month"], m["total_sales"], marker="o", ms=4, color=BLUE, label="Monthly sales")
    if len(m) >= 12:
        ax.plot(m["order_month"], m["total_sales"].rolling(12).mean(), color=RED, lw=2, ls="--",
                label="12-month moving average")
    ax.yaxis.set_major_formatter(FuncFormatter(money))
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_title("Monthly sales trend", fontsize=13, fontweight="bold")
    ax.set_xlabel("Order month")
    ax.set_ylabel("Sales (USD)")
    ax.legend()
    paths.append(save_fig(fig, P("monthly_trend")))

    # 2-7. category / region / segment
    paths.append(bar_chart(t["category"], "category", "total_sales", "Sales by product category", P("category_sales"),
                           xlabel="Category", ylabel="Sales (USD)"))
    paths.append(bar_chart(t["category"].sort_values("total_profit", ascending=False), "category", "total_profit",
                           "Profit by product category", P("category_profit"), colour_by_sign=True,
                           xlabel="Category", ylabel="Profit (USD)"))
    paths.append(bar_chart(t["region"], "region", "total_sales", "Sales by region", P("region_sales"),
                           horizontal=True, xlabel="Sales (USD)"))
    paths.append(bar_chart(t["region"].sort_values("total_profit", ascending=False), "region", "total_profit",
                           "Profit by region", P("region_profit"), horizontal=True, colour_by_sign=True,
                           xlabel="Profit (USD)"))
    paths.append(bar_chart(t["segment"], "customer_segment", "total_sales", "Sales by customer segment",
                           P("segment_sales"), xlabel="Customer segment", ylabel="Sales (USD)"))
    paths.append(bar_chart(t["segment"].sort_values("total_profit", ascending=False), "customer_segment",
                           "total_profit", "Profit by customer segment", P("segment_profit"),
                           colour_by_sign=True, xlabel="Customer segment", ylabel="Profit (USD)"))

    # 8. top products
    paths.append(bar_chart(t["top_products"], "product_name", "total_sales", "Top 10 products by sales",
                           P("top_products"), horizontal=True, xlabel="Sales (USD)"))

    # 9. discount vs profit scatter
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.scatter(df["discount"] * 100, df["profit"], s=6, alpha=0.12, color=BLUE, rasterized=True)
    means = df.groupby(df["discount"].round(2))["profit"].mean()
    ax.plot(means.index * 100, means.values, "o-", color=RED, lw=2, label="Average profit at each discount level")
    ax.axhline(0, color="black", lw=0.8)
    lo, hi = df["profit"].quantile([0.005, 0.995])
    ax.set_ylim(lo, hi)
    ax.yaxis.set_major_formatter(FuncFormatter(money))
    ax.set_title("Discount vs profit (each dot is one order line)", fontsize=13, fontweight="bold")
    ax.set_xlabel("Discount (%)")
    ax.set_ylabel("Profit per order line (USD)")
    ax.legend(loc="upper right")
    fig.text(0.5, 0.01, "Shows association only. It does not prove that discounts cause lower profit. "
             "Axis trimmed to the 0.5th-99.5th percentile.", ha="center", fontsize=8.5, color="#444")
    paths.append(save_fig(fig, P("discount_scatter"), rect=[0, 0.04, 1, 1]))

    # 10. sales distribution (log scale because it is heavily skewed)
    s = df.loc[df["sales"] > 0, "sales"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.hist(s, bins=np.logspace(np.log10(s.min()), np.log10(s.max()), 50), color=BLUE, edgecolor="white")
    ax.set_xscale("log")
    ax.axvline(s.median(), color=RED, ls="--", lw=2, label=f"Median {usd(s.median())}")
    ax.set_title("Distribution of sales per order line", fontsize=13, fontweight="bold")
    ax.set_xlabel("Sales per order line (USD, log scale)")
    ax.set_ylabel("Number of order lines")
    ax.legend()
    paths.append(save_fig(fig, P("sales_distribution")))

    # 11. profit distribution (trimmed to 1st-99th percentile for readability)
    lo, hi = df["profit"].quantile([0.01, 0.99])
    outside = int(((df["profit"] < lo) | (df["profit"] > hi)).sum())
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.hist(df["profit"], bins=60, range=(lo, hi), color=BLUE, edgecolor="white")
    ax.axvline(0, color="black", lw=1)
    ax.axvline(df["profit"].median(), color=RED, ls="--", lw=2, label=f"Median {usd(df['profit'].median())}")
    ax.set_title("Distribution of profit per order line", fontsize=13, fontweight="bold")
    ax.set_xlabel(f"Profit per order line (USD), 1st-99th percentile shown ({outside:,} extreme lines not shown)")
    ax.set_ylabel("Number of order lines")
    ax.legend()
    paths.append(save_fig(fig, P("profit_distribution")))

    # 12. quarterly sales by year
    q = t["quarterly"].pivot(index="quarter", columns="year", values="total_sales")
    fig, ax = plt.subplots(figsize=(9, 5.5))
    q.plot(kind="bar", ax=ax, width=0.8, colormap="Blues")
    ax.yaxis.set_major_formatter(FuncFormatter(money))
    plt.setp(ax.get_xticklabels(), rotation=0)
    ax.set_title("Quarterly sales by year", fontsize=13, fontweight="bold")
    ax.set_xlabel("Quarter")
    ax.set_ylabel("Sales (USD)")
    ax.legend(title="Year")
    paths.append(save_fig(fig, P("quarterly")))

    # 13. sub-category profit
    sub = t["subcategory"].copy()
    paths.append(bar_chart(sub, "sub_category", "total_profit", "Profit by sub-category", P("subcategory_profit"),
                           horizontal=True, colour_by_sign=True, xlabel="Profit (USD)"))

    # 14. monthly sales by year (seasonal pattern)
    piv = t["monthly"].pivot(index="month", columns="year", values="total_sales")
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for year in piv.columns:
        ax.plot(piv.index, piv[year], marker="o", label=str(year))
    ax.set_xticks(range(1, 13))
    ax.set_xticklabels([calendar.month_abbr[i] for i in range(1, 13)])
    ax.yaxis.set_major_formatter(FuncFormatter(money))
    ax.set_title("Monthly sales by year (seasonal pattern)", fontsize=13, fontweight="bold")
    ax.set_xlabel("Month")
    ax.set_ylabel("Sales (USD)")
    ax.legend(title="Year")
    paths.append(save_fig(fig, P("seasonality")))

    # 15. loss-making products
    if not t["low_profit_products"].empty:
        paths.append(bar_chart(t["low_profit_products"], "product_name", "total_profit",
                               "Top 10 loss-making products (total profit)", P("loss_products"), horizontal=True,
                               colour_by_sign=True, xlabel="Total profit (USD)"))
    else:
        fig, ax = plt.subplots(figsize=(8, 3))
        ax.text(0.5, 0.5, "No product has a negative total profit", ha="center", va="center", fontsize=13)
        ax.axis("off")
        paths.append(save_fig(fig, P("loss_products")))

    # 16. profit margin by discount band
    d = t["discount_bands"]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    bars = ax.bar(d["discount_band"], d["profit_margin_pct"], color=[GREEN if v >= 0 else RED for v in d["profit_margin_pct"]])
    ax.bar_label(bars, labels=[f"{v:.1f}%" for v in d["profit_margin_pct"]], padding=3, fontsize=9)
    ax.axhline(0, color="black", lw=0.8)
    ax.margins(y=0.15)
    ax.set_title("Profit margin by discount band", fontsize=13, fontweight="bold")
    ax.set_xlabel("Discount band")
    ax.set_ylabel("Profit margin (% of sales)")
    paths.append(save_fig(fig, P("discount_bands")))
    return paths


# ---------------------------------------------------------------- findings
def _rank_text(df: pd.DataFrame, label: str, value: str, n: int = 3, money_fmt=usd) -> str:
    return ", ".join(f"{r[label]} ({money_fmt(r[value])})" for _, r in df.head(n).iterrows())


def build_findings(df: pd.DataFrame, t: dict[str, pd.DataFrame]) -> str:
    """Write the answers to the 12 business questions from the calculated tables."""
    total_sales, total_profit = df["sales"].sum(), df["profit"].sum()
    cat, reg, seg, sub = t["category"], t["region"], t["segment"], t["subcategory"]
    out: list[str] = [
        "# Exploratory Data Analysis - Findings",
        "",
        f"*Generated automatically from {len(df):,} cleaned order lines "
        f"({df['order_date'].min():%d %b %Y} to {df['order_date'].max():%d %b %Y}). Amounts are in USD. "
        f"Total sales {usd(total_sales)}, total profit {usd(total_profit)} "
        f"(margin {pct(100 * total_profit / total_sales)}).*",
        "",
    ]

    def q(n: int, text: str, body: list[str]) -> None:
        out.extend([f"## Q{n}. {text}", ""])
        for paragraph in body:                 # blank line between paragraphs so Markdown keeps them apart
            out.extend([paragraph, ""])

    # Q1 / Q2 category
    top_rev = cat.iloc[0]
    by_profit = cat.sort_values("total_profit", ascending=False).iloc[0]
    margin_hi = cat.sort_values("profit_margin_pct", ascending=False).iloc[0]
    margin_lo = cat.sort_values("profit_margin_pct").iloc[0]
    q(1, "Which product category generates the highest revenue?", [
        f"**{top_rev['category']}** generates the highest revenue: {usd(top_rev['total_sales'])} "
        f"({pct(top_rev['sales_share_pct'])} of sales).",
        f"Ranking: {_rank_text(cat, 'category', 'total_sales')}."])
    same = by_profit["category"] == top_rev["category"]
    q(2, "Which category generates the highest profit?", [
        f"**{by_profit['category']}** generates the highest profit: {usd(by_profit['total_profit'])} "
        f"({pct(by_profit['profit_share_pct'])} of profit)"
        + (", the same category that leads in revenue." if same else
           f", which is a different category from the revenue leader ({top_rev['category']}). "
           "High revenue does not guarantee high profit."),
        f"Profit margins range from {pct(margin_lo['profit_margin_pct'])} ({margin_lo['category']}) to "
        f"{pct(margin_hi['profit_margin_pct'])} ({margin_hi['category']})."])

    # Q3 / Q4 region
    r_sales = reg.iloc[0]
    r_profit = reg.sort_values("total_profit", ascending=False).iloc[0]
    r_lo = reg.sort_values("profit_margin_pct").iloc[0]
    r_hi = reg.sort_values("profit_margin_pct", ascending=False).iloc[0]
    negative_regions = reg.loc[reg["total_profit"] < 0, "region"].tolist()
    q(3, "Which region contributes the most sales?", [
        f"**{r_sales['region']}** contributes the most sales: {usd(r_sales['total_sales'])} "
        f"({pct(r_sales['sales_share_pct'])} of sales).",
        f"Top three: {_rank_text(reg, 'region', 'total_sales')}. The dataset has {len(reg)} region labels."])
    q(4, "Which region contributes the most profit?", [
        f"**{r_profit['region']}** contributes the most profit: {usd(r_profit['total_profit'])} "
        f"({pct(r_profit['profit_share_pct'])} of profit).",
        f"Highest margin: {r_hi['region']} ({pct(r_hi['profit_margin_pct'])}). "
        f"Lowest margin: {r_lo['region']} ({pct(r_lo['profit_margin_pct'])}).",
        ("Regions with negative total profit: " + ", ".join(negative_regions) + ".") if negative_regions
        else "No region has negative total profit."])

    # Q5 segment
    s_top = seg.iloc[0]
    q(5, "Which customer segment generates the most revenue?", [
        f"**{s_top['customer_segment']}** generates the most revenue: {usd(s_top['total_sales'])} "
        f"({pct(s_top['sales_share_pct'])} of sales).",
        "Profit margins by segment: " + ", ".join(
            f"{r['customer_segment']} {pct(r['profit_margin_pct'])}" for _, r in seg.iterrows()) + ".",
        "These are the segment labels supplied in the dataset, not the K-Means clusters built later."])

    # Q6 month/year
    yr, mo = t["yearly"], t["monthly"]
    best_m, worst_m = mo.sort_values("total_sales", ascending=False).iloc[0], mo.sort_values("total_sales").iloc[0]
    year_text = []
    for _, r in yr.iterrows():
        g = "" if pd.isna(r["sales_growth_pct"]) else f", {r['sales_growth_pct']:+.1f}% vs previous year"
        year_text.append(f"{int(r['year'])}: {usd(r['total_sales'])}{g}")
    q(6, "How do sales change by month and year?", [
        "Yearly sales - " + "; ".join(year_text) + ".",
        f"Highest month: {calendar.month_name[int(best_m['month'])]} {int(best_m['year'])} "
        f"({usd(best_m['total_sales'])}). Lowest month: {calendar.month_name[int(worst_m['month'])]} "
        f"{int(worst_m['year'])} ({usd(worst_m['total_sales'])})."])

    # Q7 seasonality
    se = t["seasonality"]
    if se.empty:
        body7 = ["Seasonality could not be measured because no calendar year has all 12 months."]
    else:
        n_years = int(se["years_used"].iloc[0])
        ranked = se.sort_values("seasonal_index", ascending=False)
        need = int(np.ceil(0.75 * n_years))
        steady = se.loc[se["years_in_top3"] >= need, "month_name"].tolist()
        body7 = [
            f"Using {n_years} complete years, the strongest months (seasonal index, 1.00 = average month) are "
            + ", ".join(f"{r['month_name']} ({r['seasonal_index']:.2f})" for _, r in ranked.head(3).iterrows())
            + "; the weakest are "
            + ", ".join(f"{r['month_name']} ({r['seasonal_index']:.2f})" for _, r in ranked.tail(3).iterrows()) + ".",
            ("Months that ranked in the top three in at least " f"{need} of {n_years} years: {', '.join(steady)}. "
             "This suggests a repeating pattern.") if steady else
            f"No month ranked in the top three in at least {need} of {n_years} years, so the seasonal pattern is weak.",
            f"With only {n_years} years of history, treat this as indicative rather than proven."]
    q(7, "Are seasonal patterns visible in the available period?", body7)

    # Q8 / Q9 products
    prods, top = t["_all_products"], t["top_products"]
    top_share = 100 * top["total_sales"].sum() / total_sales
    q(8, "Which products have the highest sales?", [
        "Top 5: " + "; ".join(f"{r['product_name']} ({usd(r['total_sales'])}, profit {usd(r['total_profit'])})"
                              for _, r in top.head(5).iterrows()) + ".",
        f"The top 10 products together account for {pct(top_share)} of total sales.",
        f"Caution: these products have between {int(top['order_lines'].min())} and {int(top['order_lines'].max())} "
        "order lines each, so a few large orders drive their rank."])
    neg = prods[prods["total_profit"] < 0]
    low = t["low_profit_products"]
    body9 = [f"{len(neg):,} of {len(prods):,} products ({pct(100 * len(neg) / len(prods))}) have negative total profit, "
             f"losing {usd(-neg['total_profit'].sum())} in total."] if len(neg) else \
        ["No product has negative total profit."]
    if len(low):
        body9.append("Largest losses: " + "; ".join(
            f"{r['product_name']} ({usd(r['total_profit'])}, avg discount {pct(100 * r['avg_discount'])})"
            for _, r in low.head(5).iterrows()) + ".")
        body9.append("Check discounts and costs for these products before deciding to stop selling them.")
    q(9, "Which products have low or negative profit?", body9)

    # Q10 discount
    corr, bands = t["discount_correlation"], t["discount_bands"]
    c = corr.set_index(["pair", "method"])["coefficient"]
    loss_bands = bands.loc[bands["total_profit"] < 0, "discount_band"].tolist()
    first, last = bands.iloc[0], bands.iloc[-1]
    q(10, "How does discounting relate to profit?", [
        f"Correlation between discount and profit margin: Pearson {c[('discount vs profit_margin', 'pearson')]:.2f}, "
        f"Spearman {c[('discount vs profit_margin', 'spearman')]:.2f}. "
        f"Between discount and profit in USD: Pearson {c[('discount vs profit', 'pearson')]:.2f}, "
        f"Spearman {c[('discount vs profit', 'spearman')]:.2f}.",
        f"Margin in the '{first['discount_band']}' band is {pct(first['profit_margin_pct'])} versus "
        f"{pct(last['profit_margin_pct'])} in the '{last['discount_band']}' band.",
        ("Discount bands with negative total profit: " + ", ".join(loss_bands) + ".") if loss_bands
        else "No discount band has negative total profit.",
        "**Correlation is not causation.** Discounts may be given on products or orders that were already "
        "low-margin, so this shows an association. Investigate the discount policy rather than assuming discounts "
        "alone caused the lower profit."])

    # Q11 distribution
    ds = t["distribution_stats"].set_index("column")
    q(11, "What is the distribution of sales and profit?", [
        f"Sales per order line: median {usd(ds.loc['sales', 'median'])}, mean {usd(ds.loc['sales', 'mean'])}, "
        f"99th percentile {usd(ds.loc['sales', 'p99'])}, maximum {usd(ds.loc['sales', 'max'])} "
        f"(skewness {ds.loc['sales', 'skewness']:.1f}). "
        + ("The mean is well above the median, so a few large orders pull the average up."
           if ds.loc['sales', 'mean'] > 1.5 * ds.loc['sales', 'median'] else "The mean is close to the median."),
        f"Profit per order line: median {usd(ds.loc['profit', 'median'])}, mean {usd(ds.loc['profit', 'mean'])}, "
        f"1st percentile {usd(ds.loc['profit', 'p1'])}, 99th percentile {usd(ds.loc['profit', 'p99'])}. "
        f"{pct(ds.loc['profit', 'pct_negative'])} of order lines are loss-making.",
        f"{int(ds.loc['sales', 'iqr_outliers']):,} sales values and {int(ds.loc['profit', 'iqr_outliers']):,} profit values "
        "fall outside the 1.5 x IQR fences; they were kept because they are real orders."])

    # Q12 sub-category
    best, worst = sub.head(3), sub.sort_values("total_profit").head(3)
    neg_sub = sub.loc[sub["total_profit"] < 0, "sub_category"].tolist()
    q(12, "Which sub-categories perform well or poorly?", [
        "Best by profit: " + _rank_text(best, "sub_category", "total_profit") + ".",
        "Weakest by profit: " + _rank_text(worst, "sub_category", "total_profit") + ".",
        ("Sub-categories with negative total profit: " + ", ".join(neg_sub) + ".") if neg_sub
        else "No sub-category has negative total profit."])

    out.extend([
        "## Limitations", "",
        "- Findings describe this dataset only; they are not proof of cause and effect.",
        "- Region and segment are labels supplied by the dataset.",
        "- Product rankings can rest on few order lines, so check volumes before acting.", ""])
    return "\n".join(out)


# --------------------------------------------------------------------- run
def run_eda(df: pd.DataFrame | None = None, charts_dir: Path = config.CHARTS_DIR,
            tables_dir: Path = config.TABLES_DIR, reports_dir: Path = config.REPORTS_DIR) -> dict:
    if df is None:
        df = load_clean_data()
    missing = [c for c in config.CLEAN_REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Cleaned data is missing columns {missing}. Re-run: python -m src.data_cleaning")
    if df.empty:
        raise ValueError("Cleaned data has no rows.")

    tables = build_tables(df)
    chart_paths = make_charts(df, tables, Path(charts_dir))

    Path(tables_dir).mkdir(parents=True, exist_ok=True)
    table_paths = []
    for name, frame in tables.items():
        if name.startswith("_"):
            continue
        path = Path(tables_dir) / f"eda_{name}.csv"
        frame.to_csv(path, index=False)
        table_paths.append(path)

    Path(reports_dir).mkdir(parents=True, exist_ok=True)
    findings = build_findings(df, tables)
    report_path = Path(reports_dir) / "eda_findings.md"
    report_path.write_text(findings, encoding="utf-8")
    return {"charts": chart_paths, "tables": table_paths, "report": report_path, "findings": findings}


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description="Run the exploratory data analysis.").parse_args(argv)
    config.ensure_directories()
    try:
        result = run_eda()
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(result["findings"])
    print(f"[OK] {len(result['charts'])} charts  -> {config.CHARTS_DIR}")
    print(f"[OK] {len(result['tables'])} tables  -> {config.TABLES_DIR}")
    print(f"[OK] findings report -> {result['report']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
