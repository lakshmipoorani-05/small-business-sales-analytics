"""Customer segmentation with K-Means (behaviour-based, not the dataset's own 'Segment' label).

Run from the project root (after `python -m src.data_cleaning`):
    python -m src.segmentation

Method
1. Aggregate order lines to one row per customer (total sales/profit/quantity, orders, average order
   value, average discount and recency = days since the customer's last order).
2. Reduce skew with a signed log transform, then scale every feature (K-Means uses distances, so a
   feature measured in dollars would otherwise dominate one measured as a fraction).
3. Try k = 2..8, record inertia (elbow) and silhouette score, choose k between 3 and 6 by silhouette.
4. Fit K-Means, number clusters 1..k by median spend, label each cluster ONLY from its measured numbers.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt                       # noqa: E402
import numpy as np                                    # noqa: E402
import pandas as pd                                   # noqa: E402
import seaborn as sns                                 # noqa: E402
from matplotlib.ticker import FuncFormatter           # noqa: E402
from sklearn.cluster import KMeans                    # noqa: E402
from sklearn.decomposition import PCA                 # noqa: E402
from sklearn.metrics import adjusted_rand_score, silhouette_score  # noqa: E402
from sklearn.preprocessing import StandardScaler      # noqa: E402

from src import config                                # noqa: E402
from src.data_cleaning import load_clean_data         # noqa: E402
from src.eda import BLUE, money, save_fig, usd        # noqa: E402

FEATURES = ["total_sales", "total_profit", "total_quantity", "n_orders", "avg_order_value",
            "avg_discount", "recency_days"]
LOG_FEATURES = [f for f in FEATURES if f != "avg_discount"]       # discount is already a 0-1 fraction
REQUIRED_COLUMNS = ["customer_id", "order_id", "order_date", "sales", "profit", "quantity", "discount"]
MIN_CUSTOMERS = 30
K_VALUES = list(range(2, 9))
K_MIN, K_MAX = 3, 6                 # k=2 usually just splits "big" from "small", which is too coarse
STABILITY_SEEDS = (1, 2, 3, 4, 5)
LAPSED_DAYS = 365                   # no order in the last 12 months of the data
HIGH_VALUE_MULTIPLE = 1.5           # cluster median spend >= 1.5 x the all-customer median
LOW_VALUE_MULTIPLE = 0.67           # cluster median spend <= 0.67 x the all-customer median


class InsufficientCustomersError(ValueError):
    """Raised when there are too few customers to cluster."""


# ------------------------------------------------------------ customer table
def check_customer_identifiers(df: pd.DataFrame) -> dict:
    """Confirm customer-level analysis is valid. Raises ValueError when it is not."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Cleaned data is missing columns {missing}. Re-run: python -m src.data_cleaning")
    if df.empty:
        raise ValueError("Cleaned data has no rows.")
    if df["customer_id"].isna().any():
        raise ValueError("Some rows have no customer_id, so customer-level analysis is not reliable.")
    n_customers = df["customer_id"].nunique()
    if n_customers < MIN_CUSTOMERS:
        raise InsufficientCustomersError(
            f"Only {n_customers} customers; at least {MIN_CUSTOMERS} are needed for clustering.")
    orders_per_customer = df.groupby("customer_id")["order_id"].nunique()
    single_pct = 100 * (orders_per_customer == 1).mean()
    warnings = []
    if single_pct >= 80:
        warnings.append(f"{single_pct:.0f}% of customers placed only one order, so behaviour differences are weak.")
    return {"customers": int(n_customers), "order_lines": len(df), "median_orders_per_customer":
            float(orders_per_customer.median()), "single_order_customers_pct": float(single_pct), "warnings": warnings}


def customer_features(df: pd.DataFrame, reference_date: pd.Timestamp | None = None) -> pd.DataFrame:
    """One row per customer. Recency is measured from the day after the last order in the data."""
    ref = reference_date if reference_date is not None else df["order_date"].max() + pd.Timedelta(days=1)
    g = df.groupby("customer_id")
    feat = g.agg(total_sales=("sales", "sum"), total_profit=("profit", "sum"), total_quantity=("quantity", "sum"),
                 n_orders=("order_id", "nunique"), avg_discount=("discount", "mean"),
                 first_order=("order_date", "min"), last_order=("order_date", "max"))
    feat["avg_order_value"] = feat["total_sales"] / feat["n_orders"]
    feat["recency_days"] = (ref - feat["last_order"]).dt.days.astype(float)
    if "customer_segment" in df.columns:
        feat["dataset_segment"] = g["customer_segment"].agg(lambda s: s.mode().iloc[0])
    if "customer_name" in df.columns:
        feat["customer_name"] = g["customer_name"].first()
    return feat.reset_index()


# ------------------------------------------------------------ preprocessing
def signed_log1p(x):
    """log(1 + |x|) with the original sign, so negative profits are handled."""
    return np.sign(x) * np.log1p(np.abs(x))


def prepare_matrix(features: pd.DataFrame) -> tuple[np.ndarray, StandardScaler]:
    """Log-transform skewed columns, then scale every feature to mean 0 and standard deviation 1."""
    data = features[FEATURES].astype(float).copy()
    for col in LOG_FEATURES:
        data[col] = signed_log1p(data[col])
    if not np.isfinite(data.to_numpy()).all():
        raise ValueError("Customer features contain missing or infinite values; clustering cannot continue.")
    scaler = StandardScaler()
    return scaler.fit_transform(data), scaler


# ------------------------------------------------------------- choosing k
def evaluate_k(X: np.ndarray, k_values=K_VALUES, seed: int = config.RANDOM_SEED) -> pd.DataFrame:
    rows = []
    for k in k_values:
        if k >= len(X):
            continue
        km = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(X)
        rows.append({"k": k, "inertia": float(km.inertia_), "silhouette": float(silhouette_score(X, km.labels_))})
    return pd.DataFrame(rows)


def choose_k(scores: pd.DataFrame, k_min: int = K_MIN, k_max: int = K_MAX) -> int:
    """Highest silhouette within [k_min, k_max] (smaller k wins ties)."""
    pool = scores[(scores["k"] >= k_min) & (scores["k"] <= k_max)]
    if pool.empty:
        pool = scores
    pool = pool.sort_values(["silhouette", "k"], ascending=[False, True])
    return int(pool.iloc[0]["k"])


def fit_clusters(X: np.ndarray, k: int, seed: int = config.RANDOM_SEED) -> np.ndarray:
    return KMeans(n_clusters=k, n_init=10, random_state=seed).fit(X).labels_


def order_clusters(features: pd.DataFrame, raw_labels: np.ndarray) -> np.ndarray:
    """Renumber clusters 1..k so that cluster 1 has the highest median total sales."""
    medians = pd.Series(features["total_sales"].to_numpy()).groupby(raw_labels).median()
    order = medians.sort_values(ascending=False).index.tolist()
    mapping = {raw: new for new, raw in enumerate(order, start=1)}
    return np.array([mapping[x] for x in raw_labels])


def stability(X: np.ndarray, base_labels: np.ndarray, k: int) -> dict:
    """Agreement (adjusted Rand index, 1 = identical) between the final clusters and other random starts."""
    scores = [adjusted_rand_score(base_labels, fit_clusters(X, k, seed)) for seed in STABILITY_SEEDS]
    return {"mean_ari": float(np.mean(scores)), "min_ari": float(np.min(scores)), "runs": len(scores)}


# ----------------------------------------------------------- interpretation
def cluster_profile(features: pd.DataFrame) -> pd.DataFrame:
    total_sales, total_profit = features["total_sales"].sum(), features["total_profit"].sum()
    g = features.groupby("cluster")
    out = pd.DataFrame({
        "customers": g.size(),
        "median_total_sales": g["total_sales"].median(), "median_total_profit": g["total_profit"].median(),
        "median_total_quantity": g["total_quantity"].median(), "median_n_orders": g["n_orders"].median(),
        "median_avg_order_value": g["avg_order_value"].median(), "median_avg_discount": g["avg_discount"].median(),
        "median_recency_days": g["recency_days"].median(),
        "cluster_sales": g["total_sales"].sum(), "cluster_profit": g["total_profit"].sum(),
    })
    out["customer_share_pct"] = 100 * out["customers"] / len(features)
    out["sales_share_pct"] = 100 * out["cluster_sales"] / total_sales
    out["profit_share_pct"] = 100 * out["cluster_profit"] / total_profit if total_profit else np.nan
    out["profit_margin_pct"] = 100 * out["cluster_profit"] / out["cluster_sales"].where(out["cluster_sales"] > 0)
    return out.reset_index().round(2)


def label_clusters(profile: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
    """Assign descriptive labels from MEASURED statistics only (simple, documented rules).

    1. Lapsed: median recency above LAPSED_DAYS (no order in the last 12 months of the data).
    2. Loss-Making: the cluster's total profit is negative.
    3. Otherwise compare the cluster's median spend with the all-customer median:
       >= 1.5x -> High-Value (the top one) / Above-Average; <= 0.67x with few orders -> Low-Activity;
       anything else -> Regular.
    'At-risk' is never used because that needs evidence about future behaviour.
    """
    overall_sales = features["total_sales"].median()
    overall_orders = features["n_orders"].median()
    labels, reasons = {}, {}
    candidates = profile.sort_values("median_total_sales", ascending=False)
    high_assigned = False
    for _, r in candidates.iterrows():
        cluster = int(r["cluster"])
        ratio = r["median_total_sales"] / overall_sales if overall_sales else np.nan
        facts = (f"median spend {usd(r['median_total_sales'])} ({ratio:.1f}x the all-customer median), "
                 f"median {r['median_n_orders']:.0f} orders (all-customer median {overall_orders:.0f}), "
                 f"last order a median {r['median_recency_days']:.0f} days before the end of the data")
        cluster_profit = float(r["cluster_profit"]) if "cluster_profit" in r.index else 0.0
        loss_note = f"; the cluster's total profit is negative ({usd(cluster_profit)})" if cluster_profit < 0 else ""
        if r["median_recency_days"] > LAPSED_DAYS:
            label, why = "Lapsed Customers", f"{facts}; more than {LAPSED_DAYS} days is treated as lapsed{loss_note}"
        elif cluster_profit < 0:
            label, why = "Loss-Making Customers", f"{facts}{loss_note}"
        elif ratio >= HIGH_VALUE_MULTIPLE and not high_assigned:
            label, why, high_assigned = "High-Value Customers", f"{facts}; spend is at least {HIGH_VALUE_MULTIPLE}x the median", True
        elif ratio >= HIGH_VALUE_MULTIPLE:
            label, why = "Above-Average Customers", f"{facts}; spend is at least {HIGH_VALUE_MULTIPLE}x the median"
        elif ratio <= LOW_VALUE_MULTIPLE and r["median_n_orders"] <= overall_orders:
            label, why = "Low-Activity Customers", f"{facts}; low spend and no more orders than the median customer"
        else:
            label, why = "Regular Customers", f"{facts}; close to the typical customer"
        labels[cluster], reasons[cluster] = label, why
    counts = pd.Series(labels).value_counts()
    for cluster, label in list(labels.items()):                 # make labels unique when two clusters share one
        if counts[label] > 1:
            labels[cluster] = f"{label} (Cluster {cluster})"
    out = profile.copy()
    out["segment_label"] = out["cluster"].astype(int).map(labels)
    out["label_reason"] = out["cluster"].astype(int).map(reasons)
    return out


# ------------------------------------------------------------------ charts
def _palette(k: int) -> list:
    return sns.color_palette("tab10", k)


def chart_elbow(scores: pd.DataFrame, chosen_k: int, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(scores["k"], scores["inertia"], marker="o", color=BLUE, lw=2)
    ax.axvline(chosen_k, color="#e63946", ls="--", label=f"Chosen k = {chosen_k}")
    ax.set_title("Elbow method: inertia for each number of clusters", fontsize=13, fontweight="bold")
    ax.set_xlabel("Number of clusters (k)")
    ax.set_ylabel("Inertia (lower = tighter clusters)")
    ax.legend()
    return save_fig(fig, path)


def chart_silhouette(scores: pd.DataFrame, chosen_k: int, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 5))
    colours = ["#e63946" if k == chosen_k else BLUE for k in scores["k"]]
    bars = ax.bar(scores["k"].astype(str), scores["silhouette"], color=colours)
    ax.bar_label(bars, labels=[f"{v:.3f}" for v in scores["silhouette"]], padding=3, fontsize=9)
    ax.margins(y=0.15)
    ax.set_title("Silhouette score for each number of clusters", fontsize=13, fontweight="bold")
    ax.set_xlabel("Number of clusters (k); red = chosen")
    ax.set_ylabel("Silhouette score (higher = better separated)")
    return save_fig(fig, path)


def chart_distribution(profile: pd.DataFrame, path: Path) -> Path:
    colours = _palette(len(profile))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    labels = [f"{r['cluster']}. {r['segment_label']}" for _, r in profile.iterrows()]
    bars = ax.bar(labels, profile["customers"], color=colours)
    ax.bar_label(bars, labels=[f"{int(r['customers'])} ({r['customer_share_pct']:.0f}%)" for _, r in profile.iterrows()],
                 padding=3, fontsize=9)
    ax.margins(y=0.15)
    ax.grid(axis="x", visible=False)
    plt.setp(ax.get_xticklabels(), rotation=15, ha="right")
    ax.set_title("Customers in each cluster", fontsize=13, fontweight="bold")
    ax.set_ylabel("Number of customers")
    return save_fig(fig, path)


def chart_comparison(profile: pd.DataFrame, path: Path) -> Path:
    panels = [("median_total_sales", "Median total sales (USD)", money), ("median_total_profit", "Median total profit (USD)", money),
              ("median_n_orders", "Median number of orders", lambda v, _=None: f"{v:.0f}"),
              ("median_avg_order_value", "Median average order value (USD)", money),
              ("median_avg_discount", "Median average discount", lambda v, _=None: f"{100 * v:.1f}%"),
              ("median_recency_days", "Median days since last order", lambda v, _=None: f"{v:.0f}")]
    colours = _palette(len(profile))
    fig, axes = plt.subplots(2, 3, figsize=(13, 7.5))
    for ax, (col, title, fmt) in zip(axes.ravel(), panels):
        bars = ax.bar(profile["cluster"].astype(str), profile[col], color=colours)
        ax.bar_label(bars, labels=[fmt(v) for v in profile[col]], padding=2, fontsize=8)
        ax.margins(y=0.18)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _p, f=fmt: f(v)))
        ax.grid(axis="x", visible=False)
        ax.set_title(title, fontsize=10, fontweight="bold")
        ax.set_xlabel("Cluster")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in colours]
    fig.legend(handles, [f"{r['cluster']} = {r['segment_label']}" for _, r in profile.iterrows()],
               loc="lower center", ncol=min(len(profile), 3), fontsize=9, frameon=False)
    fig.suptitle("Cluster comparison (medians)", fontsize=14, fontweight="bold")
    return save_fig(fig, path, rect=[0, 0.07, 1, 0.96])


def chart_cluster_map(X: np.ndarray, clusters: np.ndarray, profile: pd.DataFrame, path: Path) -> Path:
    pca = PCA(n_components=2, random_state=config.RANDOM_SEED)
    pts = pca.fit_transform(X)
    colours = _palette(len(profile))
    fig, ax = plt.subplots(figsize=(9, 6.5))
    for i, (_, r) in enumerate(profile.iterrows()):
        mask = clusters == r["cluster"]
        ax.scatter(pts[mask, 0], pts[mask, 1], s=18, alpha=0.7, color=colours[i], label=f"{r['cluster']}. {r['segment_label']}")
    ax.set_title("Customer clusters (2-D view of the scaled features)", fontsize=13, fontweight="bold")
    ax.set_xlabel(f"Component 1 ({100 * pca.explained_variance_ratio_[0]:.0f}% of variation)")
    ax.set_ylabel(f"Component 2 ({100 * pca.explained_variance_ratio_[1]:.0f}% of variation)")
    ax.legend(fontsize=9)
    fig.text(0.5, 0.005, "PCA is used only to draw the picture; the clusters were found in the full feature space.",
             ha="center", fontsize=8.5, color="#444")
    return save_fig(fig, path, rect=[0, 0.03, 1, 1])


# ------------------------------------------------------------------ report
def _highlights(profile: pd.DataFrame) -> list[str]:
    """Key facts read straight from the cluster table."""
    top = profile.sort_values("sales_share_pct", ascending=False).iloc[0]
    out = ["### Highlights", "",
           f"- **{top['segment_label']}** is {top['customer_share_pct']:.0f}% of customers but {top['sales_share_pct']:.1f}% "
           f"of sales and {top['profit_share_pct']:.1f}% of profit."]
    best = profile.sort_values("profit_margin_pct", ascending=False).iloc[0]
    worst = profile.sort_values("profit_margin_pct").iloc[0]
    if best["cluster"] != worst["cluster"]:
        out.append(f"- Highest margin: {best['segment_label']} ({best['profit_margin_pct']:.1f}%); lowest margin: "
                   f"{worst['segment_label']} ({worst['profit_margin_pct']:.1f}%).")
    for _, r in profile[profile["cluster_profit"] < 0].iterrows():
        out.append(f"- **{r['segment_label']}** has negative total profit ({usd(r['cluster_profit'])}) on "
                   f"{r['sales_share_pct']:.1f}% of sales. Their median average discount is {100 * r['median_avg_discount']:.1f}% "
                   "(compare with the other clusters in the table; this is an association, not proof of cause).")
    return out


def _silhouette_comment(value: float) -> str:
    """Plain-English reading of the silhouette score (written from the measured value)."""
    if value >= 0.5:
        return "A silhouette above 0.5 means the groups are fairly well separated."
    if value >= 0.25:
        return ("A silhouette between 0.25 and 0.5 means the groups are reasonable but overlap; customer behaviour is "
                "usually a continuum, so treat clusters as practical groupings, not natural categories.")
    return ("A silhouette below 0.25 means the groups overlap a lot; the clusters are weak and should be used with "
            "great caution.")


def build_report(check: dict, features: pd.DataFrame, scores: pd.DataFrame, chosen_k: int, stab: dict,
                 profile: pd.DataFrame, crosstab: pd.DataFrame | None) -> str:
    best_overall = scores.sort_values("silhouette", ascending=False).iloc[0]
    chosen = scores[scores["k"] == chosen_k].iloc[0]
    lines = [
        "# Customer Segmentation (K-Means) - Findings", "",
        f"*Generated automatically from {check['customers']:,} customers and {check['order_lines']:,} order lines.*", "",
        "## Is customer-level analysis valid?", "",
        f"Every row has a customer_id; {check['customers']:,} distinct customers; the median customer placed "
        f"{check['median_orders_per_customer']:.0f} orders, and {check['single_order_customers_pct']:.1f}% placed only one.",
        *[f"- Warning: {w}" for w in check["warnings"]], "",
        "## Features and preprocessing", "",
        "Per customer: total sales, total profit, total quantity, number of orders, average order value, average discount, "
        f"and recency (days since the last order, measured to {features['last_order'].max() + pd.Timedelta(days=1):%d %b %Y}).",
        "Skewed features were reduced with a signed log transform (profit can be negative), then every feature was scaled "
        "to mean 0 and standard deviation 1. Scaling matters because K-Means groups customers by distance: without it, "
        "dollar amounts would swamp the discount fraction.", "",
        "## Choosing the number of clusters", "",
        "| k | Inertia | Silhouette |", "|---|---|---|",
        *[f"| {int(r['k'])}{' (chosen)' if int(r['k']) == chosen_k else ''} | {r['inertia']:,.0f} | {r['silhouette']:.3f} |"
          for _, r in scores.iterrows()], "",
        f"k = {chosen_k} was chosen: the highest silhouette ({chosen['silhouette']:.3f}) among k = {K_MIN} to {K_MAX}. "
        + (f"The best score overall was k = {int(best_overall['k'])} ({best_overall['silhouette']:.3f}), but that is below the "
           f"minimum of {K_MIN} clusters needed for a useful business split. " if int(best_overall["k"]) != chosen_k else "")
        + _silhouette_comment(float(chosen["silhouette"])), "",
        f"Stability: re-running K-Means from {stab['runs']} other random starts gave an average adjusted Rand index of "
        f"{stab['mean_ari']:.2f} (minimum {stab['min_ari']:.2f}) against the final clusters; 1.00 means identical groups.", "",
        "## Cluster profiles", "",
        "| Cluster | Label | Customers | Share of sales | Share of profit | Profit margin | Median sales | Median orders | Median avg discount | Median days since last order |",
        "|---|---|---|---|---|---|---|---|---|---|",
        *[f"| {r['cluster']} | {r['segment_label']} | {int(r['customers'])} ({r['customer_share_pct']:.0f}%) | "
          f"{r['sales_share_pct']:.1f}% | {r['profit_share_pct']:.1f}% | {r['profit_margin_pct']:.1f}% | "
          f"{usd(r['median_total_sales'])} | {r['median_n_orders']:.0f} | {100 * r['median_avg_discount']:.1f}% | "
          f"{r['median_recency_days']:.0f} |" for _, r in profile.iterrows()], "",
        *_highlights(profile), "",
        "### Why each label was given", "",
        *[f"- **{r['segment_label']}** (cluster {r['cluster']}): {r['label_reason']}." for _, r in profile.iterrows()], "",
        f"Labels come from simple rules on measured values (lapsed = no order in {LAPSED_DAYS}+ days; high-value = median "
        f"spend at least {HIGH_VALUE_MULTIPLE}x the all-customer median; low-activity = at most {LOW_VALUE_MULTIPLE}x with "
        "no more orders than the median). 'At-risk' is never used because that needs evidence about future behaviour.", ""]
    if crosstab is not None:
        lines += ["## Clusters versus the dataset's own 'Segment' column", "",
                  "The dataset labels each customer Consumer, Corporate or Home Office. That is an existing classification, "
                  "not something learned here. The clusters are based on buying behaviour, so the two groupings can differ:", "",
                  "| Cluster label | " + " | ".join(crosstab.columns) + " |",
                  "|---|" + "---|" * len(crosstab.columns),
                  *[f"| {idx} | " + " | ".join(str(int(v)) for v in row) + " |" for idx, row in crosstab.iterrows()], ""]
    lines += ["## Limitations", "",
              "- Clusters describe behaviour in this period only; they are not predictions of future behaviour.",
              "- The data window ends in the last month of the dataset, so 'lapsed' means no order in the final 12 months of that window.",
              "- Labels and thresholds are simple, adjustable rules, not facts about the customers.",
              "- Features exclude product mix, region and channel, which could create different groups.", ""]
    return "\n".join(lines)


# --------------------------------------------------------------------- run
def run_segmentation(df: pd.DataFrame | None = None, tables_dir: Path = config.TABLES_DIR,
                     charts_dir: Path = config.CHARTS_DIR, reports_dir: Path = config.REPORTS_DIR,
                     seed: int = config.RANDOM_SEED) -> dict:
    if df is None:
        df = load_clean_data()
    check = check_customer_identifiers(df)
    features = customer_features(df)
    X, _scaler = prepare_matrix(features)

    scores = evaluate_k(X, K_VALUES, seed)
    chosen_k = choose_k(scores)
    raw = fit_clusters(X, chosen_k, seed)
    clusters = order_clusters(features, raw)
    features["cluster"] = clusters
    stab = stability(X, clusters, chosen_k)

    profile = label_clusters(cluster_profile(features), features)
    features["segment_label"] = features["cluster"].map(profile.set_index("cluster")["segment_label"])
    crosstab = (pd.crosstab(features["segment_label"], features["dataset_segment"])
                if "dataset_segment" in features.columns else None)
    if crosstab is not None:
        crosstab = crosstab.loc[[lbl for lbl in profile["segment_label"] if lbl in crosstab.index]]

    tables_dir, charts_dir, reports_dir = Path(tables_dir), Path(charts_dir), Path(reports_dir)
    for folder in (tables_dir, charts_dir, reports_dir):
        folder.mkdir(parents=True, exist_ok=True)
    files = {
        "customer_segments": tables_dir / "customer_segments.csv",
        "cluster_summary": tables_dir / "cluster_summary.csv",
        "cluster_selection": tables_dir / "cluster_selection.csv",
        "cluster_vs_dataset_segment": tables_dir / "cluster_vs_dataset_segment.csv",
        "elbow": charts_dir / "seg_01_elbow.png", "silhouette": charts_dir / "seg_02_silhouette.png",
        "distribution": charts_dir / "seg_03_cluster_distribution.png",
        "comparison": charts_dir / "seg_04_cluster_comparison.png", "cluster_map": charts_dir / "seg_05_cluster_map.png",
        "report": reports_dir / "segmentation_findings.md",
    }
    out_cols = ["customer_id"] + (["customer_name"] if "customer_name" in features.columns else []) + \
        ["cluster", "segment_label"] + FEATURES + (["dataset_segment"] if "dataset_segment" in features.columns else [])
    customers_out = features[out_cols].sort_values(["cluster", "total_sales"], ascending=[True, False]).round(2)
    customers_out.to_csv(files["customer_segments"], index=False)
    profile.to_csv(files["cluster_summary"], index=False)
    scores.round(4).to_csv(files["cluster_selection"], index=False)
    if crosstab is not None:
        crosstab.to_csv(files["cluster_vs_dataset_segment"])
    chart_elbow(scores, chosen_k, files["elbow"])
    chart_silhouette(scores, chosen_k, files["silhouette"])
    chart_distribution(profile, files["distribution"])
    chart_comparison(profile, files["comparison"])
    chart_cluster_map(X, clusters, profile, files["cluster_map"])
    report = build_report(check, features, scores, chosen_k, stab, profile, crosstab)
    files["report"].write_text(report, encoding="utf-8")
    return {"files": files, "customers": customers_out, "profile": profile, "scores": scores, "chosen_k": chosen_k,
            "stability": stab, "report": report, "check": check}


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description="Segment customers with K-Means.").parse_args(argv)
    config.ensure_directories()
    try:
        result = run_segmentation()
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(result["report"])
    print(f"[OK] Tables -> {config.TABLES_DIR}\n[OK] Charts -> {config.CHARTS_DIR}\n[OK] Report -> {result['files']['report']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
