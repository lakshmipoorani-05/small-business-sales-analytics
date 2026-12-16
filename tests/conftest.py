"""Test-only compatibility shim.

Newer PyMongo versions pass extra keyword arguments (e.g. `sort`) when building bulk
replace operations. The in-memory fake database used in tests (`mongomock`) may not accept
them yet, so we make it ignore the extra arguments. Real MongoDB code is unaffected.
"""
import mongomock.collection as _mm_collection


def _patch_bulk_builder() -> None:
    builder = _mm_collection.BulkOperationBuilder
    original = builder.add_replace

    def add_replace(self, selector, replacement, upsert=False, collation=None, **_ignored):
        return original(self, selector, replacement, upsert=upsert, collation=collation)

    builder.add_replace = add_replace


_patch_bulk_builder()


# ---------------------------------------------------------------------------
# Shared, session-wide test data. Forecasting and segmentation are slow-ish, so they run ONCE
# for all test files that need real result files (insights, Excel export, Power BI docs).
# ---------------------------------------------------------------------------
import pytest  # noqa: E402


@pytest.fixture(scope="session")
def df():
    """Small artificial cleaned data set (used only for testing)."""
    from tests.test_eda import make_clean
    return make_clean()


@pytest.fixture(scope="session")
def workspace(tmp_path_factory, df):
    """A temporary folder holding the real output files of forecasting, segmentation and insights."""
    from src import forecasting
    from src.business_insights import run_insights
    from src.forecasting import run_forecasting
    from src.segmentation import run_segmentation
    from tests.test_forecasting import make_df, make_series
    from tests.test_segmentation import make_orders

    root = tmp_path_factory.mktemp("analysis_outputs")
    old = forecasting.RF_PARAMS["n_estimators"]
    forecasting.RF_PARAMS["n_estimators"] = 40                      # fewer trees: faster tests
    try:
        run_forecasting(make_df(make_series(48)), root / "pred")
    finally:
        forecasting.RF_PARAMS["n_estimators"] = old
    run_segmentation(make_orders(), root / "tables", root / "charts", root / "reports")
    run_insights(df, root / "pred", root / "tables", root / "reports")
    return root
