"""
Formats of the tables passed between modules (the data contract).

  [data & classification]  --(policy table)-->  [simulation]  --(result table)-->  [experiments]
"""

import pandas as pd

POLICIES = ["EOQ_SS", "EOQ_ROP", "ROP_HIGH", "EOQ", "PERIODIC", "ON_DEMAND"]

# ---------------------------------------------------------------
# Policy table: one row per item
# ---------------------------------------------------------------
POLICY_TABLE_COLUMNS = {
    "item_id": "str",           # item ID
    "abc": "str",               # A / B / C
    "xyz": "str",               # X / Y / Z
    "group": "str",             # AX ... CZ
    "policy": "str",            # one of POLICIES
    "unit_price": "float",      # unit price
    "demand_mean": "float",     # mean daily demand
    "demand_std": "float",      # standard deviation of daily demand
    "annual_demand": "float",   # D: annual demand
    "order_qty": "float",       # Q: order quantity (EOQ etc.)
    "safety_stock": "float",    # SS
    "reorder_point": "float",   # ROP (0 for policies without a reorder point)
    "review_period": "float",   # review period in days for periodic review, otherwise 0
    "order_up_to": "float",     # order-up-to level for periodic review, otherwise 0
}

# ---------------------------------------------------------------
# Result table: one row per item (mean and confidence interval over n_runs runs)
# ---------------------------------------------------------------
RESULT_TABLE_COLUMNS = {
    "item_id": "str",
    "group": "str",
    "policy": "str",
    "total_cost": "float",          # order + holding + stockout cost (per year)
    "total_cost_ci_low": "float",
    "total_cost_ci_high": "float",
    "order_cost": "float",
    "holding_cost": "float",
    "stockout_cost": "float",
    "avg_inventory": "float",       # average inventory on hand
    "stockout_days": "float",       # days with a stockout (per year)
    "fill_rate": "float",           # service level: demand met / total demand
}


# ---------------------------------------------------------------
# Demand history: used for bootstrap sampling. data_prep -> simulation
# index = item_id, columns = 0..364 (daily sales over the 365-day period, integers)
# Must contain every item_id in the policy table.
# ---------------------------------------------------------------
DEMAND_HISTORY_DAYS = 365


def validate_demand_history(hist: pd.DataFrame, policy_table: pd.DataFrame) -> None:
    missing = set(policy_table["item_id"]) - set(hist.index)
    if missing:
        raise ValueError(f"demand history: {len(missing)} items in the policy table have no history")
    if hist.shape[1] != DEMAND_HISTORY_DAYS:
        raise ValueError(f"demand history: {hist.shape[1]} columns (should be 365)")
    if (hist.values < 0).any() or hist.isna().any().any():
        raise ValueError("demand history: negative or missing values")


def validate(df: pd.DataFrame, columns: dict, name: str = "table") -> None:
    """Check that all required columns exist and have no missing values."""
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"{name}: missing columns {missing}")
    na = df[list(columns)].isna().sum()
    na = na[na > 0]
    if len(na):
        raise ValueError(f"{name}: columns with missing values {dict(na)}")


def validate_policy_table(df: pd.DataFrame) -> None:
    validate(df, POLICY_TABLE_COLUMNS, "policy table")
    bad = set(df["policy"]) - set(POLICIES)
    if bad:
        raise ValueError(f"policy table: unknown policies {bad}")


def validate_result_table(df: pd.DataFrame) -> None:
    validate(df, RESULT_TABLE_COLUMNS, "result table")
