"""
All assumptions used in the experiments, in one place.

- Code never hard-codes these numbers; it reads them from here.
- Sensitivity analysis changes these values and runs again.
- Section 3 of the paper (assumptions) follows this file.
"""

# ---------------------------------------------------------------
# Data scope (M5)
# ---------------------------------------------------------------
DATA = {
    "raw_dir": "data/raw",              # put the original M5 csv files here (not in git)
    "processed_dir": "data/processed",
    "store_id": "CA_1",                 # California store 1
    "dept_id": "HOUSEHOLD_1",           # household goods (non-perishable, about 500 items)
    "start_d": "d_1577",                # 2015-05-24
    "end_d": "d_1941",                  # 2016-05-22 (last 365 days)
    "trailing_zero_days": 28,           # items with zero sales in the last 28 days are treated as discontinued
}

# ---------------------------------------------------------------
# Classification thresholds
# ---------------------------------------------------------------
CLASSIFICATION = {
    # ABC: cumulative revenue share. A = top 80%, B = next 15%, C = the rest
    "abc_cutoffs": (0.80, 0.95),
    # XYZ: coefficient of variation (CV = std / mean). CV <= 0.5 X, <= 1.0 Y, otherwise Z
    "xyz_cutoffs": (0.5, 1.0),
    # CV uses weekly sales. The partial first week (6 days) and last week (2 days) are dropped (51 full weeks)
    "cv_period": "W",
    "complete_weeks_only": True,
}

# ---------------------------------------------------------------
# Cost assumptions (not in M5)
# ---------------------------------------------------------------
COST = {
    "order_cost": 40.0,           # S: cost per order
    "holding_rate": 0.20,         # H = unit price x holding_rate (per year)
    "lost_sale_cost_rate": 1.0,   # cost per lost unit = unit price x this value (lost sale)
    # Extra multiplier on the lost-sale cost by ABC class (1.0 = same for all items, the base case).
    # Used by the lost-sale-cost-by-class experiment (LOST_SALE_BY_CLASS).
    "lost_sale_class_mult": {"A": 1.0, "B": 1.0, "C": 1.0},
    "days_per_year": 365,
}

# ---------------------------------------------------------------
# Lead time and service level
# ---------------------------------------------------------------
LEAD_TIME = {
    "min_days": 3,
    "max_days": 7,                # the simulation draws a uniform integer in [min, max]
}

# Target service level by ABC class (sets the z value of safety stock)
SERVICE_LEVEL = {"A": 0.99, "B": 0.95, "C": 0.90}

# Review period of the periodic review policy
# Each item's EOQ cycle (EOQ / mean daily demand) is rounded to a multiple of round_to_days, and never below min_days.
# A fixed 7-day period would make slow items (EOQ cycle of hundreds of days) order every week and raise order cost.
REVIEW_PERIOD = {"round_to_days": 7, "min_days": 7}

# ---------------------------------------------------------------
# Policy by group
# Policy names must match POLICIES in src/schema.py.
# ---------------------------------------------------------------
GROUP_POLICY = {
    "AX": "EOQ_SS",     # EOQ + low safety stock
    "AY": "EOQ_ROP",    # EOQ + reorder point + safety stock
    "AZ": "ROP_HIGH",   # reorder point + high safety stock
    "BX": "EOQ",
    "BY": "EOQ_ROP",
    "BZ": "PERIODIC",   # periodic review
    "CX": "EOQ",
    "CY": "PERIODIC",
    "CZ": "ON_DEMAND",  # order only when needed
}

# Second benchmark: uniform service-level safety stock policy (Uniform SL). Every item gets safety stock at the same
# service level (policy.build_uniform_ss_table). 0.95 is the middle of the ABC-XYZ levels (A 0.99, B 0.95, C 0.90).
UNIFORM_SS = {"service_level": 0.95}

# Policy assignments for comparison only (not the final policy; used as reference in the paper)
#   low_groups_eoq: the slow and irregular groups BZ, CY, CZ also use plain EOQ like the baseline.
#                   Shows what the simple policies (periodic review, order on demand) cost.
GROUP_POLICY_VARIANTS = {
    "low_groups_eoq": {**GROUP_POLICY, "BZ": "EOQ", "CY": "EOQ", "CZ": "EOQ"},
    # ax_rop: AX uses EOQ_ROP (safety stock multiplier 1.0) instead of EOQ_SS (0.5), so A items are never protected
    #         less than in the Uniform SL. Diagnostic only, added after the lost-sale-cost-by-class result.
    "ax_rop": {**GROUP_POLICY, "AX": "EOQ_ROP"},
    # ax_rop_low_eoq: both changes (AX with multiplier 1.0, and plain EOQ for BZ, CY, CZ). Diagnostic only.
    "ax_rop_low_eoq": {**GROUP_POLICY, "AX": "EOQ_ROP", "BZ": "EOQ", "CY": "EOQ", "CZ": "EOQ"},
}

# Safety stock multiplier by policy (low for AX, high for AZ, and so on)
SAFETY_MULTIPLIER = {
    "EOQ_SS": 0.5,
    "EOQ_ROP": 1.0,
    "ROP_HIGH": 1.5,
    "EOQ": 0.0,
    "PERIODIC": 1.0,
    "ON_DEMAND": 0.0,
}

# ---------------------------------------------------------------
# Simulation rules (the engine follows these)
# ---------------------------------------------------------------
SIMULATION = {
    # Run 3 years and do not count the first year (warm-up). The remaining 2 years are converted to per-year values.
    # C items order about once a year, so in a 1-year run the free starting stock would drive the result.
    # 3, 5 and 10 years differ by less than 0.1%, so 3 years is enough.
    "horizon_days": 1095,
    "warmup_days": 365,
    "n_runs": 1000,
    "seed": 42,
    "time_step": "day",                     # one step per day
    "reorder_basis": "inventory_position",  # reorder decision: on hand + on order
    "stockout_rule": "lost_sales",          # unmet demand is lost (no backorders)
    # Daily demand: one day drawn at random from the item's actual 365 daily sales (bootstrap).
    # 44-74% of days have zero sales, so a normal distribution truncated at 0 would remove zero days and inflate the mean.
    # The policy formulas (safety stock, reorder point) still use the mean and standard deviation.
    "demand_dist": "bootstrap",
    "initial_inventory": "order_qty_plus_ss",  # starting stock = order quantity + safety stock
    "confidence": 0.95,                     # confidence interval of the results
}

# ---------------------------------------------------------------
# Sensitivity analysis: multipliers applied to the base values
# ---------------------------------------------------------------
SENSITIVITY = {
    "order_cost": [0.5, 1.0, 2.0],
    "holding_rate": [0.5, 1.0, 2.0],
    "lead_time_scale": [1.0, 1.5, 2.0],     # multiplies lead time [min, max] and rounds (1.5 -> 5-11 days, 2.0 -> 6-14 days)
    "lost_sale_cost_rate": [0.5, 1.0, 2.0], # the savings come from lower stockout cost, so this assumption is checked too
}

# ---------------------------------------------------------------
# Lost-sale cost by ABC class (experiments.lost_sale_by_class)
# The base case prices a lost unit at unit price x 1.0 for every item, so it gives no reward for protecting A items
# more. These settings make a lost A unit cost more and a lost C unit cost less, to check whether the differentiated
# service levels of ABC-XYZ pay off when stockout losses differ by class. The policy tables stay the same
# (policies do not use the lost-sale cost); only the cost of the lost units changes.
# ---------------------------------------------------------------
LOST_SALE_BY_CLASS = {
    "A x1, B x1, C x1 (base)": {"A": 1.0, "B": 1.0, "C": 1.0},
    "A x2, B x1, C x0.5": {"A": 2.0, "B": 1.0, "C": 0.5},
    "A x4, B x1, C x0.25": {"A": 4.0, "B": 1.0, "C": 0.25},
}

# ---------------------------------------------------------------
# What-if scenarios (src/whatif.py)
# Shows how cost and stockouts by group change when conditions change. The policy rules stay the same.
#   demand_scale: multiplier on the demand history, lead_time_scale: multiplier on lead time [min, max]
#   service_level: change the service level of a class (e.g. {"A": 0.95}),
#   replan: whether to recompute the policy table under the new conditions
# ---------------------------------------------------------------
WHATIF = {
    "n_runs": 1000,
    "scenarios": {
        "Demand +20% (replanned)": {"demand_scale": 1.2},
        "Demand +20% (not replanned)": {"demand_scale": 1.2, "replan": False},
        "Lead time x1.5 (replanned)": {"lead_time_scale": 1.5},
    },
}
