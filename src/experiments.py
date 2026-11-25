"""
[통합·실험] 논문 5장에 들어갈 실험.

  5.1 분류 결과       → classification_summary()
  5.2 제안 vs EOQ 단독 → compare_with_baseline()
  5.3 민감도 분석      → sensitivity()
"""

import pandas as pd


def classification_summary(policy_table: pd.DataFrame) -> pd.DataFrame:
    """그룹(AX~CZ)별 품목 수와 매출 비중."""
    # TODO
    raise NotImplementedError


def compare_with_baseline(proposed: pd.DataFrame, baseline: pd.DataFrame) -> pd.DataFrame:
    """두 결과 표를 그룹별·전체로 집계해 비교한다."""
    # TODO
    raise NotImplementedError


def sensitivity(item_stats: pd.DataFrame, demand_history: pd.DataFrame) -> pd.DataFrame:
    """config.SENSITIVITY 의 배수를 하나씩 적용해 제안 방식과 기준 모델을 다시 비교한다."""
    # TODO
    raise NotImplementedError
