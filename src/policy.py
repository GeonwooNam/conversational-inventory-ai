"""
[통합 담당] 품목별 정책 파라미터 계산.

교과서 공식(EOQ, 안전재고, 재주문점)과 그룹별 정책 규칙.
  - EOQ 계열(EOQ, EOQ_SS, EOQ_ROP, ROP_HIGH): 주문량 = EOQ, 재주문점 = 리드타임 기대수요 + 안전재고
  - PERIODIC: 검토 주기 = 품목별 EOQ 주기를 주 단위로 반올림(config.REVIEW_PERIOD),
              목표 재고 = (검토 주기 + 리드타임) 기대수요 + 안전재고
  - ON_DEMAND: 창고가 비고 오는 주문이 없을 때만 EOQ 만큼 주문 (안전재고 없음)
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
    """SS = z * sigma_L,  sigma_L = 일 수요 표준편차 * sqrt(리드타임)"""
    return z * demand_std * math.sqrt(lead_time_days)


def reorder_point(demand_mean: float, lead_time_days: float, ss: float) -> float:
    """ROP = mu_L + SS"""
    return demand_mean * lead_time_days + ss


def review_period(q: float, demand_mean: float) -> float:
    """정기 검토 주기(일) = EOQ 주기(Q / 일평균 수요)를 round_to_days 단위로 반올림, 최소 min_days."""
    step = config.REVIEW_PERIOD["round_to_days"]
    cycle = q / demand_mean if demand_mean > 0 else 0.0
    return float(max(config.REVIEW_PERIOD["min_days"], round(cycle / step) * step))


def build_policy_row(item_id, abc, xyz, unit_price, demand_mean, demand_std,
                     group_policy: dict | None = None) -> dict:
    """
    품목 하나의 정책 표 한 줄을 만든다. (mock과 실제 데이터가 같은 함수를 쓴다)
    group_policy: 그룹 → 정책 배정. 없으면 config.GROUP_POLICY (비교 실험에서 config.GROUP_POLICY_VARIANTS 를 넘긴다)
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
        # 정기 검토는 (검토주기 + 리드타임) 동안의 변동을 덮어야 한다
        ss = mult * safety_stock(demand_std, review + lt_mean, z)
        order_up_to = demand_mean * (review + lt_mean) + ss
    else:
        ss = mult * safety_stock(demand_std, lt_mean, z)
        rop = reorder_point(demand_mean, lt_mean, ss)

    # ON_DEMAND: 재주문점 없이 창고가 비면 EOQ 만큼 주문 (주문 시점 판단은 simulation.py)
    # 리드타임 기대수요만큼만 주문하면 주문량이 1~2개라 거의 늘 품절이었다.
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
    분류가 끝난 품목 통계표 → 정책 표.

    입력(item_stats) 컬럼: item_id, abc, xyz, unit_price, demand_mean, demand_std
    출력: schema.POLICY_TABLE_COLUMNS 형식
    """
    rows = [
        build_policy_row(r.item_id, r.abc, r.xyz, r.unit_price, r.demand_mean, r.demand_std, group_policy)
        for r in item_stats.itertuples()
    ]
    return pd.DataFrame(rows)


def build_baseline_table(policy_table: pd.DataFrame) -> pd.DataFrame:
    """
    비교 기준 모델: 모든 품목에 단일 EOQ (안전재고 없음, 재주문점 = 리드타임 기대수요).
    원 논문(Zabraoui et al., 2026)의 EOQ 모듈에 해당.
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
    두 번째 비교 기준, 동일 서비스 수준 안전재고 정책(동일 SL): 모든 품목에 같은 서비스 수준(config.UNIFORM_SS)으로
    안전재고를 둔 단일 정책. 안전재고 양이 아니라 서비스 수준(z)이 같다.
    EOQ + 재주문점 + 안전재고, SS = z(서비스 수준) * 일 수요 표준편차 * sqrt(평균 리드타임).
    "절감이 그룹별 차등 덕분인지, 그냥 안전재고를 넣어서인지"를 가르기 위한 기준이다.
    """
    base = build_baseline_table(policy_table)
    lt_mean = (config.LEAD_TIME["min_days"] + config.LEAD_TIME["max_days"]) / 2
    z = z_value(config.UNIFORM_SS["service_level"])
    base["policy"] = "EOQ_ROP"
    base["safety_stock"] = [safety_stock(sd, lt_mean, z) for sd in base["demand_std"]]
    base["reorder_point"] = base["demand_mean"] * lt_mean + base["safety_stock"]
    return base
