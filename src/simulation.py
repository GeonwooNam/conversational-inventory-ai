"""
[시뮬레이션 담당] 몬테카를로 재고 시뮬레이션 엔진.

입력: 정책 표 (schema.POLICY_TABLE_COLUMNS) + 수요 기록 (schema.validate_demand_history 형식)
출력: 결과 표 (schema.RESULT_TABLE_COLUMNS)

규칙은 config.SIMULATION 을 따른다.
  - 하루 단위로 진행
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
  ON_DEMAND                         : 창고 재고가 0이 되면 order_qty 주문 (오고 있는 주문 없을 때만)

공정한 비교: 제안 방식과 기준 모델은 같은 seed로 돌려 같은 수요·리드타임을 겪게 한다 (공통 난수).
속도: 품목 수백 개 × 1,000회 × 365일이라 순수 파이썬 반복문은 느리다. 1,000회를 numpy 배열로 한꺼번에 돌리는 걸 권장.

완료 기준: tests/test_simulation.py 통과
"""

import numpy as np
import pandas as pd

import config


def simulate_item(row: pd.Series, rng: np.random.Generator, history: np.ndarray | None = None,
                  sim_cfg: dict | None = None, deterministic: bool = False) -> dict:
    """
    품목 하나를 horizon_days 동안 1회 시뮬레이션한다.

    history: 그 품목의 365일 일별 판매량 배열. 매일 여기서 하나를 무작위로 뽑아 그날 수요로 쓴다.
    deterministic=True 이면 수요 = demand_mean 고정, 리드타임 = 평균 고정 (검증용, history 불필요).

    반환: {"order_cost", "holding_cost", "stockout_cost", "total_cost",
           "avg_inventory", "stockout_days", "fill_rate"}  (연간 기준으로 환산)
    """
    # TODO
    raise NotImplementedError


def simulate_table(policy_table: pd.DataFrame, demand_history: pd.DataFrame,
                   n_runs: int | None = None, seed: int | None = None) -> pd.DataFrame:
    """
    정책 표의 모든 품목을 n_runs 회씩 돌려 평균과 신뢰구간을 낸다.
    demand_history: index = item_id 인 수요 기록 (data_prep.demand_history 또는 mock.make_mock_demand_history)
    반환: schema.RESULT_TABLE_COLUMNS 형식
    """
    # TODO
    raise NotImplementedError
