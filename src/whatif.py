"""
[시뮬레이션 담당] what-if 분석 (논문 혁신 2, 계획안 실험 3).

조건(수요 배수, 리드타임 배수, 그룹별 서비스 수준)을 바꿔서 다시 돌리고, 기본 조건 결과와 그룹별로 나란히 비교한다.
민감도 분석(experiments.sensitivity)이 "우리가 정한 비용 가정이 바뀌어도 결론이 같은가"를 본다면,
what-if 는 "현장 상황이 바뀌면 그룹별 비용·품절이 어떻게 달라지는가"를 보여 주는 의사결정 도구다.

  replan=True  : 바뀐 조건을 알고 정책 표(EOQ, 안전재고, 재주문점, 검토 주기)를 다시 계산한다
  replan=False : 정책 표는 기본 조건 그대로 두고 바뀐 조건만 겪는다 (예: 수요가 늘었는데 정책을 안 고친 경우)

기본 조건과 시나리오는 같은 seed 로 돌린다. 수요 배수는 수요 기록 전체에 곱하므로 날마다 뽑히는 날짜도 같다.
필요하면 이 함수를 감싸는 간단한 Streamlit 화면(app.py)을 따로 만든다.
"""

from contextlib import contextmanager, ExitStack
import copy

import pandas as pd

import config
from src import experiments, simulation

STATS_COLS = ["item_id", "abc", "xyz", "unit_price", "demand_mean", "demand_std"]
SCOPES = {g: [g] for g in experiments.GROUPS} | experiments.BLOCKS | {"전체": experiments.GROUPS}


@contextmanager
def _service_level(override: dict | None):
    """config.SERVICE_LEVEL 을 잠시 바꾼다 (예: {"A": 0.95}). ABC-XYZ 정책에만 영향, 동일 SL 은 config.UNIFORM_SS 를 쓴다."""
    saved = copy.deepcopy(config.SERVICE_LEVEL)
    try:
        if override:
            unknown = set(override) - set(saved)
            if unknown:
                raise ValueError(f"알 수 없는 등급: {unknown}")
            config.SERVICE_LEVEL.update(override)
        yield
    finally:
        config.SERVICE_LEVEL.clear()
        config.SERVICE_LEVEL.update(saved)


def _summary(results: dict) -> pd.DataFrame:
    """방식별 결과 표 → (범위, 방식) 한 줄씩 total_cost·fill_rate·stockout_days 요약."""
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
    """한 조건에서 방식별 결과 표를 돌려준다."""
    history = demand_history * demand_scale
    plan_stats = stats.copy()
    if replan:
        # 수요 기록에 배수를 곱하면 일 평균·표준편차도 같은 배수로 바뀐다
        plan_stats["demand_mean"] *= demand_scale
        plan_stats["demand_std"] *= demand_scale

    with ExitStack() as stack:
        if replan:   # 정책 표를 바뀐 조건(리드타임, 서비스 수준)으로 계산
            stack.enter_context(experiments.scaled_config("lead_time_scale", lead_time_scale))
            stack.enter_context(_service_level(service_level))
        tables = experiments.build_method_tables(plan_stats, methods)

    with ExitStack() as stack:   # 시뮬레이션은 항상 바뀐 조건(리드타임)을 겪는다
        stack.enter_context(experiments.scaled_config("lead_time_scale", lead_time_scale))
        return {m: simulation.simulate_table(t, history, n_runs=n_runs) for m, t in tables.items()}


def run_whatif(policy_table: pd.DataFrame, demand_history: pd.DataFrame, demand_scale: float = 1.0,
               lead_time_scale: float = 1.0, service_level: dict | None = None,
               n_runs: int = 200, methods=None, replan: bool = True,
               base_summary: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    바뀐 조건으로 정책 표를 다시 계산·시뮬레이션하고 (demand_scale 은 수요 기록에 곱한다),
    그룹별 total_cost, fill_rate, stockout_days 를 기본 조건과 나란히 돌려준다.

    policy_table: 품목 통계 컬럼(item_id, abc, xyz, unit_price, demand_mean, demand_std)이 있는 표
                  (정책 표나 품목 통계표 둘 다 된다)
    service_level: 등급별 서비스 수준 바꾸기, 예: {"A": 0.95}. ABC-XYZ 에만 영향
    methods: 비교할 방식 (기본: 기준 EOQ, 동일 SL, ABC-XYZ)
    base_summary: 기본 조건 요약을 이미 갖고 있으면 넘겨서 다시 돌리지 않는다 (같은 n_runs 여야 함)
    출력: 한 줄 = (범위, 방식). base_* / scen_* 열과 차이(diff_cost, diff_pct)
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
    """기본 조건 요약 (여러 시나리오에서 재사용)."""
    methods = methods or experiments.SENSITIVITY_METHODS
    return _summary(run_methods_under(policy_table[STATS_COLS].copy(), demand_history, methods, n_runs))


def run_scenarios(item_stats: pd.DataFrame, demand_history: pd.DataFrame, scenarios: dict | None = None,
                  n_runs: int | None = None, verbose: bool = True) -> pd.DataFrame:
    """config.WHATIF 의 시나리오들을 차례로 돌려 한 표로 모은다 (논문용, n_runs 기본 config.WHATIF['n_runs'])."""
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
    """what-if 그림: 시나리오별 전체 총비용 변화(%)와 충족률 변화(%p), 방식별 막대."""
    plt = experiments._setup_matplotlib()
    t = table[table["scope"] == "전체"]
    scenarios = list(dict.fromkeys(t["scenario"]))
    colors = {"기준 EOQ": "#9c9c9c", **experiments.COLORS}
    labels = {"기준 EOQ": "기준 EOQ", **experiments.LEGEND}
    methods = [m for m in colors if m in set(t["method"])]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3))
    width = 0.8 / len(methods)
    for ax, (col, ylabel, fmt) in zip(axes, [
            ("diff_pct", "기본 조건 대비 총비용 변화 (%)", "{:+.1f}%"),
            ("fill_pp", "기본 조건 대비 충족률 변화 (%p)", "{:+.2f}")]):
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
    fig.suptitle("what-if 시나리오: 기본 조건 대비 변화", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.legend(handles, labs, frameon=False, loc="lower center", ncol=len(methods), fontsize=9)
    fig.savefig(path, dpi=200)
    plt.close(fig)
