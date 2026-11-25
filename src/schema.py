"""
두 사람이 주고받는 데이터의 형식(계약).

  [데이터·분류 담당]  --(정책 표)-->  [시뮬레이션 담당]  --(결과 표)-->  [실험·정리]

이 파일을 바꾸면 반드시 둘이 같이 확인한다.
"""

import pandas as pd

POLICIES = ["EOQ_SS", "EOQ_ROP", "ROP_HIGH", "EOQ", "PERIODIC", "ON_DEMAND"]

# ---------------------------------------------------------------
# 정책 표: 품목 하나가 한 줄
# ---------------------------------------------------------------
POLICY_TABLE_COLUMNS = {
    "item_id": "str",           # 품목 ID
    "abc": "str",               # A / B / C
    "xyz": "str",               # X / Y / Z
    "group": "str",             # AX ~ CZ
    "policy": "str",            # POLICIES 중 하나
    "unit_price": "float",      # 단가
    "demand_mean": "float",     # 일평균 수요
    "demand_std": "float",      # 일 수요 표준편차
    "annual_demand": "float",   # D: 연간 수요
    "order_qty": "float",       # Q: 1회 주문량 (EOQ 등)
    "safety_stock": "float",    # SS
    "reorder_point": "float",   # ROP (재주문점 정책이 아니면 0)
    "review_period": "float",   # 정기 검토 주기(일), 정기 검토가 아니면 0
    "order_up_to": "float",     # 정기 검토 시 목표 재고 수준, 아니면 0
}

# ---------------------------------------------------------------
# 결과 표: 품목 하나가 한 줄 (n_runs 회 반복의 평균과 신뢰구간)
# ---------------------------------------------------------------
RESULT_TABLE_COLUMNS = {
    "item_id": "str",
    "group": "str",
    "policy": "str",
    "total_cost": "float",          # 주문비 + 보관비 + 품절비 (연간 기준)
    "total_cost_ci_low": "float",
    "total_cost_ci_high": "float",
    "order_cost": "float",
    "holding_cost": "float",
    "stockout_cost": "float",
    "avg_inventory": "float",       # 평균 보유 재고
    "stockout_days": "float",       # 품절이 발생한 날 수
    "fill_rate": "float",           # 서비스 수준: 충족 수요 / 전체 수요
}


# ---------------------------------------------------------------
# 수요 기록: 부트스트랩용. 데이터 담당 → 시뮬레이션 담당
# index = item_id, 열 = 0..364 (기간 365일의 일별 판매량, 정수)
# 정책 표의 item_id 와 같은 품목이 같은 순서로 들어 있어야 한다.
# ---------------------------------------------------------------
DEMAND_HISTORY_DAYS = 365


def validate_demand_history(hist: pd.DataFrame, policy_table: pd.DataFrame) -> None:
    missing = set(policy_table["item_id"]) - set(hist.index)
    if missing:
        raise ValueError(f"수요 기록: 정책 표에 있는데 기록이 없는 품목 {len(missing)}개")
    if hist.shape[1] != DEMAND_HISTORY_DAYS:
        raise ValueError(f"수요 기록: 열이 {hist.shape[1]}개 (365개여야 함)")
    if (hist.values < 0).any() or hist.isna().any().any():
        raise ValueError("수요 기록: 음수나 빈 값이 있음")


def validate(df: pd.DataFrame, columns: dict, name: str = "table") -> None:
    """필요한 컬럼이 다 있는지, 빈 값이 없는지 확인한다."""
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"{name}: 빠진 컬럼 {missing}")
    na = df[list(columns)].isna().sum()
    na = na[na > 0]
    if len(na):
        raise ValueError(f"{name}: 빈 값이 있는 컬럼 {dict(na)}")


def validate_policy_table(df: pd.DataFrame) -> None:
    validate(df, POLICY_TABLE_COLUMNS, "정책 표")
    bad = set(df["policy"]) - set(POLICIES)
    if bad:
        raise ValueError(f"정책 표: 알 수 없는 정책 {bad}")


def validate_result_table(df: pd.DataFrame) -> None:
    validate(df, RESULT_TABLE_COLUMNS, "결과 표")
