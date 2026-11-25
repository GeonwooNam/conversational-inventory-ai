"""
[데이터·분류 담당] M5 데이터 전처리.

M5: 월마트가 2020년 수요예측 대회(Makridakis Competition 5회차)에 공개한 실제 판매 데이터.
미국 3개 주 매장 10곳(CA_1~4, TX_1~3, WI_1~3), 품목 3,049개, 2011-01-29 ~ 2016-05-22 (1,941일).
카테고리 3개(FOODS, HOUSEHOLD, HOBBIES), 부서 7개(FOODS_1~3, HOUSEHOLD_1~2, HOBBIES_1~2).

받는 법: Kaggle "M5 Forecasting - Accuracy" (kaggle.com/c/m5-forecasting-accuracy) → Data 탭.
대회 데이터라 로그인 후 규칙 동의를 눌러야 받을 수 있다. 아래 세 파일을 data/raw/ 에 넣는다.

  sales_train_evaluation.csv  (약 117MB)
    한 줄 = 매장 × 품목 (30,490줄)
    앞쪽 열: id, item_id, dept_id, cat_id, store_id, state_id
    뒤쪽 열: d_1, d_2, ..., d_1941  ← 날짜가 열로 펼쳐져 있음, 값은 그날 판매 개수

  calendar.csv
    d (d_1 같은 날짜 번호) → date (실제 날짜), wm_yr_wk (주차 번호)
    이벤트·SNAP 열은 쓰지 않는다

  sell_prices.csv  (약 194MB)
    store_id, item_id, wm_yr_wk, sell_price (달러)
    주별 가격. 아직 팔기 시작하지 않은 주에는 줄이 없다.

이번 실험 범위는 config.DATA (CA_1, HOUSEHOLD_1, d_1577~d_1941).

처리 순서:
  1) 판매 파일에서 store_id, dept_id 로 필터
  2) melt 로 (item_id, d, qty) 세로 표로 변환
  3) calendar 조인 → date, wm_yr_wk 추가, 기간 밖 날짜 제거
  4) 가격 조인 (store_id, item_id, wm_yr_wk) → revenue = qty * price
  5) 제외: 기간 중 가격 없는 주가 있는 품목(중간 출시), 1년 판매량 0인 품목,
     기간 마지막 28일(config.DATA['trailing_zero_days']) 판매가 전부 0인 품목(단종 추정)
  6) 품목별 요약
"""

import pandas as pd

import config


def load_raw():
    """원본 세 파일을 읽어 (sales, calendar, prices) 로 반환한다."""
    # TODO: 판매 파일은 크니까 필요한 매장·부서 줄만 남기고 바로 버린다
    raise NotImplementedError


def to_item_daily(sales: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """
    처리 순서 1~3.
    출력 컬럼: item_id, d, date, wm_yr_wk, qty
    """
    # TODO
    raise NotImplementedError


def attach_prices(daily: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """
    처리 순서 4~5.
    출력 컬럼: item_id, d, date, wm_yr_wk, qty, price, revenue  (d 는 demand_history 에서 날짜순 정렬에 씀)
    제외한 품목 수를 출력해 둔다 (논문 4.2에 적음).
    """
    # TODO
    raise NotImplementedError


def item_stats(daily: pd.DataFrame) -> pd.DataFrame:
    """
    처리 순서 6. 품목별 요약.
    출력 컬럼:
      item_id
      unit_price     기간 중 주별 가격의 평균
      demand_mean    365일 일 판매량 평균
      demand_std     365일 일 판매량 표준편차
      revenue_total  기간 매출 합
    """
    # TODO
    raise NotImplementedError


def demand_history(daily: pd.DataFrame) -> pd.DataFrame:
    """
    시뮬레이션 부트스트랩용 수요 기록 (schema.validate_demand_history 형식).
    index = item_id, 열 = 0..364, 값 = 그날 판매량
    """
    # TODO: daily.pivot(index="item_id", columns="d", values="qty") 후 열 순서를 날짜순으로, 열 이름을 0..364 로
    raise NotImplementedError


def weekly_sales(daily: pd.DataFrame) -> pd.DataFrame:
    """
    XYZ용: 품목 × 주차(wm_yr_wk) 판매량 합. 넓은 형식(index = item_id, 열 = wm_yr_wk).
    config.CLASSIFICATION['complete_weeks_only'] 이면 7일이 다 차지 않은 주(첫 주 6일, 마지막 주 2일)는 뺀다 → 51주.
    """
    # TODO
    raise NotImplementedError
