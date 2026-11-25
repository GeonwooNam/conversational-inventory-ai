"""
[데이터·분류 담당] 품목별 정책 파라미터 계산.

교과서 공식(EOQ, 안전재고, 재주문점)은 구현해 두었다.
build_policy_table() 의 실제 데이터 연결은 TODO.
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


def build_policy_row(item_id, abc, xyz, unit_price, demand_mean, demand_std) -> dict:
    """품목 하나의 정책 표 한 줄을 만든다. (mock과 실제 데이터가 같은 함수를 쓴다)"""
    group = abc + xyz
    policy = config.GROUP_POLICY[group]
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
        review = float(config.REVIEW_PERIOD_DAYS)
        # 정기 검토는 (검토주기 + 리드타임) 동안의 변동을 덮어야 한다
        ss = mult * safety_stock(demand_std, review + lt_mean, z)
        order_up_to = demand_mean * (review + lt_mean) + ss
    else:
        ss = mult * safety_stock(demand_std, lt_mean, z)
        rop = reorder_point(demand_mean, lt_mean, ss)

    # TODO(팀 합의): ON_DEMAND 정책의 구체적 규칙 (현재: 재고 0이면 기대 리드타임 수요만큼 주문)
    if policy == "ON_DEMAND":
        q = demand_mean * lt_mean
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


def build_policy_table(item_stats: pd.DataFrame) -> pd.DataFrame:
    """
    분류가 끝난 품목 통계표 → 정책 표.

    입력(item_stats) 컬럼: item_id, abc, xyz, unit_price, demand_mean, demand_std
    출력: schema.POLICY_TABLE_COLUMNS 형식
    """
    rows = [
        build_policy_row(r.item_id, r.abc, r.xyz, r.unit_price, r.demand_mean, r.demand_std)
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
