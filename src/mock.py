"""
Mock policy table and demand history, for testing without the M5 data.
Same format as schema.POLICY_TABLE_COLUMNS.
"""

import numpy as np
import pandas as pd

import config
from src import policy as pol


def make_mock_demand_history(policy_table: pd.DataFrame, seed: int = 1) -> pd.DataFrame:
    """
    Mock demand history (365 days). To include zero-sales days like the real M5 data,
    first draw whether an item sells on a day, then draw the quantity (Poisson) only on selling days.
    """
    rng = np.random.default_rng(seed)
    rows = {}
    for r in policy_table.itertuples():
        p_sell = {"X": 0.9, "Y": 0.6, "Z": 0.3}[r.xyz]
        sells = rng.random(365) < p_sell
        qty = rng.poisson(max(r.demand_mean / p_sell, 0.1), 365)
        rows[r.item_id] = np.where(sells, qty, 0)
    return pd.DataFrame.from_dict(rows, orient="index", columns=range(365))


def make_mock_policy_table(n_items: int = 30, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    groups = list(config.GROUP_POLICY)
    rows = []
    for i in range(n_items):
        group = groups[i % len(groups)]
        abc, xyz = group[0], group[1]
        mean = float(rng.uniform(5, 50))
        cv = {"X": 0.3, "Y": 0.7, "Z": 1.3}[xyz]
        std = mean * cv
        price = float(rng.uniform(1, 20))
        rows.append(
            pol.build_policy_row(
                item_id=f"MOCK_{i:03d}",
                abc=abc,
                xyz=xyz,
                unit_price=price,
                demand_mean=mean,
                demand_std=std,
            )
        )
    return pd.DataFrame(rows)
