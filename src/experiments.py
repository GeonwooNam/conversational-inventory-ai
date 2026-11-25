"""
[통합·실험] 논문 5장에 들어갈 실험.

  5.1 분류 결과            → classification_summary()
  5.2 방식 4개 비교         → run_methods() + compare_with_baseline()
  5.3 민감도 분석           → sensitivity()
  표·그림 저장              → plot_comparison(), plot_sensitivity()

비교하는 방식 (코드 안 이름 → 표·그림에 보이는 이름)
  baseline        기준 EOQ: 모든 품목 단일 EOQ, 안전재고 0 (원 논문의 EOQ 모듈)
  uniform_ss      동일 서비스 수준 안전재고 정책 (동일 SL): 모든 품목 EOQ + 재주문점 + 안전재고,
                  서비스 수준 config.UNIFORM_SS 로 모두 같음 (원 논문 식 5·6). 안전재고 양이 아니라 서비스 수준(z)이 같다.
  proposed        차등 서비스 수준 정책(ABC-XYZ): 그룹별 정책·서비스 수준 (config.GROUP_POLICY)
  variant_low_eoq 비교안: ABC-XYZ 에서 BZ·CY·CZ 만 EOQ (config.GROUP_POLICY_VARIANTS, 최종안 아님)
서비스 수준 = 재고가 바닥나지 않을 확률. 95%면 주문한 물건이 들어오기 전까지 품절이 나지 않을 확률을 95%로 맞춘다.
모든 방식은 같은 seed 로 돌려 품목마다 같은 수요·리드타임을 겪는다 (공통 난수).
csv·그림에는 코드 안 이름 대신 METHOD_SHORT(method 열)와 METHODS(method_name 열)를 쓴다.
"""

from contextlib import contextmanager
import copy
import math

import pandas as pd

import config
from src import policy, simulation

METHODS = {   # 전체 이름 (csv 의 method_name 열)
    "baseline": "기준 EOQ",
    "uniform_ss": "동일 서비스 수준 안전재고 정책",
    "proposed": "차등 서비스 수준 정책(ABC-XYZ)",
    "variant_low_eoq": "비교안 (BZ·CY·CZ도 EOQ)",
}
METHOD_SHORT = {   # 줄인 이름 (csv 의 method 열, 그림 범례)
    "baseline": "기준 EOQ",
    "uniform_ss": "동일 SL",
    "proposed": "ABC-XYZ",
    "variant_low_eoq": "비교안",
}
RESULT_FILES = {   # 품목별 결과 csv 파일 이름
    "baseline": "result_baseline_eoq.csv",
    "uniform_ss": "result_same_sl.csv",
    "proposed": "result_abc_xyz.csv",
    "variant_low_eoq": "result_variant.csv",
}
SENSITIVITY_METHODS = ["baseline", "uniform_ss", "proposed"]

# 결과를 묶어 보는 단위 (그룹 9개 + 묶음 + 전체)
BLOCKS = {
    "A그룹": ["AX", "AY", "AZ"],
    "BX·BY·CX": ["BX", "BY", "CX"],
    "BZ·CY·CZ": ["BZ", "CY", "CZ"],
}
GROUPS = ["AX", "AY", "AZ", "BX", "BY", "BZ", "CX", "CY", "CZ"]
COST_COLS = ["total_cost", "order_cost", "holding_cost", "stockout_cost"]


# ---------------------------------------------------------------
# 5.1 분류 결과
# ---------------------------------------------------------------
def classification_summary(item_stats: pd.DataFrame) -> pd.DataFrame:
    """
    그룹(AX~CZ)별 품목 수·품목 비중·매출 비중과 배정된 정책.
    입력(item_stats) 컬럼: item_id, abc, xyz, revenue_total
    (매출 비중을 정확히 내려고 정책 표 대신 품목 통계표를 받는다)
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
# 5.2 제안 vs 비교 기준들
# ---------------------------------------------------------------
def build_method_tables(item_stats: pd.DataFrame, methods=None) -> dict:
    """방식별 정책 표. 지금 config 값으로 계산한다 (민감도 분석에서는 바뀐 config 로 다시 부른다)."""
    proposed = policy.build_policy_table(item_stats)
    builders = {
        "baseline": lambda: policy.build_baseline_table(proposed),
        "uniform_ss": lambda: policy.build_uniform_ss_table(proposed),
        "proposed": lambda: proposed,
        "variant_low_eoq": lambda: policy.build_policy_table(
            item_stats, config.GROUP_POLICY_VARIANTS["low_groups_eoq"]),
    }
    return {m: builders[m]() for m in (methods or METHODS)}


def run_methods(item_stats: pd.DataFrame, demand_history: pd.DataFrame, methods=None,
                n_runs: int | None = None) -> dict:
    """방식별 결과 표 (schema.RESULT_TABLE_COLUMNS) 를 dict 로 돌려준다."""
    tables = build_method_tables(item_stats, methods)
    return {m: simulation.simulate_table(t, demand_history, n_runs=n_runs) for m, t in tables.items()}


def _summarize(result: pd.DataFrame, mask) -> dict:
    r = result[mask]
    out = {c: r[c].sum() for c in COST_COLS}
    out["n_items"] = len(r)
    out["fill_rate"] = r["fill_rate"].mean()          # 품목 평균
    out["stockout_days"] = r["stockout_days"].mean()  # 품목당 연간 품절 발생일 평균
    return out


def compare_with_baseline(results: dict, base: str = "baseline") -> pd.DataFrame:
    """
    방식별 결과 표를 그룹별·묶음별·전체로 집계해 기준과 비교한다.
    results: {방식 이름: 결과 표}  (run_methods 의 출력)
    출력: 한 줄 = (범위, 방식). 비용은 연간 합, diff_vs_base = 총비용 차이, diff_pct = 차이 / 기준 총비용
    """
    scopes = {g: [g] for g in GROUPS} | BLOCKS | {"전체": GROUPS}
    rows = []
    for scope, groups in scopes.items():
        base_cost = results[base].loc[results[base]["group"].isin(groups), "total_cost"].sum()
        for m, r in results.items():
            row = {"scope": scope, "method": METHOD_SHORT.get(m, m), "method_name": METHODS.get(m, m)}
            row.update(_summarize(r, r["group"].isin(groups)))
            row["diff_vs_base"] = row["total_cost"] - base_cost
            row["diff_pct"] = row["diff_vs_base"] / base_cost if base_cost else 0.0
            rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------
# 5.3 민감도 분석
# ---------------------------------------------------------------
def _round_half_up(x: float) -> int:
    return int(math.floor(x + 0.5))


@contextmanager
def scaled_config(param: str, mult: float):
    """config 값 하나에 배수를 곱해 두고, 블록이 끝나면 원래대로 되돌린다."""
    saved_cost, saved_lt = copy.deepcopy(config.COST), copy.deepcopy(config.LEAD_TIME)
    try:
        if param == "lead_time_scale":
            config.LEAD_TIME["min_days"] = _round_half_up(saved_lt["min_days"] * mult)
            config.LEAD_TIME["max_days"] = _round_half_up(saved_lt["max_days"] * mult)
        elif param in config.COST:
            config.COST[param] = saved_cost[param] * mult
        else:
            raise ValueError(f"알 수 없는 민감도 항목: {param}")
        yield
    finally:
        config.COST.clear(); config.COST.update(saved_cost)
        config.LEAD_TIME.clear(); config.LEAD_TIME.update(saved_lt)


def sensitivity(item_stats: pd.DataFrame, demand_history: pd.DataFrame,
                methods=None, n_runs: int | None = None, verbose: bool = True) -> pd.DataFrame:
    """
    config.SENSITIVITY 의 배수를 하나씩 적용해 (다른 값은 기본값 그대로) 정책 표를 다시 계산하고
    같은 seed 로 다시 돌려 기준 EOQ 와 비교한다. 배수 1.0 은 모든 항목이 같으므로 한 번만 돌린다.
    출력: 한 줄 = (항목, 배수, 방식). diff_pct = 같은 설정의 기준 EOQ 대비 총비용 차이 비율
    """
    methods = methods or SENSITIVITY_METHODS
    cache, rows = {}, []
    for param, mults in config.SENSITIVITY.items():
        for mult in mults:
            key = "base" if mult == 1.0 else (param, mult)
            if key not in cache:
                if verbose:
                    print(f"[민감도] {param} × {mult}")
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
# 그림
# ---------------------------------------------------------------
# 그림 색·범례는 csv 의 method 열(줄인 이름) 기준
COLORS = {"동일 SL": "#f47230", "ABC-XYZ": "#257de0", "비교안": "#00b894"}
LEGEND = {"동일 SL": "동일 SL (동일 서비스 수준 안전재고 정책)", "ABC-XYZ": "ABC-XYZ (차등 서비스 수준 정책)",
          "비교안": "비교안 (BZ·CY·CZ도 EOQ)"}
PARAM_NAMES = {"order_cost": "주문비", "holding_rate": "보관비율",
               "lead_time_scale": "리드타임", "lost_sale_cost_rate": "품절비"}


def _setup_matplotlib():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    have = {f.name for f in font_manager.fontManager.ttflist}
    for name in ["AppleGothic", "Apple SD Gothic Neo", "Malgun Gothic", "NanumGothic", "Nanum Gothic", "Noto Sans CJK KR"]:
        if name in have:
            plt.rcParams["font.family"] = name
            break
    plt.rcParams.update({"axes.unicode_minus": False, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#999999", "axes.labelcolor": "#333333",
                         "xtick.color": "#555555", "ytick.color": "#555555", "font.size": 10})
    return plt


def plot_comparison(comparison: pd.DataFrame, path) -> None:
    """5.2 그림: 묶음별 총비용 차이 (기준 EOQ 대비). 막대 끝에 값 표시."""
    plt = _setup_matplotlib()
    scopes = list(BLOCKS) + ["전체"]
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
    ax.set_ylabel("기준 EOQ 대비 연간 총비용 차이")
    ax.grid(axis="y", color="#e5e5e5", zorder=0)
    ax.set_title("묶음별 총비용 차이 (음수 = 기준보다 절감)", loc="left", fontsize=11)
    lo, hi = ax.get_ylim()
    ax.set_ylim(lo - (hi - lo) * 0.08, hi + (hi - lo) * 0.05)   # 막대 끝 값 표시 공간
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def plot_sensitivity(sens: pd.DataFrame, path) -> None:
    """5.3 그림: 항목별 작은 그림 4개, 배수에 따른 기준 EOQ 대비 총비용 차이(%)."""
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
        ax.set_xlabel(f"{PARAM_NAMES.get(param, param)} 배수")
        ax.grid(axis="y", color="#e5e5e5")
    axes[0].set_ylabel("기준 EOQ 대비 총비용 차이 (%)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.suptitle("민감도 분석 (음수 = 기준보다 절감)", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    fig.legend(handles, labels, frameon=False, loc="lower center", ncol=len(methods), fontsize=9)
    fig.savefig(path, dpi=200)
    plt.close(fig)
