"""
시뮬레이션 엔진 검증. 엔진이 구현되기 전에는 skip 된다.

핵심 검증: 수요·리드타임을 고정하고 안전재고 0인 EOQ 정책을 돌리면
연간 주문비 + 보관비가 EOQ 공식의 총비용 TC = (D/Q)S + (Q/2)H 와 거의 같아야 한다.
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
    try:
        return simulation.simulate_item(row, np.random.default_rng(0), **kw)
    except NotImplementedError:
        pytest.skip("시뮬레이션 엔진 미구현")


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
