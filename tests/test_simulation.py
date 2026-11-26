"""
Tests of the simulation engine.

Key check: with fixed demand and lead time and an EOQ policy without safety stock,
annual order cost + holding cost must be close to the EOQ total cost TC = (D/Q)S + (Q/2)H.
"""

import numpy as np
import pandas as pd
import pytest

import config
from src import policy, simulation


def _eoq_row():
    row = policy.build_policy_row("T1", "B", "X", unit_price=10.0, demand_mean=30.0, demand_std=0.0)
    row["safety_stock"] = 0.0
    lt = (config.LEAD_TIME["min_days"] + config.LEAD_TIME["max_days"]) / 2
    row["reorder_point"] = row["demand_mean"] * lt
    return pd.Series(row)


def _run(row, **kw):
    return simulation.simulate_item(row, np.random.default_rng(0), **kw)


def test_deterministic_eoq_matches_formula():
    row = _eoq_row()
    out = _run(row, deterministic=True)
    D = row["annual_demand"]
    S = config.COST["order_cost"]
    H = row["unit_price"] * config.COST["holding_rate"]
    Q = row["order_qty"]
    expected = (D / Q) * S + (Q / 2) * H
    got = out["order_cost"] + out["holding_cost"]
    assert got == pytest.approx(expected, rel=0.10)


def test_deterministic_no_stockout():
    out = _run(_eoq_row(), deterministic=True)
    assert out["stockout_days"] == 0
    assert out["fill_rate"] == pytest.approx(1.0)


def test_fill_rate_in_range():
    history = np.random.default_rng(1).poisson(30, 365)
    out = _run(_eoq_row(), history=history)
    assert 0.0 <= out["fill_rate"] <= 1.0
