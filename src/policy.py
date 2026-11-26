"""
Policy parameters for each item.

Textbook formulas (EOQ, safety stock, reorder point) and the policy rules by group.
  - EOQ family (EOQ, EOQ_SS, EOQ_ROP, ROP_HIGH): order quantity = EOQ, reorder point = lead-time demand + safety stock
  - PERIODIC: review period = the item's EOQ cycle rounded to whole weeks (config.REVIEW_PERIOD),
              order-up-to level = expected demand over (review period + lead time) + safety stock
  - ON_DEMAND: order EOQ only when the shelf is empty and nothing is on order (no safety stock)
"""

import math
from statistics import NormalDist

import pandas as pd

import config


def eoq(annual_demand: float, order_cost: float, holding_cost: float) -> float:
    """Q* = sqrt(2DS / H)"""
    if annual_demand <= 0 or holding_cost <= 0:
        return 0.0
    return math.sqrt(2 * annual_demand * order_cost / holding_cost)


def z_value(service_level: float) -> float:
    return NormalDist().inv_cdf(service_level)


def safety_stock(demand_std: float, lead_time_days: float, z: float) -> float:
    """SS = z * sigma_L,  sigma_L = std of daily demand * sqrt(lead time)"""
    return z * demand_std * math.sqrt(lead_time_days)


def reorder_point(demand_mean: float, lead_time_days: float, ss: float) -> float:
    """ROP = mu_L + SS"""
    return demand_mean * lead_time_days + ss


def review_period(q: float, demand_mean: float) -> float:
    """Review period (days) = EOQ cycle (Q / mean daily demand) rounded to a multiple of round_to_days, at least min_days."""
    step = config.REVIEW_PERIOD["round_to_days"]
    cycle = q / demand_mean if demand_mean > 0 else 0.0
    return float(max(config.REVIEW_PERIOD["min_days"], round(cycle / step) * step))


def build_policy_row(item_id, abc, xyz, unit_price, demand_mean, demand_std,
                     group_policy: dict | None = None) -> dict:
    """
    Build one row of the policy table (used by both the mock and the real data).
    group_policy: group -> policy assignment. Defaults to config.GROUP_POLICY (the comparison passes config.GROUP_POLICY_VARIANTS)
    """
    group = abc + xyz
    policy = (group_policy or config.GROUP_POLICY)[group]
    days = config.COST["days_per_year"]
    annual_demand = demand_mean * days
    holding = unit_price * config.COST["holding_rate"]
    q = eoq(annual_demand, config.COST["order_cost"], holding)

    lt_mean = (config.LEAD_TIME["min_days"] + config.LEAD_TIME["max_days"]) / 2
    z = z_value(config.SERVICE_LEVEL[abc])
    mult = config.SAFETY_MULTIPLIER[policy]

    review = 0.0
    order_up_to = 0.0
    rop = 0.0

    if policy == "PERIODIC":
        review = review_period(q, demand_mean)
        # periodic review must cover the variation over (review period + lead time)
        ss = mult * safety_stock(demand_std, review + lt_mean, z)
        order_up_to = demand_mean * (review + lt_mean) + ss
    else:
        ss = mult * safety_stock(demand_std, lt_mean, z)
        rop = reorder_point(demand_mean, lt_mean, ss)

    # ON_DEMAND: no reorder point; order EOQ when the shelf is empty (the timing is decided in simulation.py)
    # Ordering only the lead-time demand gave orders of 1-2 units and almost constant stockouts.
    if policy == "ON_DEMAND":
        rop = 0.0

    return {
        "item_id": item_id,
        "abc": abc,
        "xyz": xyz,
        "group": group,
        "policy": policy,
        "unit_price": unit_price,
        "demand_mean": demand_mean,
        "demand_std": demand_std,
        "annual_demand": annual_demand,
        "order_qty": q,
        "safety_stock": ss,
        "reorder_point": rop,
        "review_period": review,
        "order_up_to": order_up_to,
    }


def build_policy_table(item_stats: pd.DataFrame, group_policy: dict | None = None) -> pd.DataFrame:
    """
    Classified item statistics -> policy table.

    Input (item_stats) columns: item_id, abc, xyz, unit_price, demand_mean, demand_std
    Output: schema.POLICY_TABLE_COLUMNS format
    """
    rows = [
        build_policy_row(r.item_id, r.abc, r.xyz, r.unit_price, r.demand_mean, r.demand_std, group_policy)
        for r in item_stats.itertuples()
    ]
    return pd.DataFrame(rows)


def build_baseline_table(policy_table: pd.DataFrame) -> pd.DataFrame:
    """
    Baseline model: one EOQ for every item (no safety stock, reorder point = lead-time demand).
    Corresponds to the EOQ module of the base paper (Zabraoui et al., 2026).
    """
    base = policy_table.copy()
    lt_mean = (config.LEAD_TIME["min_days"] + config.LEAD_TIME["max_days"]) / 2
    base["policy"] = "EOQ"
    base["safety_stock"] = 0.0
    base["reorder_point"] = base["demand_mean"] * lt_mean
    base["review_period"] = 0.0
    base["order_up_to"] = 0.0
    holding = base["unit_price"] * config.COST["holding_rate"]
    base["order_qty"] = [
        eoq(d, config.COST["order_cost"], h) for d, h in zip(base["annual_demand"], holding)
    ]
    return base


def build_uniform_ss_table(policy_table: pd.DataFrame) -> pd.DataFrame:
    """
    Second benchmark, uniform service-level safety stock policy (Uniform SL): one policy with safety stock at the same
    service level (config.UNIFORM_SS) for every item. The service level (z) is the same, not the amount of stock.
    EOQ + reorder point + safety stock, SS = z(service level) * std of daily demand * sqrt(mean lead time).
    Separates "savings from differentiating by group" from "savings from just adding safety stock".
    """
    base = build_baseline_table(policy_table)
    lt_mean = (config.LEAD_TIME["min_days"] + config.LEAD_TIME["max_days"]) / 2
    z = z_value(config.UNIFORM_SS["service_level"])
    base["policy"] = "EOQ_ROP"
    base["safety_stock"] = [safety_stock(sd, lt_mean, z) for sd in base["demand_std"]]
    base["reorder_point"] = base["demand_mean"] * lt_mean + base["safety_stock"]
    return base
