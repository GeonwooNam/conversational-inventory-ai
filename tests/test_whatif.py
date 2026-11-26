"""
Tests of the what-if analysis (mock data, few runs for speed).
"""

import pytest

import config
from src import experiments, mock, whatif


@pytest.fixture(scope="module")
def mock_data():
    table = mock.make_mock_policy_table()
    return table, mock.make_mock_demand_history(table)


def test_no_change_is_zero(mock_data):
    table, history = mock_data
    out = whatif.run_whatif(table, history, n_runs=20)
    assert (out["diff_cost"].abs() < 1e-9).all()


def test_more_demand_costs_more(mock_data):
    table, history = mock_data
    out = whatif.run_whatif(table, history, demand_scale=1.2, n_runs=20)
    total = out[out["scope"] == experiments.TOTAL]
    assert (total["diff_cost"] > 0).all()


def test_config_restored(mock_data):
    table, history = mock_data
    sl, lt = dict(config.SERVICE_LEVEL), dict(config.LEAD_TIME)
    whatif.run_whatif(table, history, lead_time_scale=1.5, service_level={"A": 0.95}, n_runs=10)
    assert config.SERVICE_LEVEL == sl and config.LEAD_TIME == lt


def test_service_level_only_changes_abc_xyz(mock_data):
    table, history = mock_data
    out = whatif.run_whatif(table, history, service_level={"A": 0.95}, n_runs=20)
    total = out[out["scope"] == experiments.TOTAL].set_index("method")["diff_cost"]
    assert abs(total["Baseline EOQ"]) < 1e-9 and abs(total["Uniform SL"]) < 1e-9
    assert abs(total["ABC-XYZ"]) > 0


def test_run_scenarios(mock_data, monkeypatch):
    table, history = mock_data
    monkeypatch.setitem(config.WHATIF, "scenarios", {"a": {"demand_scale": 1.2}, "b": {"demand_scale": 1.2, "replan": False}})
    out = whatif.run_scenarios(table, history, n_runs=10, verbose=False)
    assert set(out["scenario"]) == {"a", "b"}
