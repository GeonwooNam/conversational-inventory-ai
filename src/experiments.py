"""
Experiments for Section 5 of the paper.

  5.1 classification result   -> classification_summary()
  5.2 comparison of 4 methods -> run_methods() + compare_with_baseline()
  5.3 sensitivity analysis    -> sensitivity()
      lost-sale cost by class -> lost_sale_by_class()
  tables and figures          -> plot_comparison(), plot_sensitivity()

Methods compared (key in code -> name shown in tables and figures)
  baseline        Baseline EOQ: one EOQ for every item, no safety stock (the EOQ module of the base paper)
  uniform_ss      Uniform service-level safety stock policy (Uniform SL): EOQ + reorder point + safety stock for every
                  item, all at the service level config.UNIFORM_SS (base paper eq. 5-6). The service level (z) is the
                  same for all items, not the amount of safety stock.
  proposed        Differentiated service-level policy (ABC-XYZ): policy and service level by group (config.GROUP_POLICY)
  variant_low_eoq Variant: ABC-XYZ with plain EOQ for BZ, CY, CZ (config.GROUP_POLICY_VARIANTS, not the final policy)
Service level = probability of not running out. At 95%, the chance of no stockout before an order arrives is 95%.
All methods run with the same seed, so each item sees the same demand and lead times (common random numbers).
csv files and figures show METHOD_SHORT (method column) and METHODS (method_name column) instead of the code keys.
"""

from contextlib import contextmanager
import copy
import math

import pandas as pd

import config
from src import policy, simulation

METHODS = {   # full name (method_name column of the csv)
    "baseline": "Baseline EOQ",
    "uniform_ss": "Uniform service-level safety stock policy",
    "proposed": "Differentiated service-level policy (ABC-XYZ)",
    "variant_low_eoq": "Variant (EOQ also for BZ, CY, CZ)",
}
METHOD_SHORT = {   # short name (method column of the csv, figure legends)
    "baseline": "Baseline EOQ",
    "uniform_ss": "Uniform SL",
    "proposed": "ABC-XYZ",
    "variant_low_eoq": "Variant",
}
# Diagnostic variants (only in the lost-sale-cost-by-class experiment, not in the main comparison)
EXTRA_METHODS = {
    "variant_ax_rop": "Variant AX (AX safety stock multiplier 1.0)",
    "variant_ax_rop_low_eoq": "Variant AX + low EOQ (AX multiplier 1.0, EOQ for BZ, CY, CZ)",
}
EXTRA_SHORT = {"variant_ax_rop": "Variant AX", "variant_ax_rop_low_eoq": "Variant AX+low EOQ"}
RESULT_FILES = {   # csv file name of the per-item results
    "baseline": "result_baseline_eoq.csv",
    "uniform_ss": "result_uniform_sl.csv",
    "proposed": "result_abc_xyz.csv",
    "variant_low_eoq": "result_variant.csv",
}
SENSITIVITY_METHODS = ["baseline", "uniform_ss", "proposed"]

# Units for summarizing results (9 groups + blocks + total)
TOTAL = "Total"
BLOCKS = {
    "A class": ["AX", "AY", "AZ"],
    "BX·BY·CX": ["BX", "BY", "CX"],
    "BZ·CY·CZ": ["BZ", "CY", "CZ"],
}
GROUPS = ["AX", "AY", "AZ", "BX", "BY", "BZ", "CX", "CY", "CZ"]
COST_COLS = ["total_cost", "order_cost", "holding_cost", "stockout_cost"]


# ---------------------------------------------------------------
# 5.1 Classification result
# ---------------------------------------------------------------
def classification_summary(item_stats: pd.DataFrame) -> pd.DataFrame:
    """
    Number of items, item share, revenue share and assigned policy by group (AX ... CZ).
    Input (item_stats) columns: item_id, abc, xyz, revenue_total
    (takes the item statistics instead of the policy table to get the exact revenue share)
    """
    s = item_stats.assign(group=item_stats["abc"] + item_stats["xyz"])
    g = s.groupby("group")
    out = pd.DataFrame({
        "n_items": g.size(),
        "item_share": g.size() / len(s),
        "revenue": g["revenue_total"].sum(),
        "revenue_share": g["revenue_total"].sum() / s["revenue_total"].sum(),
    }).reindex(GROUPS).fillna(0)
    out["n_items"] = out["n_items"].astype(int)
    out["policy"] = [config.GROUP_POLICY[grp] for grp in out.index]
    out.index.name = "group"
    return out


# ---------------------------------------------------------------
# 5.2 Proposed policy vs benchmarks
# ---------------------------------------------------------------
def build_method_tables(item_stats: pd.DataFrame, methods=None) -> dict:
    """Policy table per method, computed from the current config (sensitivity analysis calls it again with changed config)."""
    proposed = policy.build_policy_table(item_stats)
    builders = {
        "baseline": lambda: policy.build_baseline_table(proposed),
        "uniform_ss": lambda: policy.build_uniform_ss_table(proposed),
        "proposed": lambda: proposed,
        "variant_low_eoq": lambda: policy.build_policy_table(
            item_stats, config.GROUP_POLICY_VARIANTS["low_groups_eoq"]),
        "variant_ax_rop": lambda: policy.build_policy_table(item_stats, config.GROUP_POLICY_VARIANTS["ax_rop"]),
        "variant_ax_rop_low_eoq": lambda: policy.build_policy_table(
            item_stats, config.GROUP_POLICY_VARIANTS["ax_rop_low_eoq"]),
    }
    return {m: builders[m]() for m in (methods or METHODS)}


def run_methods(item_stats: pd.DataFrame, demand_history: pd.DataFrame, methods=None,
                n_runs: int | None = None) -> dict:
    """Return the result table (schema.RESULT_TABLE_COLUMNS) of each method as a dict."""
    tables = build_method_tables(item_stats, methods)
    return {m: simulation.simulate_table(t, demand_history, n_runs=n_runs) for m, t in tables.items()}


def _summarize(result: pd.DataFrame, mask) -> dict:
    r = result[mask]
    out = {c: r[c].sum() for c in COST_COLS}
    out["n_items"] = len(r)
    out["fill_rate"] = r["fill_rate"].mean()          # mean over items
    out["stockout_days"] = r["stockout_days"].mean()  # mean stockout days per item per year
    return out


def compare_with_baseline(results: dict, base: str = "baseline") -> pd.DataFrame:
    """
    Sum the result table of each method by group, block and total, and compare with the baseline.
    results: {method key: result table}  (output of run_methods)
    Output: one row = (scope, method). Costs are annual sums, diff_vs_base = total cost difference,
    diff_pct = difference / baseline total cost
    """
    scopes = {g: [g] for g in GROUPS} | BLOCKS | {TOTAL: GROUPS}
    rows = []
    for scope, groups in scopes.items():
        base_cost = results[base].loc[results[base]["group"].isin(groups), "total_cost"].sum()
        for m, r in results.items():
            row = {"scope": scope, "method": {**METHOD_SHORT, **EXTRA_SHORT}.get(m, m),
                   "method_name": {**METHODS, **EXTRA_METHODS}.get(m, m)}
            row.update(_summarize(r, r["group"].isin(groups)))
            row["diff_vs_base"] = row["total_cost"] - base_cost
            row["diff_pct"] = row["diff_vs_base"] / base_cost if base_cost else 0.0
            rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------
# 5.3 Sensitivity analysis
# ---------------------------------------------------------------
def _round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


@contextmanager
def scaled_config(param: str, mult: float):
    """Multiply one config value inside the block and restore it afterwards."""
    saved_cost, saved_lt = copy.deepcopy(config.COST), copy.deepcopy(config.LEAD_TIME)
    try:
        if param == "lead_time_scale":
            config.LEAD_TIME["min_days"] = _round_half_up(saved_lt["min_days"] * mult)
            config.LEAD_TIME["max_days"] = _round_half_up(saved_lt["max_days"] * mult)
        elif param in config.COST:
            config.COST[param] = saved_cost[param] * mult
        else:
            raise ValueError(f"unknown sensitivity parameter: {param}")
        yield
    finally:
        config.COST.clear(); config.COST.update(saved_cost)
        config.LEAD_TIME.clear(); config.LEAD_TIME.update(saved_lt)


def sensitivity(item_stats: pd.DataFrame, demand_history: pd.DataFrame,
                methods=None, n_runs: int | None = None, verbose: bool = True) -> pd.DataFrame:
    """
    Apply each multiplier in config.SENSITIVITY one at a time (other values at their base), recompute the policy
    tables, run again with the same seed and compare with the Baseline EOQ. Multiplier 1.0 is the same for every
    parameter, so it runs only once.
    Output: one row = (parameter, multiplier, method). diff_pct = total cost difference vs the Baseline EOQ under the
    same setting
    """
    methods = methods or SENSITIVITY_METHODS
    cache, rows = {}, []
    for param, mults in config.SENSITIVITY.items():
        for mult in mults:
            key = "base" if mult == 1.0 else (param, mult)
            if key not in cache:
                if verbose:
                    print(f"[sensitivity] {param} x {mult}")
                with scaled_config(param, mult):
                    cache[key] = run_methods(item_stats, demand_history, methods, n_runs)
            res = cache[key]
            base_cost = res["baseline"]["total_cost"].sum()
            for m, r in res.items():
                row = {"param": param, "mult": mult, "method": METHOD_SHORT.get(m, m), "method_name": METHODS.get(m, m)}
                row.update(_summarize(r, r["group"].notna()))
                row["diff_vs_base"] = row["total_cost"] - base_cost
                row["diff_pct"] = row["diff_vs_base"] / base_cost
                rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------
# 5.3 Lost-sale cost by ABC class
# ---------------------------------------------------------------
@contextmanager
def class_lost_sale(mult_by_class: dict):
    """Set config.COST['lost_sale_class_mult'] inside the block and restore it afterwards."""
    saved = copy.deepcopy(config.COST)
    try:
        config.COST["lost_sale_class_mult"] = dict(mult_by_class)
        yield
    finally:
        config.COST.clear(); config.COST.update(saved)


def lost_sale_by_class(item_stats: pd.DataFrame, demand_history: pd.DataFrame, methods=None,
                       n_runs: int | None = None, verbose: bool = True) -> pd.DataFrame:
    """
    Run the methods under each setting of config.LOST_SALE_BY_CLASS (lost-sale cost multiplier by ABC class) with the
    same seed, and compare with the Baseline EOQ by group, block and total (same rows as compare_with_baseline).
    The policy tables do not depend on the lost-sale cost, so only the stockout cost changes between settings.
    Output: compare_with_baseline columns + setting
    """
    methods = methods or list(METHODS) + list(EXTRA_METHODS)
    frames = []
    for name, mult in config.LOST_SALE_BY_CLASS.items():
        if verbose:
            print(f"[lost-sale cost by class] {name}")
        with class_lost_sale(mult):
            res = run_methods(item_stats, demand_history, methods, n_runs)
        frames.append(compare_with_baseline(res).assign(setting=name))
    out = pd.concat(frames, ignore_index=True)
    return out[["setting"] + [c for c in out.columns if c != "setting"]]


# ---------------------------------------------------------------
# Figures
# ---------------------------------------------------------------
# figure colors and legends are keyed by the method column (short name)
COLORS = {"Uniform SL": "#f47230", "ABC-XYZ": "#257de0", "Variant": "#00b894"}
LEGEND = {"Uniform SL": "Uniform SL (uniform service-level safety stock)",
          "ABC-XYZ": "ABC-XYZ (differentiated service level)",
          "Variant": "Variant (EOQ also for BZ, CY, CZ)"}
PARAM_NAMES = {"order_cost": "Order cost", "holding_rate": "Holding rate",
               "lead_time_scale": "Lead time", "lost_sale_cost_rate": "Lost-sale cost"}


def _setup_matplotlib():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"axes.unicode_minus": False, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#999999", "axes.labelcolor": "#333333",
                         "xtick.color": "#555555", "ytick.color": "#555555", "font.size": 10})
    return plt


def plot_comparison(comparison: pd.DataFrame, path) -> None:
    """5.2 figure: total cost difference by block (vs Baseline EOQ), with values at the bar ends."""
    plt = _setup_matplotlib()
    scopes = list(BLOCKS) + [TOTAL]
    methods = [m for m in COLORS if m in set(comparison["method"])]
    fig, ax = plt.subplots(figsize=(9.5, 5))
    width = 0.8 / len(methods)
    for i, m in enumerate(methods):
        d = comparison[comparison["method"] == m].set_index("scope").loc[scopes, "diff_vs_base"]
        xs = [j + (i - (len(methods) - 1) / 2) * width for j in range(len(scopes))]
        ax.bar(xs, d.values, width=width - 0.03, color=COLORS[m], label=LEGEND[m], zorder=2)
        for x, v in zip(xs, d.values):
            ax.annotate(f"{v:+,.0f}", (x, v), xytext=(0, 3 if v >= 0 else -3), textcoords="offset points",
                        ha="center", va="bottom" if v >= 0 else "top", fontsize=7.5, color="#333333")
    ax.axhline(0, color="#555555", linewidth=1, zorder=3)
    ax.set_xticks(range(len(scopes)), scopes)
    ax.set_ylabel("Annual total cost difference vs Baseline EOQ")
    ax.grid(axis="y", color="#e5e5e5", zorder=0)
    ax.set_title("Total cost difference by block (negative = saving vs baseline)", loc="left", fontsize=11)
    lo, hi = ax.get_ylim()
    ax.set_ylim(lo - (hi - lo) * 0.08, hi + (hi - lo) * 0.05)   # room for the value labels
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def plot_sensitivity(sens: pd.DataFrame, path) -> None:
    """5.3 figure: one small panel per parameter, total cost difference (%) vs Baseline EOQ by multiplier."""
    plt = _setup_matplotlib()
    params = list(dict.fromkeys(sens["param"]))
    methods = [m for m in COLORS if m in set(sens["method"])]
    fig, axes = plt.subplots(1, len(params), figsize=(3 * len(params), 3.4), sharey=True)
    for ax, param in zip(axes, params):
        d = sens[sens["param"] == param]
        for m in methods:
            dm = d[d["method"] == m].sort_values("mult")
            ax.plot(dm["mult"], dm["diff_pct"] * 100, color=COLORS[m], linewidth=2, marker="o", markersize=5,
                    label=LEGEND[m])
        ax.axhline(0, color="#555555", linewidth=1)
        ax.set_xticks(sorted(d["mult"].unique()))
        ax.set_xlabel(f"{PARAM_NAMES.get(param, param)} multiplier")
        ax.grid(axis="y", color="#e5e5e5")
    axes[0].set_ylabel("Cost difference vs baseline (%)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.suptitle("Sensitivity analysis (negative = saving vs baseline)", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    fig.legend(handles, labels, frameon=False, loc="lower center", ncol=len(methods), fontsize=9)
    fig.savefig(path, dpi=200)
    plt.close(fig)


def plot_lost_sale_by_class(table: pd.DataFrame, path, dpi: int = 200) -> None:
    """Lost-sale-cost-by-class figure: total cost difference vs the Uniform SL per setting, bars by method."""
    plt = _setup_matplotlib()
    colors = {"ABC-XYZ": "#257de0", "Variant": "#00b894", "Variant AX": "#f2a600", "Variant AX+low EOQ": "#ee7fac"}
    labels = {"ABC-XYZ": "ABC-XYZ (differentiated service level)", "Variant": "Variant (EOQ for BZ, CY, CZ)",
              "Variant AX": "Variant AX (AX multiplier 1.0)",
              "Variant AX+low EOQ": "Variant AX + low EOQ (AX multiplier 1.0, EOQ for BZ, CY, CZ)"}
    t = table[table["scope"] == TOTAL]
    settings = list(dict.fromkeys(t["setting"]))
    sl = t[t["method"] == METHOD_SHORT["uniform_ss"]].set_index("setting")["total_cost"]
    methods = [m for m in colors if m in set(t["method"])]
    fig, ax = plt.subplots(figsize=(9.5, 5))
    width = 0.8 / len(methods)
    for i, m in enumerate(methods):
        vals = (t[t["method"] == m].set_index("setting")["total_cost"] - sl).loc[settings]
        xs = [j + (i - (len(methods) - 1) / 2) * width for j in range(len(settings))]
        ax.bar(xs, vals.values, width=width - 0.03, color=colors[m], label=labels[m], zorder=2)
        for x, v in zip(xs, vals.values):
            ax.annotate(f"{v:+,.0f}", (x, v), xytext=(0, 3 if v >= 0 else -3), textcoords="offset points",
                        ha="center", va="bottom" if v >= 0 else "top", fontsize=7.5, color="#333333")
    ax.axhline(0, color="#555555", linewidth=1, zorder=3)
    ax.set_xticks(range(len(settings)), [s.replace(" (base)", "\n(base)") for s in settings])
    ax.set_xlabel("Lost-sale cost multiplier by ABC class")
    ax.set_ylabel("Annual total cost difference vs Uniform SL")
    ax.grid(axis="y", color="#e5e5e5", zorder=0)
    ax.set_title("Lost-sale cost by class (negative = cheaper than Uniform SL)", loc="left", fontsize=11)
    lo, hi = ax.get_ylim()
    ax.set_ylim(lo - (hi - lo) * 0.08, hi + (hi - lo) * 0.08)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
