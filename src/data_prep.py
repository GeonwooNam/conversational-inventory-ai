"""
[데이터·분류 담당] M5 데이터 전처리.

M5 원본(Kaggle "M5 Forecasting - Accuracy")에서 필요한 파일:
  - sales_train_evaluation.csv  (품목 × 날짜 d_1, d_2, ... 가 열로 펼쳐진 형식)
  - calendar.csv                (d_n → 날짜, 주차 wm_yr_wk)
  - sell_prices.csv             (매장 × 품목 × 주차별 가격)
data/raw/ 에 넣는다. 용량이 커서 깃에는 올리지 않는다.
"""

import pandas as pd

import config


def load_raw():
    """원본 세 파일을 읽어 반환한다."""
    # TODO
    raise NotImplementedError


def to_item_daily(sales: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """
    config.DATA 의 매장·카테고리만 골라, 넓은 형식을 긴 형식으로 바꾼다.
    출력 컬럼: item_id, date, wm_yr_wk, qty
    """
    # TODO: melt + calendar 조인
    raise NotImplementedError


def attach_prices(daily: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """
    주차별 가격을 붙이고 매출(revenue = qty * price)을 계산한다.
    출력 컬럼: item_id, date, qty, price, revenue
    """
    # TODO: 가격이 없는 주(판매 전) 처리 방법 정하기
    raise NotImplementedError


def item_stats(daily: pd.DataFrame) -> pd.DataFrame:
    """
    품목별 요약.
    출력 컬럼: item_id, unit_price, demand_mean, demand_std, revenue_total
    """
    # TODO
    raise NotImplementedError
