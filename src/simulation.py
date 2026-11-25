"""
[시뮬레이션 담당] 몬테카를로 재고 시뮬레이션 엔진.

입력: 정책 표 (schema.POLICY_TABLE_COLUMNS) + 수요 기록 (schema.validate_demand_history 형식)
출력: 결과 표 (schema.RESULT_TABLE_COLUMNS)

규칙은 config.SIMULATION 을 따른다.
  - 하루 단위로 진행. horizon_days 동안 돌리되 앞의 warmup_days 는 집계하지 않는다 (시작 재고 영향 제거)
  - 일 수요는 그 품목의 수요 기록(365일)에서 하루치를 무작위로 뽑는다 (부트스트랩, 복원추출)
  - 재주문 판단은 재고 포지션(창고 재고 + 오고 있는 물량) 기준
  - 리드타임이 랜덤이므로 주문이 여러 건 동시에 걸려 있을 수 있음 → 도착 예정 목록으로 관리
  - 품절 수요는 판매 손실 (나중에 채우지 않음)

하루 순서(권장):
  1) 오늘 도착하는 주문 입고
  2) 수요 발생 → 재고로 충족, 부족분은 판매 손실
  3) 정책에 따라 주문 여부 판단 (재고 포지션 기준) → 리드타임 뽑아 도착 예정 목록에 추가
  4) 기말 재고로 보관비 누적

정책별 주문 규칙:
  EOQ / EOQ_SS / EOQ_ROP / ROP_HIGH : 재고 포지션 <= reorder_point 이면 order_qty 주문
  PERIODIC                          : review_period 일마다 (order_up_to - 재고 포지션) 만큼 주문
                                      (첫 검토는 review_period 일째. 재고가 막 채워진 0일째에는 검토하지 않음)
  ON_DEMAND                         : 창고 재고가 0이 되면 order_qty 주문 (오고 있는 주문 없을 때만)

공정한 비교: 제안 방식과 기준 모델은 같은 seed로 돌려 같은 수요·리드타임을 겪게 한다 (공통 난수).
속도: 품목 수백 개 × 1,000회 × 365일이라 순수 파이썬 반복문은 느리다. 1,000회를 numpy 배열로 한꺼번에 돌리는 걸 권장.

완료 기준: tests/test_simulation.py 통과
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
    """config 의 시뮬레이션·리드타임·비용 값을 한 dict 로 모은다. sim_cfg 로 일부만 바꿔 넣을 수 있다 (what-if, 민감도)."""
    s = {**config.SIMULATION, **config.LEAD_TIME, **config.COST}
    if sim_cfg:
        s.update(sim_cfg)
    return s


def _initial_inventory(row, s: dict) -> float:
    if s["initial_inventory"] == "order_qty_plus_ss":
        return float(np.ceil(row["order_qty"] + row["safety_stock"]))
    raise ValueError(f"알 수 없는 initial_inventory: {s['initial_inventory']}")


def _run(row, demand: np.ndarray, lead: np.ndarray, s: dict) -> dict:
    """
    n 회를 한꺼번에 돌린다. demand: (n, 일수) 일 수요, lead: (n, 일수) 그날 주문하면 걸리는 리드타임.
    리드타임은 매일 미리 뽑아 두고 주문한 날만 쓴다 → 두 방식이 같은 날 주문하면 같은 리드타임을 겪는다.
    주문량은 정수 개로 올림한다.
    반환: 지표별 길이 n 배열 (연간 기준)
    """
    n, horizon = demand.shape
    warmup = int(s.get("warmup_days", 0))   # 앞의 warmup 일은 돌리기만 하고 집계하지 않음 (시작 재고 영향 제거)
    if not 0 <= warmup < horizon:
        raise ValueError(f"warmup_days({warmup})는 0 이상, horizon_days({horizon}) 미만이어야 함")
    policy = row["policy"]
    if policy not in REORDER_POLICIES | {"PERIODIC", "ON_DEMAND"}:
        raise ValueError(f"알 수 없는 정책: {policy}")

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
        # 1) 입고
        arr = arrivals[:, t]
        on_hand += arr
        on_order -= arr

        # 2) 수요 충족, 부족분은 판매 손실
        d = demand[:, t]
        sold = np.minimum(on_hand, d)
        lost = d - sold
        on_hand -= sold
        measure = t >= warmup
        if measure:
            lost_total += lost
            stockout_days += lost > 0

        # 3) 주문 판단 (재고 포지션 = 창고 재고 + 오고 있는 물량)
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

        # 4) 기말 재고
        if measure:
            inv_sum += on_hand

    measured = horizon - warmup
    annual = s["days_per_year"] / measured
    price = float(row["unit_price"])
    avg_inv = inv_sum / measured
    order_cost = n_orders * s["order_cost"] * annual
    holding_cost = avg_inv * price * s["holding_rate"]   # 평균 재고 × 연간 보관비율 = 연간 보관비
    stockout_cost = lost_total * price * s["lost_sale_cost_rate"] * annual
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
    """부트스트랩 수요와 날마다의 리드타임을 (n, 일수) 로 뽑는다."""
    horizon = s["horizon_days"]
    demand = rng.choice(np.asarray(history, dtype=float), size=(n, horizon), replace=True)
    lead = rng.integers(s["min_days"], s["max_days"] + 1, size=(n, horizon))
    return demand, lead


def _item_rng(seed: int, item_id: str) -> np.random.Generator:
    """품목마다 seed 와 item_id 로 정해지는 난수 → 정책 표가 달라도 같은 품목은 같은 수요·리드타임 (공통 난수)."""
    return np.random.default_rng([seed, zlib.crc32(str(item_id).encode())])


def simulate_item(row: pd.Series, rng: np.random.Generator, history: np.ndarray | None = None,
                  sim_cfg: dict | None = None, deterministic: bool = False) -> dict:
    """
    품목 하나를 horizon_days 동안 1회 시뮬레이션한다.

    history: 그 품목의 365일 일별 판매량 배열. 매일 여기서 하나를 무작위로 뽑아 그날 수요로 쓴다.
    deterministic=True 이면 수요 = demand_mean 고정, 리드타임 = 평균 고정 (검증용, history 불필요).

    반환: {"order_cost", "holding_cost", "stockout_cost", "total_cost",
           "avg_inventory", "stockout_days", "fill_rate"}  (연간 기준으로 환산)
    """
    s = _settings(sim_cfg)
    horizon = s["horizon_days"]
    if deterministic:
        lt = int(round((s["min_days"] + s["max_days"]) / 2))
        demand = np.full((1, horizon), float(row["demand_mean"]))
        lead = np.full((1, horizon), lt)
    else:
        if history is None:
            raise ValueError("deterministic=False 이면 history 가 필요함")
        demand, lead = _draw(rng, history, 1, s)
    out = _run(row, demand, lead, s)
    return {k: float(out[k][0]) for k in METRICS}


def simulate_table(policy_table: pd.DataFrame, demand_history: pd.DataFrame,
                   n_runs: int | None = None, seed: int | None = None,
                   sim_cfg: dict | None = None) -> pd.DataFrame:
    """
    정책 표의 모든 품목을 n_runs 회씩 돌려 평균과 신뢰구간을 낸다.
    demand_history: index = item_id 인 수요 기록 (data_prep.demand_history 또는 mock.make_mock_demand_history)
    반환: schema.RESULT_TABLE_COLUMNS 형식
    total_cost 신뢰구간은 n_runs 회 평균의 정규근사 구간 (config.SIMULATION['confidence']).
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
