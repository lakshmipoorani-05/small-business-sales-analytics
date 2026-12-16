"""Phase 4 tests. Small artificial tables, written only to test the code."""
import pandas as pd
import pytest

from src import config
from src.data_cleaning import clean_sales_data
from src.eda import (CHART_FILES, build_findings, build_tables, discount_band_table, run_eda,
                     seasonality_table, usd)
from tests.test_data_cleaning import raw_row

CATS = ["Technology", "Furniture", "Office Supplies"]
SUBS = ["Phones", "Chairs", "Paper", "Binders"]
DISCOUNTS = [0.0, 0.1, 0.2, 0.3, 0.5]


def make_clean(winner: str = "Technology", years=(2012, 2013)) -> pd.DataFrame:
    rows, i = [], 0
    for year in years:
        for month in range(1, 13):
            for k in range(6):
                i += 1
                cat = CATS[(i + k) % 3]
                disc = DISCOUNTS[i % 5]
                boost = 3.0 if cat == winner else 1.0                 # make one category clearly the biggest
                season = 2.0 if month in (11, 12) else 1.0            # November/December are strong
                sales = 100.0 * boost * season * (1 + (i % 4) * 0.2)
                rows.append(raw_row(
                    i, Category=cat, **{"Sub-Category": SUBS[i % 4], "Order Date": f"10-{month:02d}-{year}",
                                         "Product ID": f"P-{i % 8}", "Product Name": f"Prod {i % 8}",
                                         "Order ID": f"O-{i}", "Customer ID": f"C-{i % 7}"},
                    Region=["South", "West", "North"][i % 3], Segment=["Consumer", "Corporate"][i % 2],
                    Sales=sales, Discount=disc, Profit=round(sales * (0.3 - disc), 2), Quantity=1 + i % 3))
    df, _, _ = clean_sales_data(pd.DataFrame(rows))
    return df


@pytest.fixture(scope="module")
def df() -> pd.DataFrame:
    return make_clean()


@pytest.fixture(scope="module")
def tables(df):
    return build_tables(df)


def test_group_tables_add_up_to_totals(df, tables):
    for name in ("category", "region", "segment"):
        assert tables[name]["total_sales"].sum() == pytest.approx(df["sales"].sum(), abs=0.1)
        assert tables[name]["total_profit"].sum() == pytest.approx(df["profit"].sum(), abs=0.1)
        assert tables[name]["sales_share_pct"].sum() == pytest.approx(100, abs=0.1)
    assert tables["category"]["total_sales"].is_monotonic_decreasing


def test_yearly_growth_is_computed(df, tables):
    y = tables["yearly"]
    assert list(y["year"]) == [2012, 2013] and pd.isna(y.loc[0, "sales_growth_pct"])
    expected = 100 * (y.loc[1, "total_sales"] / y.loc[0, "total_sales"] - 1)
    assert y.loc[1, "sales_growth_pct"] == pytest.approx(expected, abs=0.01)


def test_seasonality_uses_complete_years_only(df):
    monthly = build_tables(df)["monthly"]
    se = seasonality_table(monthly)
    assert len(se) == 12 and se["years_used"].iloc[0] == 2
    assert se["seasonal_index"].mean() == pytest.approx(1.0, abs=0.01)
    top = se.sort_values("seasonal_index", ascending=False).head(2)["month"].tolist()
    assert set(top) == {11, 12}
    partial = monthly[~((monthly["year"] == 2013) & (monthly["month"] > 6))]      # 2013 incomplete
    assert seasonality_table(partial)["years_used"].iloc[0] == 1
    assert seasonality_table(partial[partial["year"] == 2013]).empty


def test_discount_bands_cover_every_row(df):
    bands = discount_band_table(df)
    assert bands["order_lines"].sum() == len(df)
    assert bands["total_sales"].sum() == pytest.approx(df["sales"].sum(), abs=0.1)


def test_discount_correlation_values_are_valid(tables):
    c = tables["discount_correlation"]
    assert len(c) == 4 and c["coefficient"].between(-1, 1).all()
    assert (c["coefficient"] < 0).all()          # in this table higher discount means lower margin


def test_distribution_stats(df, tables):
    s = tables["distribution_stats"].set_index("column")
    assert s.loc["sales", "median"] == pytest.approx(df["sales"].median(), abs=0.01)
    assert s.loc["profit", "pct_negative"] == pytest.approx(100 * (df["profit"] < 0).mean(), abs=0.01)


def test_usd_formats_negative_numbers():
    assert usd(1234.5) == "$1,234" or usd(1234.5) == "$1,235"
    assert usd(-890) == "-$890"


def test_findings_answer_all_12_questions(df, tables):
    text = build_findings(df, tables)
    for n in range(1, 13):
        assert f"## Q{n}." in text
    assert "Correlation is not causation" in text


def test_findings_come_from_data_not_hard_coded():
    for winner in ("Technology", "Furniture"):
        d = make_clean(winner=winner)
        text = build_findings(d, build_tables(d))
        q1 = text.split("## Q1.")[1].split("## Q2.")[0]
        assert f"**{winner}** generates the highest revenue" in q1


def test_run_eda_writes_all_charts_tables_and_report(df, tmp_path):
    result = run_eda(df, tmp_path / "charts", tmp_path / "tables", tmp_path / "reports")
    assert len(result["charts"]) == len(CHART_FILES) == 16
    for path in result["charts"]:
        assert path.exists() and path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert {p.name for p in result["tables"]} >= {"eda_category.csv", "eda_monthly.csv", "eda_discount_bands.csv"}
    assert result["report"].exists() and "## Q12." in result["report"].read_text(encoding="utf-8")
    cat_csv = pd.read_csv(tmp_path / "tables" / "eda_category.csv")
    assert cat_csv["total_sales"].sum() == pytest.approx(df["sales"].sum(), abs=0.1)


def test_run_eda_rejects_missing_columns(df, tmp_path):
    with pytest.raises(ValueError, match="missing columns"):
        run_eda(df.drop(columns=["discount"]), tmp_path, tmp_path, tmp_path)


def test_run_eda_reports_missing_clean_file(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "CLEAN_SALES_FILE", tmp_path / "none.csv")
    with pytest.raises(FileNotFoundError, match="python -m src.data_cleaning"):
        run_eda(None, tmp_path, tmp_path, tmp_path)
