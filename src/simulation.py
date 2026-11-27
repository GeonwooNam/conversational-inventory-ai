"""
Monte Carlo inventory simulation engine.

Input: policy table (schema.POLICY_TABLE_COLUMNS) + demand history (format of schema.validate_demand_history)
Output: result table (schema.RESULT_TABLE_COLUMNS)

Rules follow config.SIMULATION.
  - One step per day. Runs horizon_days, but the first warmup_days are not counted (removes the starting-stock effect)
  - Daily demand is drawn at random from the item's demand history (365 days; bootstrap, with replacement)
  - Reorder decisions use the inventory position (on hand + on order)
  - Lead times are random, so several orders can be outstanding at once -> tracked as a list of arrivals
  - Unmet demand is lost (no backorders)

Order of events in a day:
  1) receive orders arriving today
  2) demand arrives -> met from stock, the shortfall is lost
  3) decide whether to order (by inventory position) -> draw a lead time and add to the arrivals
  4) holding cost on the closing stock

Order rule by policy:
  EOQ / EOQ_SS / EOQ_ROP / ROP_HIGH : order order_qty when inventory position <= reorder_point
  PERIODIC                          : every review_period days, order (order_up_to - inventory position)
                                      (first review on day review_period, not on day 0 when stock was just filled)
  ON_DEMAND                         : order order_qty when on-hand stock reaches 0 (only if nothing is on order)

Fair comparison: all methods run with the same seed and see the same demand and lead times (common random numbers).
Speed: hundreds of items x 1,000 runs x 1,095 days, so the 1,000 runs are vectorized with numpy.
"""

import zlib
from statistics import NormalDist

import numpy as np
import pandas as pd

import config
from src import schema

REORDER_POLICIES = {"EOQ", "EOQ_SS", "EOQ_ROP", "ROP_HIGH"}
METRICS = ["order_cost", "holding_cost", "stockout_cost", "total_cost",
           "avg_inventory", "stockout_days", "fill_rate"]


def _settings(sim_cfg: dict | None) -> dict:
    """Merge the simulation, lead time and cost values of config into one dict. sim_cfg overrides some of them."""
    s = {**config.SIMULATION, **config.LEAD_TIME, **config.COST}
    if sim_cfg:
        s.update(sim_cfg)
    return s


def _initial_inventory(row, s: dict) -> float:
    if s["initial_inventory"] == "order_qty_plus_ss":
        return float(np.ceil(row["order_qty"] + row["safety_stock"]))
    raise ValueError(f"unknown initial_inventory: {s['initial_inventory']}")


def _run(row, demand: np.ndarray, lead: np.ndarray, s: dict) -> dict:
    """
    Run n replications at once. demand: (n, days) daily demand, lead: (n, days) lead time of an order placed that day.
    Lead times are drawn for every day in advance and used only on order days -> two methods that order on the same
    day get the same lead time. Order quantities are rounded up to whole units.
    Returns: an array of length n per metric (per year)
    """
    n, horizon = demand.shape
    warmup = int(s.get("warmup_days", 0))   # the first warmup days are simulated but not counted (removes the starting-stock effect)
    if not 0 <= warmup < horizon:
        raise ValueError(f"warmup_days ({warmup}) must be >= 0 and < horizon_days ({horizon})")
    policy = row["policy"]
    if policy not in REORDER_POLICIES | {"PERIODIC", "ON_DEMAND"}:
        raise ValueError(f"unknown policy: {policy}")

    q = float(np.ceil(row["order_qty"]))
    rop = float(row["reorder_point"])
    review = int(round(row["review_period"]))
    up_to = float(row["order_up_to"])

    on_hand = np.full(n, _initial_inventory(row, s))
    on_order = np.zeros(n)
    arrivals = np.zeros((n, horizon + int(lead.max()) + 1))
    rows = np.arange(n)

    inv_sum = np.zeros(n)
    n_orders = np.zeros(n)
    lost_total = np.zeros(n)
    stockout_days = np.zeros(n)

    for t in range(horizon):
        # 1) receive
        arr = arrivals[:, t]
        on_hand += arr
        on_order -= arr

        # 2) meet demand, the shortfall is lost
        d = demand[:, t]
        sold = np.minimum(on_hand, d)
        lost = d - sold
        on_hand -= sold
        measure = t >= warmup
        if measure:
            lost_total += lost
            stockout_days += lost > 0

        # 3) order decision (inventory position = on hand + on order)
        position = on_hand + on_order
        if policy in REORDER_POLICIES:
            qty = np.where(position <= rop, q, 0.0)
        elif policy == "PERIODIC":
            qty = np.ceil(np.maximum(up_to - position, 0.0)) if (t + 1) % review == 0 else np.zeros(n)
        else:  # ON_DEMAND
            qty = np.where((on_hand <= 0) & (on_order <= 0), q, 0.0)
        placed = qty > 0
        if placed.any():
            idx = rows[placed]
            arrivals[idx, t + lead[idx, t]] += qty[idx]
            on_order += qty
            if measure:
                n_orders += placed

        # 4) closing stock
        if measure:
            inv_sum += on_hand

    measured = horizon - warmup
    annual = s["days_per_year"] / measured
    price = float(row["unit_price"])
    avg_inv = inv_sum / measured
    order_cost = n_orders * s["order_cost"] * annual
    holding_cost = avg_inv * price * s["holding_rate"]   # average stock x unit price x annual holding rate = annual holding cost
    class_mult = s.get("lost_sale_class_mult", {}).get(row["abc"], 1.0)   # lost-sale cost multiplier of the ABC class
    stockout_cost = lost_total * price * s["lost_sale_cost_rate"] * class_mult * annual
    total_demand = demand[:, warmup:].sum(axis=1)
    fill_rate = np.where(total_demand > 0, 1 - lost_total / np.where(total_demand > 0, total_demand, 1), 1.0)
    return {
        "order_cost": order_cost,
        "holding_cost": holding_cost,
        "stockout_cost": stockout_cost,
        "total_cost": order_cost + holding_cost + stockout_cost,
        "avg_inventory": avg_inv,
        "stockout_days": stockout_days * annual,
        "fill_rate": fill_rate,
    }


def _draw(rng: np.random.Generator, history: np.ndarray, n: int, s: dict):
    """Draw bootstrap demand and a lead time for every day, shape (n, days)."""
    horizon = s["horizon_days"]
    demand = rng.choice(np.asarray(history, dtype=float), size=(n, horizon), replace=True)
    lead = rng.integers(s["min_days"], s["max_days"] + 1, size=(n, horizon))
    return demand, lead


def _item_rng(seed: int, item_id: str) -> np.random.Generator:
    """Random generator fixed by seed and item_id -> the same item sees the same demand and lead times under any policy table (common random numbers)."""
    return np.random.default_rng([seed, zlib.crc32(str(item_id).encode())])


def simulate_item(row: pd.Series, rng: np.random.Generator, history: np.ndarray | None = None,
                  sim_cfg: dict | None = None, deterministic: bool = False) -> dict:
    """
    Simulate one item once over horizon_days.

    history: array of the item's 365 daily sales. Each day one value is drawn at random as that day's demand.
    deterministic=True fixes demand at demand_mean and the lead time at its mean (for testing, no history needed).

    Returns: {"order_cost", "holding_cost", "stockout_cost", "total_cost",
              "avg_inventory", "stockout_days", "fill_rate"}  (converted to per year)
    """
    s = _settings(sim_cfg)
    horizon = s["horizon_days"]
    if deterministic:
        lt = int(round((s["min_days"] + s["max_days"]) / 2))
        demand = np.full((1, horizon), float(row["demand_mean"]))
        lead = np.full((1, horizon), lt)
    else:
        if history is None:
            raise ValueError("history is required when deterministic=False")
        demand, lead = _draw(rng, history, 1, s)
    out = _run(row, demand, lead, s)
    return {k: float(out[k][0]) for k in METRICS}


def simulate_table(policy_table: pd.DataFrame, demand_history: pd.DataFrame,
                   n_runs: int | None = None, seed: int | None = None,
                   sim_cfg: dict | None = None) -> pd.DataFrame:
    """
    Run every item of the policy table n_runs times and report the mean and confidence interval.
    demand_history: demand history with index = item_id (data_prep.demand_history or mock.make_mock_demand_history)
    Returns: schema.RESULT_TABLE_COLUMNS format
    The total_cost interval is the normal-approximation interval of the mean over n_runs (config.SIMULATION['confidence']).
    """
    s = _settings(sim_cfg)
    n = n_runs or s["n_runs"]
    seed = s["seed"] if seed is None else seed
    z = NormalDist().inv_cdf(0.5 + s["confidence"] / 2)

    rows = []
    for _, row in policy_table.iterrows():
        rng = _item_rng(seed, row["item_id"])
        demand, lead = _draw(rng, demand_history.loc[row["item_id"]].to_numpy(), n, s)
        out = _run(row, demand, lead, s)
        tc = out["total_cost"]
        half = z * tc.std(ddof=1) / np.sqrt(n) if n > 1 else 0.0
        rec = {"item_id": row["item_id"], "group": row["group"], "policy": row["policy"]}
        rec.update({k: float(out[k].mean()) for k in METRICS})
        rec["total_cost_ci_low"] = rec["total_cost"] - half
        rec["total_cost_ci_high"] = rec["total_cost"] + half
        rows.append(rec)
    return pd.DataFrame(rows)[list(schema.RESULT_TABLE_COLUMNS)]
