import numpy as np
import pandas as pd

import config


def abc_classify(stats: pd.DataFrame) -> pd.Series:
    """
    매출 누적 비중으로 A/B/C 를 붙인다.
    입력: item_id, revenue_total 컬럼이 있는 표
    출력: item_id 순서와 같은 'A'/'B'/'C' Series

    규칙: 매출 내림차순으로 정렬해 누적 비중 = 누적 매출 / 전체 매출 (자기 자신 포함).
      누적 비중 <= abc_cutoffs[0](0.80) 이면 A, <= abc_cutoffs[1](0.95) 이면 B, 나머지 C.
      (80%를 넘게 만드는 품목은 A가 아니라 B로 가도록)
    """
    cut_a, cut_b = config.CLASSIFICATION["abc_cutoffs"]
    rev = stats["revenue_total"].sort_values(ascending=False, kind="mergesort")
    cum_share = rev.cumsum() / rev.sum()
    cls = np.where(cum_share <= cut_a, "A", np.where(cum_share <= cut_b, "B", "C"))
    return pd.Series(cls, index=rev.index, name="abc").reindex(stats.index)


def xyz_classify(weekly: pd.DataFrame) -> pd.Series:
    """
    주별 판매량(data_prep.weekly_sales 결과)으로 변동계수 CV = 표준편차 / 평균 을 구해 X/Y/Z 를 붙인다.
    일별로 하면 0인 날이 많아 거의 전부 Z가 되므로 주별로 한다. 덜 찬 주는 weekly_sales 에서 이미 빠져 있다.
    표준편차는 모집단 표준편차(ddof=0)로 통일한다.
    출력: item_id 를 인덱스로 하는 'X'/'Y'/'Z' Series

    규칙: CV <= xyz_cutoffs[0](0.5) 이면 X, <= xyz_cutoffs[1](1.0) 이면 Y, 나머지 Z.
    """
    cut_x, cut_y = config.CLASSIFICATION["xyz_cutoffs"]
    cv = weekly.std(axis=1, ddof=0) / weekly.mean(axis=1)
    cls = np.where(cv <= cut_x, "X", np.where(cv <= cut_y, "Y", "Z"))
    return pd.Series(cls, index=weekly.index, name="xyz")
