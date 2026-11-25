"""
3개 데이터 파일 간략 구조: 
1. sales_train_evaluation.csv  (약 117MB)
    한 줄 = 매장 * 품목 (30,490줄)
    앞쪽 열: id, item_id, dept_id, cat_id, store_id, state_id
    뒤쪽 열: d_1, d_2, ..., d_1941 => 날짜가 열로 펼쳐져 있음, 값은 그날 판매 개수

2. calendar.csv
    d (d_1 같은 날짜 번호) -> date (실제 날짜), wm_yr_wk (주차 번호)
    이벤트/SNAP 열은 사용 X.

3. sell_prices.csv  (약 194MB)
    store_id, item_id, wm_yr_wk, sell_price (달러)
    주별 가격. 아직 팔기 시작하지 않은 주에는 줄이 없음.

사용한 데이터 범위: config.DATA (CA_1, HOUSEHOLD_1, d_1577~d_1941).

처리 순서:
  1) 판매 파일에서 store_id, dept_id 로 필터
  2) melt 로 (item_id, d, qty) 세로 표로 변환
  3) calendar 조인 -> date, wm_yr_wk 추가, 기간 밖 날짜 제거
  4) 가격 조인 (store_id, item_id, wm_yr_wk) -> revenue = qty * price
  5) 제외: 기간 중 가격 없는 주가 있는 품목(중간 출시), 1년 판매량 0인 품목,
     기간 마지막 28일(`config.DATA['trailing_zero_days']`) 판매가 전부 0인 품목(단종 추정)
  6) 품목별 요약
"""

from pathlib import Path
import pandas as pd
import config

SALES_FILE = "sales_train_evaluation.csv"
CALENDAR_FILE = "calendar.csv"
PRICES_FILE = "sell_prices.csv"
SALES_CHUNK_ROWS = 3000


def _d_num(d: pd.Series) -> pd.Series:
    return d.str[2:].astype(int)


def _period_days() -> list:
    start = int(config.DATA["start_d"][2:])
    end = int(config.DATA["end_d"][2:])
    return [f"d_{i}" for i in range(start, end + 1)]


def load_raw():
    """
    원본 세 파일을 읽어 (sales, calendar, prices) 로 반환한다.
      sales    : config 매장·부서 줄만, 열은 item_id, store_id, dept_id + 기간 날짜 열
      calendar : 기간 안의 날짜만 (d, date, wm_yr_wk)
      prices   : config 매장 줄만 (store_id, item_id, wm_yr_wk, sell_price)
    """
    raw = Path(config.DATA["raw_dir"])
    store, dept = config.DATA["store_id"], config.DATA["dept_id"]
    days = _period_days()

    id_cols = ["item_id", "store_id", "dept_id"]
    parts = []
    for chunk in pd.read_csv(raw / SALES_FILE, chunksize=SALES_CHUNK_ROWS):
        keep = chunk[(chunk["store_id"] == store) & (chunk["dept_id"] == dept)]
        if len(keep):
            parts.append(keep[id_cols + days].copy())
    sales = pd.concat(parts, ignore_index=True)

    calendar = pd.read_csv(raw / CALENDAR_FILE, usecols=["d", "date", "wm_yr_wk"])
    calendar = calendar[calendar["d"].isin(days)].reset_index(drop=True)

    prices = pd.read_csv(raw / PRICES_FILE)
    prices = prices[prices["store_id"] == store].reset_index(drop=True)

    return sales, calendar, prices


def to_item_daily(sales: pd.DataFrame, calendar: pd.DataFrame) -> pd.DataFrame:
    """
    처리 순서 1~3.
    출력 컬럼: item_id, d, date, wm_yr_wk, qty
    """
    store, dept = config.DATA["store_id"], config.DATA["dept_id"]
    days = _period_days()

    # 1) 매장&부서 필터 (load_raw 에서 이미 걸렀지만 다른 입력이 들어와도 안전하게 한 번 더)
    s = sales[(sales["store_id"] == store) & (sales["dept_id"] == dept)]

    # 2) 넓은 형식(날짜가 열) -> 세로 형식(한 줄 = 품목 * 하루)
    long = s.melt(id_vars="item_id", value_vars=days, var_name="d", value_name="qty")

    # 3) calendar 를 d 기준으로 붙여 실제 날짜랑 주차를 얻음. inner 조인이라서 기간 밖 날짜는 남지 않음.
    cal = calendar[calendar["d"].isin(days)][["d", "date", "wm_yr_wk"]]
    daily = long.merge(cal, on="d", how="inner")

    daily = daily.assign(_dn=_d_num(daily["d"])).sort_values(["item_id", "_dn"]).drop(columns="_dn")
    return daily[["item_id", "d", "date", "wm_yr_wk", "qty"]].reset_index(drop=True)


def attach_prices(daily: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """
    처리 순서 4~5.
    출력 컬럼: item_id, d, date, wm_yr_wk, qty, price, revenue  (d 는 demand_history 에서 날짜순 정렬에 씀)
    제외한 품목 수를 출력 (논문 4.2에 적음).

    제외 규칙 (한 품목이 여러 사유에 걸리면 앞 번호 사유로 센다):
      1) 기간 중 가격이 없는 주가 하나라도 있는 품목 (중간 출시)
      2) 365일 판매량 합이 0인 품목
      3) 기간 마지막 trailing_zero_days(28)일 판매가 전부 0인 품목 (단종 추정)
    """
    store = config.DATA["store_id"]
    tail_days = config.DATA["trailing_zero_days"]

    p = prices[prices["store_id"] == store][["item_id", "wm_yr_wk", "sell_price"]]
    p = p.rename(columns={"sell_price": "price"})
    out = daily.merge(p, on=["item_id", "wm_yr_wk"], how="left")
    out["revenue"] = out["qty"] * out["price"]

    out["_dn"] = _d_num(out["d"])
    tail_start = out["_dn"].max() - tail_days + 1      
    g = out.groupby("item_id")
    no_price = g["price"].apply(lambda x: x.isna().any())
    zero_total = g["qty"].sum() == 0
    zero_tail = out[out["_dn"] >= tail_start].groupby("item_id")["qty"].sum() == 0

    r1 = no_price
    r2 = zero_total & ~r1
    r3 = zero_tail & ~r1 & ~r2
    drop = r1 | r2 | r3

    n_total = len(no_price)
    print(f"[전처리] 전체 품목 {n_total}개")
    print(f"[전처리] 제외 1) 기간 중 가격 없는 주가 있음: {int(r1.sum())}개 {sorted(r1[r1].index)}")
    print(f"[전처리] 제외 2) 1년 판매량 0: {int(r2.sum())}개 {sorted(r2[r2].index)}")
    print(f"[전처리] 제외 3) 마지막 {tail_days}일 판매 전부 0: {int(r3.sum())}개 {sorted(r3[r3].index)}")
    print(f"[전처리] 남은 품목 {n_total - int(drop.sum())}개")

    out = out[~out["item_id"].isin(drop[drop].index)]
    out = out.sort_values(["item_id", "_dn"]).drop(columns="_dn").reset_index(drop=True)
    assert out["price"].notna().all(), "제외 후에도 가격이 빈 행이 있음"
    return out[["item_id", "d", "date", "wm_yr_wk", "qty", "price", "revenue"]]


def item_stats(daily: pd.DataFrame) -> pd.DataFrame:
    """
    처리 순서 6. 품목별 요약.
    출력 컬럼:
      item_id
      unit_price     기간 중 주별 가격의 평균 (주마다 한 번씩 세는 단순 평균, 일별 가중 아님)
      demand_mean    365일 일 판매량 평균
      demand_std     365일 일 판매량 표준편차 (모집단 표준편차, ddof=0)
      revenue_total  기간 매출 합
    """
    g = daily.groupby("item_id")
    weekly_price = daily.drop_duplicates(["item_id", "wm_yr_wk"]).groupby("item_id")["price"].mean()
    stats = pd.DataFrame({
        "unit_price": weekly_price,
        "demand_mean": g["qty"].mean(),
        "demand_std": g["qty"].std(ddof=0),
        "revenue_total": g["revenue"].sum(),
    })
    return stats.reset_index()[["item_id", "unit_price", "demand_mean", "demand_std", "revenue_total"]]


def demand_history(daily: pd.DataFrame) -> pd.DataFrame:
    """
    시뮬레이션 붓스트랩용 수요 기록 (schema.validate_demand_history 형식).
    index = item_id, 열 = 0..364, 값 = 그날 판매량
    열 0 = 기간 첫날(d_1577), 열 364 = 기간 마지막 날(d_1941).
    """
    wide = daily.pivot(index="item_id", columns="d", values="qty")
    ordered = sorted(wide.columns, key=lambda d: int(d[2:])) 
    wide = wide[ordered].astype(int)
    wide.columns = range(len(ordered))
    wide.columns.name = None
    return wide


def weekly_sales(daily: pd.DataFrame) -> pd.DataFrame:
    """
    XYZ용: 품목 * 주차(wm_yr_wk) 판매량 합. 넓은 형식(index = item_id, 열 = wm_yr_wk).
    config.CLASSIFICATION['complete_weeks_only'] 이면 7일이 다 차지 않은 주(첫 주 6일, 마지막 주 2일)는 빼기 -> 51주.
    덜 찬 주는 주차 번호를 직접 쓰지 않고, 기간 안에서 그 주에 속한 날 수(7 미만)로 판단!
    """
    wide = daily.pivot_table(index="item_id", columns="wm_yr_wk", values="qty", aggfunc="sum")
    if config.CLASSIFICATION["complete_weeks_only"]:
        days_in_week = daily.drop_duplicates("d").groupby("wm_yr_wk").size()
        full_weeks = days_in_week[days_in_week == 7].index
        wide = wide[[w for w in wide.columns if w in full_weeks]]
    wide.columns.name = None
    return wide
