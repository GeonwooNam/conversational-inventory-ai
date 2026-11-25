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


def xyz_classify(daily: pd.DataFrame) -> pd.Series:
    """
    config.CLASSIFICATION['cv_period'] 단위로 판매량을 집계한 뒤 변동계수로 X/Y/Z 를 붙인다.
    출력: item_id 를 인덱스로 하는 'X'/'Y'/'Z' Series
    """
    # TODO: 판매량이 전부 0인 품목 처리 방법 정하기
    raise NotImplementedError
