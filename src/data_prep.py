"""
Preprocessing of the M5 data.

The three data files:
1. sales_train_evaluation.csv  (about 117 MB)
    one row = store x item (30,490 rows)
    first columns: id, item_id, dept_id, cat_id, store_id, state_id
    then: d_1, d_2, ..., d_1941 => one column per day, the value is units sold that day

2. calendar.csv
    d (day number such as d_1) -> date (actual date), wm_yr_wk (week number)
    The event / SNAP columns are not used.

3. sell_prices.csv  (about 194 MB)
    store_id, item_id, wm_yr_wk, sell_price (USD)
    Weekly prices. No row for weeks before an item went on sale.

Data scope: config.DATA (CA_1, HOUSEHOLD_1, d_1577 ... d_1941).

Steps:
  1) filter the sales file by store_id and dept_id
  2) melt into a long table (item_id, d, qty)
  3) join the calendar -> add date and wm_yr_wk, drop days outside the period
  4) join prices (store_id, item_id, wm_yr_wk) -> revenue = qty * price
  5) exclude: items with a week without a price in the period (launched mid-period), items with zero sales in the year,
     items with zero sales in the last 28 days of the period (`config.DATA['trailing_zero_days']`, likely discontinued)
  6) summary per item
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
    Read the three original files and return (sales, calendar, prices).
      sales    : rows of the config store and department only; columns item_id, store_id, dept_id + the period days
      calendar : days inside the period only (d, date, wm_yr_wk)
      prices   : rows of the config store only (store_id, item_id, wm_yr_wk, sell_price)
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
    Steps 1-3.
    Output columns: item_id, d, date, wm_yr_wk, qty
    """
    store, dept = config.DATA["store_id"], config.DATA["dept_id"]
    days = _period_days()

    # 1) store & department filter (already done in load_raw, repeated in case of other input)
    s = sales[(sales["store_id"] == store) & (sales["dept_id"] == dept)]

    # 2) wide format (days as columns) -> long format (one row = item x day)
    long = s.melt(id_vars="item_id", value_vars=days, var_name="d", value_name="qty")

    # 3) join the calendar on d to get the date and week. Inner join, so days outside the period are dropped.
    cal = calendar[calendar["d"].isin(days)][["d", "date", "wm_yr_wk"]]
    daily = long.merge(cal, on="d", how="inner")

    daily = daily.assign(_dn=_d_num(daily["d"])).sort_values(["item_id", "_dn"]).drop(columns="_dn")
    return daily[["item_id", "d", "date", "wm_yr_wk", "qty"]].reset_index(drop=True)


def attach_prices(daily: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """
    Steps 4-5.
    Output columns: item_id, d, date, wm_yr_wk, qty, price, revenue  (d is used to sort by day in demand_history)
    Prints the number of excluded items (reported in Section 4.2 of the paper).

    Exclusion rules (an item that meets several rules is counted under the first one):
      1) items with at least one week without a price in the period (launched mid-period)
      2) items whose total sales over the 365 days are 0
      3) items with zero sales in the last trailing_zero_days (28) days of the period (likely discontinued)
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
    print(f"[preprocessing] items in total: {n_total}")
    print(f"[preprocessing] excluded 1) week without a price: {int(r1.sum())} {sorted(r1[r1].index)}")
    print(f"[preprocessing] excluded 2) zero sales in the year: {int(r2.sum())} {sorted(r2[r2].index)}")
    print(f"[preprocessing] excluded 3) zero sales in the last {tail_days} days: {int(r3.sum())} {sorted(r3[r3].index)}")
    print(f"[preprocessing] items kept: {n_total - int(drop.sum())}")

    out = out[~out["item_id"].isin(drop[drop].index)]
    out = out.sort_values(["item_id", "_dn"]).drop(columns="_dn").reset_index(drop=True)
    assert out["price"].notna().all(), "rows without a price remain after exclusion"
    return out[["item_id", "d", "date", "wm_yr_wk", "qty", "price", "revenue"]]


def item_stats(daily: pd.DataFrame) -> pd.DataFrame:
    """
    Step 6. Summary per item.
    Output columns:
      item_id
      unit_price     mean of the weekly prices in the period (simple mean, each week counted once, not day-weighted)
      demand_mean    mean daily sales over the 365 days
      demand_std     standard deviation of daily sales over the 365 days (population std, ddof=0)
      revenue_total  total revenue in the period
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
    Demand history for the simulation bootstrap (format of schema.validate_demand_history).
    index = item_id, columns = 0..364, value = units sold that day
    column 0 = first day of the period (d_1577), column 364 = last day (d_1941).
    """
    wide = daily.pivot(index="item_id", columns="d", values="qty")
    ordered = sorted(wide.columns, key=lambda d: int(d[2:])) 
    wide = wide[ordered].astype(int)
    wide.columns = range(len(ordered))
    wide.columns.name = None
    return wide


def weekly_sales(daily: pd.DataFrame) -> pd.DataFrame:
    """
    For XYZ: total sales per item x week (wm_yr_wk). Wide format (index = item_id, columns = wm_yr_wk).
    If config.CLASSIFICATION['complete_weeks_only'], weeks with fewer than 7 days (first week 6 days, last week 2 days)
    are dropped -> 51 weeks. Partial weeks are found by the number of period days in the week (< 7),
    not by hard-coded week numbers.
    """
    wide = daily.pivot_table(index="item_id", columns="wm_yr_wk", values="qty", aggfunc="sum")
    if config.CLASSIFICATION["complete_weeks_only"]:
        days_in_week = daily.drop_duplicates("d").groupby("wm_yr_wk").size()
        full_weeks = days_in_week[days_in_week == 7].index
        wide = wide[[w for w in wide.columns if w in full_weeks]]
    wide.columns.name = None
    return wide
