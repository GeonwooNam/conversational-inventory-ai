"""
What-if analysis (Section 5.4).

Change the conditions (demand multiplier, lead time multiplier, service level by class), run again, and compare with
the base condition group by group.
Sensitivity analysis (experiments.sensitivity) asks "does the conclusion hold if our cost assumptions change?";
what-if asks "how do cost and stockouts by group change when the operating conditions change?" (a decision tool).

  replan=True  : the new conditions are known and the policy table (EOQ, safety stock, reorder point, review period)
                 is recomputed
  replan=False : the policy table stays at the base condition and only the conditions change
                 (e.g. demand went up but the policy was not updated)

The base condition and the scenarios use the same seed. The demand multiplier scales the whole demand history,
so the same days are drawn.
"""

from contextlib import contextmanager, ExitStack
import copy

import pandas as pd

import config
from src import experiments, simulation

STATS_COLS = ["item_id", "abc", "xyz", "unit_price", "demand_mean", "demand_std"]
SCOPES = {g: [g] for g in experiments.GROUPS} | experiments.BLOCKS | {experiments.TOTAL: experiments.GROUPS}


@contextmanager
def _service_level(override: dict | None):
    """Temporarily change config.SERVICE_LEVEL (e.g. {"A": 0.95}). Affects only ABC-XYZ; Uniform SL uses config.UNIFORM_SS."""
    saved = copy.deepcopy(config.SERVICE_LEVEL)
    try:
        if override:
            unknown = set(override) - set(saved)
            if unknown:
                raise ValueError(f"unknown class: {unknown}")
            config.SERVICE_LEVEL.update(override)
        yield
    finally:
        config.SERVICE_LEVEL.clear()
        config.SERVICE_LEVEL.update(saved)


def _summary(results: dict) -> pd.DataFrame:
    """Result table per method -> one row per (scope, method) with total_cost, fill_rate, stockout_days."""
    rows = []
    for m, r in results.items():
        for scope, groups in SCOPES.items():
            sub = r[r["group"].isin(groups)]
            rows.append({"scope": scope, "method": experiments.METHOD_SHORT.get(m, m),
                         "total_cost": sub["total_cost"].sum(), "stockout_cost": sub["stockout_cost"].sum(),
                         "fill_rate": sub["fill_rate"].mean(), "stockout_days": sub["stockout_days"].mean()})
    return pd.DataFrame(rows)


def run_methods_under(stats: pd.DataFrame, demand_history: pd.DataFrame, methods, n_runs: int,
                      demand_scale: float = 1.0, lead_time_scale: float = 1.0,
                      service_level: dict | None = None, replan: bool = True) -> dict:
    """Return the result table of each method under one condition."""
    history = demand_history * demand_scale
    plan_stats = stats.copy()
    if replan:
        # scaling the demand history scales the daily mean and std by the same factor
        plan_stats["demand_mean"] *= demand_scale
        plan_stats["demand_std"] *= demand_scale

    with ExitStack() as stack:
        if replan:   # compute the policy tables under the new conditions (lead time, service level)
            stack.enter_context(experiments.scaled_config("lead_time_scale", lead_time_scale))
            stack.enter_context(_service_level(service_level))
        tables = experiments.build_method_tables(plan_stats, methods)

    with ExitStack() as stack:   # the simulation always runs under the new conditions (lead time)
        stack.enter_context(experiments.scaled_config("lead_time_scale", lead_time_scale))
        return {m: simulation.simulate_table(t, history, n_runs=n_runs) for m, t in tables.items()}


def run_whatif(policy_table: pd.DataFrame, demand_history: pd.DataFrame, demand_scale: float = 1.0,
               lead_time_scale: float = 1.0, service_level: dict | None = None,
               n_runs: int = 200, methods=None, replan: bool = True,
               base_summary: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    Recompute and simulate the policy tables under the new conditions (demand_scale multiplies the demand history),
    and return total_cost, fill_rate, stockout_days by group next to the base condition.

    policy_table: table with the item statistics columns (item_id, abc, xyz, unit_price, demand_mean, demand_std)
                  (either the policy table or the item statistics)
    service_level: change the service level of a class, e.g. {"A": 0.95}. Affects only ABC-XYZ
    methods: methods to compare (default: Baseline EOQ, Uniform SL, ABC-XYZ)
    base_summary: pass the base summary if already computed to avoid running it again (same n_runs)
    Output: one row = (scope, method). *_base / *_scen columns and the difference (diff_cost, diff_pct)
    """
    methods = methods or experiments.SENSITIVITY_METHODS
    stats = policy_table[STATS_COLS].copy()
    if base_summary is None:
        base_summary = _summary(run_methods_under(stats, demand_history, methods, n_runs))
    scen = _summary(run_methods_under(stats, demand_history, methods, n_runs, demand_scale,
                                      lead_time_scale, service_level, replan))
    out = base_summary.merge(scen, on=["scope", "method"], suffixes=("_base", "_scen"))
    out["diff_cost"] = out["total_cost_scen"] - out["total_cost_base"]
    out["diff_pct"] = out["diff_cost"] / out["total_cost_base"]
    return out


def base_summary(policy_table: pd.DataFrame, demand_history: pd.DataFrame, n_runs: int = 200,
                 methods=None) -> pd.DataFrame:
    """Summary of the base condition (reused across scenarios)."""
    methods = methods or experiments.SENSITIVITY_METHODS
    return _summary(run_methods_under(policy_table[STATS_COLS].copy(), demand_history, methods, n_runs))


def run_scenarios(item_stats: pd.DataFrame, demand_history: pd.DataFrame, scenarios: dict | None = None,
                  n_runs: int | None = None, verbose: bool = True) -> pd.DataFrame:
    """Run the scenarios in config.WHATIF and collect them in one table (n_runs defaults to config.WHATIF['n_runs'])."""
    scenarios = scenarios or config.WHATIF["scenarios"]
    n_runs = n_runs or config.WHATIF["n_runs"]
    base = base_summary(item_stats, demand_history, n_runs)
    parts = []
    for name, cond in scenarios.items():
        if verbose:
            print(f"[what-if] {name}")
        part = run_whatif(item_stats, demand_history, n_runs=n_runs, base_summary=base, **cond)
        parts.append(part.assign(scenario=name))
    out = pd.concat(parts, ignore_index=True)
    return out[["scenario"] + [c for c in out.columns if c != "scenario"]]


def plot_whatif(table: pd.DataFrame, path) -> None:
    """What-if figure: change in total cost (%) and fill rate (pp) per scenario, bars by method."""
    plt = experiments._setup_matplotlib()
    t = table[table["scope"] == experiments.TOTAL]
    scenarios = list(dict.fromkeys(t["scenario"]))
    colors = {"Baseline EOQ": "#9c9c9c", **experiments.COLORS}
    labels = {"Baseline EOQ": "Baseline EOQ", **experiments.LEGEND}
    methods = [m for m in colors if m in set(t["method"])]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3))
    width = 0.8 / len(methods)
    for ax, (col, ylabel, fmt) in zip(axes, [
            ("diff_pct", "Change in total cost vs base condition (%)", "{:+.1f}%"),
            ("fill_pp", "Change in fill rate vs base condition (pp)", "{:+.2f}")]):
        for i, m in enumerate(methods):
            d = t[t["method"] == m].set_index("scenario").loc[scenarios]
            vals = d["diff_pct"] * 100 if col == "diff_pct" else (d["fill_rate_scen"] - d["fill_rate_base"]) * 100
            xs = [j + (i - (len(methods) - 1) / 2) * width for j in range(len(scenarios))]
            ax.bar(xs, vals.values, width=width - 0.03, color=colors[m], label=labels[m], zorder=2)
            for x, v in zip(xs, vals.values):
                ax.annotate(fmt.format(v), (x, v), xytext=(0, 3 if v >= 0 else -3), textcoords="offset points",
                            ha="center", va="bottom" if v >= 0 else "top", fontsize=7, color="#333333")
        ax.axhline(0, color="#555555", linewidth=1, zorder=3)
        ax.set_xticks(range(len(scenarios)), [s.replace(" (", "\n(") for s in scenarios], fontsize=8.5)
        ax.set_ylabel(ylabel)
        ax.grid(axis="y", color="#e5e5e5", zorder=0)
        lo, hi = ax.get_ylim()
        ax.set_ylim(lo - (hi - lo) * 0.08, hi + (hi - lo) * 0.08)
    handles, labs = axes[0].get_legend_handles_labels()
    fig.suptitle("What-if scenarios: change vs base condition", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.legend(handles, labs, frameon=False, loc="lower center", ncol=len(methods), fontsize=9)
    fig.savefig(path, dpi=200)
    plt.close(fig)
