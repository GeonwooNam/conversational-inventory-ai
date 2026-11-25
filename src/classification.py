"""
[데이터·분류 담당] ABC-XYZ 분류.
기준값은 config.CLASSIFICATION 에서 가져온다.
"""

import pandas as pd

import config


def abc_classify(stats: pd.DataFrame) -> pd.Series:
    """
    매출 누적 비중으로 A/B/C 를 붙인다.
    입력: item_id, revenue_total 컬럼이 있는 표
    출력: item_id 순서와 같은 'A'/'B'/'C' Series
    """
    # TODO
    raise NotImplementedError


def xyz_classify(weekly: pd.DataFrame) -> pd.Series:
    """
    주별 판매량(data_prep.weekly_sales 결과)으로 변동계수 CV = 표준편차 / 평균 을 구해 X/Y/Z 를 붙인다.
    일별로 하면 0인 날이 많아 거의 전부 Z가 되므로 주별로 한다. 덜 찬 주는 weekly_sales 에서 이미 빠져 있다.
    표준편차는 모집단 표준편차(ddof=0)로 통일한다.
    출력: item_id 를 인덱스로 하는 'X'/'Y'/'Z' Series
    """
    # TODO
    raise NotImplementedError
