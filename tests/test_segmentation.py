"""Phase 6 tests: customer features, scaling, choosing k, labels and outputs.

The customers below are artificial, created only to test the code.
"""
import numpy as np
import pandas as pd
import pytest

from src.segmentation import (FEATURES, InsufficientCustomersError, check_customer_identifiers, choose_k,
                              cluster_profile, customer_features, evaluate_k, fit_clusters, label_clusters,
                              order_clusters, prepare_matrix, run_segmentation, signed_log1p, stability)

END = pd.Timestamp("2014-12-31")


def make_orders(seed: int = 0) -> pd.DataFrame:
    """Four behaviour groups: big recent spenders, regular, lapsed (no order for 1.5+ years), small."""
    rng = np.random.default_rng(seed)
    groups = [  # name, customers, orders each, avg line sales, latest possible day offset before END
        ("big", 30, 25, 250, 60), ("regular", 60, 8, 80, 200), ("lapsed", 40, 6, 90, None), ("small", 50, 2, 30, 300)]
    rows, cid, oid = [], 0, 0
    for name, n, orders, mu, back in groups:
        for _ in range(n):
            cid += 1
            for _ in range(max(1, int(rng.poisson(orders)))):
                oid += 1
                if name == "lapsed":
                    date = END - pd.Timedelta(days=int(rng.integers(560, 1300)))
                else:
                    date = END - pd.Timedelta(days=int(rng.integers(0, 1300 if name != "small" else 1300)))
                    if back:
                        date = max(date, date) if rng.random() > 0.2 else END - pd.Timedelta(days=int(rng.integers(0, back)))
                sales = abs(rng.normal(mu, mu * 0.3)) + 5
                rows.append({"customer_id": f"C{cid:03d}", "customer_name": f"Name {cid}", "order_id": f"O{oid}",
                             "order_date": date, "sales": sales, "profit": sales * rng.normal(0.12, 0.08),
                             "quantity": int(rng.integers(1, 6)), "discount": float(rng.choice([0, 0.1, 0.2])),
                             "customer_segment": rng.choice(["Consumer", "Corporate", "Home Office"])})
    df = pd.DataFrame(rows)
    df.loc[df.index[0], "order_date"] = END                       # make sure the data ends on END
    return df


@pytest.fixture(scope="module")
def orders() -> pd.DataFrame:
    return make_orders()


@pytest.fixture(scope="module")
def features(orders) -> pd.DataFrame:
    return customer_features(orders)


def test_customer_features_known_values():
    df = pd.DataFrame({
        "customer_id": ["A", "A", "A", "B"], "order_id": ["o1", "o1", "o2", "o3"],
        "order_date": pd.to_datetime(["2014-01-10", "2014-01-10", "2014-12-01", "2014-06-30"]),
        "sales": [100.0, 50.0, 150.0, 40.0], "profit": [10.0, 5.0, -20.0, 8.0], "quantity": [1, 2, 3, 4],
        "discount": [0.0, 0.2, 0.1, 0.0]})
    f = customer_features(df).set_index("customer_id")
    a = f.loc["A"]
    assert (a["total_sales"], a["total_profit"], a["total_quantity"], a["n_orders"]) == (300.0, -5.0, 6, 2)
    assert a["avg_order_value"] == pytest.approx(150.0) and a["avg_discount"] == pytest.approx(0.1)
    reference = pd.Timestamp("2014-12-02")                       # day after the latest order in this small table
    assert a["recency_days"] == 1
    assert f.loc["B", "recency_days"] == (reference - pd.Timestamp("2014-06-30")).days


def test_identifier_checks(orders):
    info = check_customer_identifiers(orders)
    assert info["customers"] == orders["customer_id"].nunique() and info["warnings"] == []
    with pytest.raises(ValueError, match="missing columns"):
        check_customer_identifiers(orders.drop(columns=["customer_id"]))
    bad = orders.copy()
    bad.loc[0, "customer_id"] = None
    with pytest.raises(ValueError, match="no customer_id"):
        check_customer_identifiers(bad)
    with pytest.raises(InsufficientCustomersError):
        check_customer_identifiers(orders[orders["customer_id"].isin(["C001", "C002", "C003"])])
    single = orders.drop_duplicates("customer_id").copy()
    assert any("only one order" in w for w in check_customer_identifiers(single)["warnings"])


def test_signed_log_and_scaling(features):
    assert signed_log1p(np.array([-100.0, 0.0, 100.0])).tolist() == pytest.approx([-np.log(101), 0.0, np.log(101)])
    X, _ = prepare_matrix(features)
    assert X.shape == (len(features), len(FEATURES)) and np.isfinite(X).all()
    np.testing.assert_allclose(X.mean(axis=0), 0, atol=1e-9)
    np.testing.assert_allclose(X.std(axis=0), 1, atol=1e-9)
    broken = features.copy()
    broken.loc[0, "total_sales"] = np.nan
    with pytest.raises(ValueError, match="missing or infinite"):
        prepare_matrix(broken)


def test_evaluate_k_and_choose_k(features):
    X, _ = prepare_matrix(features)
    scores = evaluate_k(X, [2, 3, 4, 5])
    assert list(scores["k"]) == [2, 3, 4, 5] and scores["inertia"].is_monotonic_decreasing
    assert scores["silhouette"].between(-1, 1).all()
    fake = pd.DataFrame({"k": [2, 3, 4, 5, 6, 7], "inertia": [6, 5, 4, 3, 2, 1],
                         "silhouette": [0.9, 0.3, 0.5, 0.5, 0.4, 0.8]})
    assert choose_k(fake) == 4                                   # k=2 and k=7 are outside 3..6; tie -> smaller k


def test_clusters_are_ordered_by_median_spend(features):
    X, _ = prepare_matrix(features)
    labels = order_clusters(features, fit_clusters(X, 4))
    assert sorted(set(labels)) == [1, 2, 3, 4]
    medians = features.assign(c=labels).groupby("c")["total_sales"].median()
    assert medians.is_monotonic_decreasing


def test_clusters_are_stable_across_random_starts(features):
    X, _ = prepare_matrix(features)
    labels = fit_clusters(X, 4)
    assert stability(X, labels, 4)["mean_ari"] > 0.8


def _profile(rows):
    return pd.DataFrame(rows, columns=["cluster", "median_total_sales", "median_n_orders", "median_recency_days"])


def test_label_rules_from_measured_values():
    feats = pd.DataFrame({"total_sales": [100.0] * 10, "n_orders": [5] * 10})          # overall medians: 100 and 5
    prof = _profile([(1, 500, 20, 30), (2, 100, 5, 100), (3, 40, 2, 200), (4, 90, 4, 500)])
    labels = label_clusters(prof, feats).set_index("cluster")["segment_label"].to_dict()
    assert labels == {1: "High-Value Customers", 2: "Regular Customers", 3: "Low-Activity Customers",
                      4: "Lapsed Customers"}


def test_no_lapsed_label_when_everyone_ordered_recently_and_labels_are_unique():
    feats = pd.DataFrame({"total_sales": [100.0] * 10, "n_orders": [5] * 10})
    prof = _profile([(1, 120, 6, 30), (2, 110, 5, 60), (3, 90, 5, 90)])
    out = label_clusters(prof, feats)
    assert not out["segment_label"].str.contains("Lapsed|risk", case=False).any()
    assert out["segment_label"].is_unique and out["segment_label"].str.startswith("Regular Customers").all()
    assert not out["segment_label"].str.contains(r"\.0").any()           # cluster numbers print as 1, 2, 3 (not 1.0)


def test_second_high_spender_cluster_is_not_also_called_high_value():
    feats = pd.DataFrame({"total_sales": [100.0] * 10, "n_orders": [5] * 10})
    prof = _profile([(1, 900, 30, 20), (2, 400, 15, 40), (3, 50, 2, 60)])
    labels = label_clusters(prof, feats).set_index("cluster")["segment_label"].to_dict()
    assert labels[1] == "High-Value Customers" and labels[2] == "Above-Average Customers"


def test_run_segmentation_outputs(orders, tmp_path):
    result = run_segmentation(orders, tmp_path / "t", tmp_path / "c", tmp_path / "r")
    for path in result["files"].values():
        assert path.exists() and path.stat().st_size > 0
    for key in ("elbow", "silhouette", "distribution", "comparison", "cluster_map"):
        assert result["files"][key].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    customers = pd.read_csv(result["files"]["customer_segments"])
    assert len(customers) == orders["customer_id"].nunique() and customers["customer_id"].is_unique
    k = result["chosen_k"]
    assert 3 <= k <= 6 and customers["cluster"].between(1, k).all() and customers["segment_label"].notna().all()
    assert not customers["segment_label"].str.contains("risk", case=False).any()

    summary = pd.read_csv(result["files"]["cluster_summary"])
    assert summary["customers"].sum() == len(customers)
    assert summary["sales_share_pct"].sum() == pytest.approx(100, abs=0.2)
    assert summary["customer_share_pct"].sum() == pytest.approx(100, abs=0.2)
    cross = pd.read_csv(result["files"]["cluster_vs_dataset_segment"], index_col=0)
    assert int(cross.to_numpy().sum()) == len(customers)
    text = result["files"]["report"].read_text(encoding="utf-8")
    for heading in ("Choosing the number of clusters", "Cluster profiles", "Limitations", "dataset's own 'Segment'"):
        assert heading in text


def test_segmentation_is_reproducible(orders, tmp_path):
    a = run_segmentation(orders, tmp_path / "a1", tmp_path / "a2", tmp_path / "a3")["customers"]
    b = run_segmentation(orders, tmp_path / "b1", tmp_path / "b2", tmp_path / "b3")["customers"]
    pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True))


def test_cluster_profile_matches_manual_numbers(features):
    X, _ = prepare_matrix(features)
    feats = features.assign(cluster=order_clusters(features, fit_clusters(X, 3)))
    prof = cluster_profile(feats).set_index("cluster")
    first = feats[feats["cluster"] == 1]
    assert prof.loc[1, "customers"] == len(first)
    assert prof.loc[1, "median_total_sales"] == pytest.approx(round(first["total_sales"].median(), 2))


def test_cluster_with_negative_total_profit_is_labelled_loss_making():
    feats = pd.DataFrame({"total_sales": [100.0] * 10, "n_orders": [5] * 10})
    prof = _profile([(1, 500, 20, 30), (2, 90, 4, 60), (3, 80, 4, 70)])
    prof["cluster_profit"] = [9000.0, 500.0, -1200.0]
    out = label_clusters(prof, feats).set_index("cluster")
    assert out.loc[3, "segment_label"] == "Loss-Making Customers"
    assert "negative" in out.loc[3, "label_reason"] and out.loc[1, "segment_label"] == "High-Value Customers"
    assert out.loc[2, "segment_label"] != "Loss-Making Customers"
