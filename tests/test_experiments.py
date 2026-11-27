"""
Tests of the experiment functions (mock data, few runs for speed).
"""

import pandas as pd
import pytest

import config
from src import experiments, mock


@pytest.fixture(scope="module")
def mock_stats():
    table = mock.make_mock_policy_table()
    history = mock.make_mock_demand_history(table)
    stats = table[["item_id", "abc", "xyz", "unit_price", "demand_mean", "demand_std"]].copy()
    stats["revenue_total"] = stats["unit_price"] * stats["demand_mean"] * 365
    return stats, history


def test_classification_summary(mock_stats):
    stats, _ = mock_stats
    s = experiments.classification_summary(stats)
    assert list(s.index) == experiments.GROUPS
    assert s["n_items"].sum() == len(stats)
    assert s["revenue_share"].sum() == pytest.approx(1.0)


def test_compare_with_baseline(mock_stats):
    stats, history = mock_stats
    results = experiments.run_methods(stats, history, n_runs=20)
    assert set(results) == set(experiments.METHODS)
    assert set(experiments.compare_with_baseline(results)["method"]) == set(experiments.METHOD_SHORT.values())
    comp = experiments.compare_with_baseline(results)
    base = comp[comp["method"] == experiments.METHOD_SHORT["baseline"]]
    assert (base["diff_vs_base"].abs() < 1e-9).all()
    total = comp[(comp["scope"] == experiments.TOTAL) & (comp["method"] == experiments.METHOD_SHORT["proposed"])].iloc[0]
    assert total["total_cost"] == pytest.approx(results["proposed"]["total_cost"].sum())
    assert total["n_items"] == len(stats)


def test_scaled_config_restores():
    before_cost, before_lt = dict(config.COST), dict(config.LEAD_TIME)
    with experiments.scaled_config("order_cost", 2.0):
        assert config.COST["order_cost"] == before_cost["order_cost"] * 2
    with experiments.scaled_config("lead_time_scale", 1.5):
        assert config.LEAD_TIME["min_days"] == 5 and config.LEAD_TIME["max_days"] == 11
    assert config.COST == before_cost and config.LEAD_TIME == before_lt


def test_sensitivity_shape(mock_stats, monkeypatch):
    stats, history = mock_stats
    monkeypatch.setattr(config, "SENSITIVITY", {"order_cost": [0.5, 1.0], "holding_rate": [1.0]})
    sens = experiments.sensitivity(stats, history, n_runs=10, verbose=False)
    assert len(sens) == 3 * len(experiments.SENSITIVITY_METHODS)
    one = sens[sens["mult"] == 1.0]
    # multiplier 1.0 must give the same result for every parameter
    assert one.groupby("method")["total_cost"].nunique().max() == 1


def test_lost_sale_by_class(mock_stats, monkeypatch):
    """Class multipliers scale only the stockout cost of that class; x1 for all gives the base result."""
    stats, history = mock_stats
    monkeypatch.setattr(config, "LOST_SALE_BY_CLASS", {
        "base": {"A": 1.0, "B": 1.0, "C": 1.0},
        "A x2": {"A": 2.0, "B": 1.0, "C": 1.0},
    })
    out = experiments.lost_sale_by_class(stats, history, methods=["baseline", "proposed"], n_runs=20, verbose=False)
    base = experiments.compare_with_baseline(experiments.run_methods(stats, history, ["baseline", "proposed"], n_runs=20))
    b = out[out["setting"] == "base"].reset_index(drop=True)
    assert b["total_cost"].tolist() == pytest.approx(base["total_cost"].tolist())
    a2 = out[out["setting"] == "A x2"].set_index(["scope", "method"])
    b1 = b.set_index(["scope", "method"])
    a_rows = [i for i in a2.index if i[0] in ("AX", "AY", "AZ")]
    other = [i for i in a2.index if i[0] in ("BX", "CZ")]
    for i in a_rows:
        assert a2.loc[i, "stockout_cost"] == pytest.approx(2 * b1.loc[i, "stockout_cost"])
        assert a2.loc[i, "fill_rate"] == pytest.approx(b1.loc[i, "fill_rate"])
    for i in other:
        assert a2.loc[i, "stockout_cost"] == pytest.approx(b1.loc[i, "stockout_cost"])
    assert config.COST["lost_sale_class_mult"] == {"A": 1.0, "B": 1.0, "C": 1.0}   # restored
