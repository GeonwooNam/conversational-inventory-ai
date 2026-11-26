"""
Preliminary check: is the ABC-XYZ distribution of the M5 data usable for the experiment? (does not use src/)
Compares three departments and weekly vs monthly CV, which led to the choice of HOUSEHOLD_1 with weekly CV.

Run (from the repository root):  python explore/check_xyz.py   (needs tabulate)
Output: tables in the terminal + explore/xyz_check.md

Classification thresholds come from config.CLASSIFICATION.
  - ABC: cumulative revenue share (descending, including the item) <= abc_cutoffs[0] -> A, <= abc_cutoffs[1] -> B, else C
  - XYZ: CV = std (population, ddof=0) / mean. <= xyz_cutoffs[0] -> X, <= xyz_cutoffs[1] -> Y, else Z
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from tabulate import tabulate

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402

# scope of this check
STORE = "CA_1"
DEPTS = ["HOUSEHOLD_1", "FOODS_3", "HOUSEHOLD_2"]
D_START, D_END = 1577, 1941          # last 365 days
DAY_COLS = [f"d_{i}" for i in range(D_START, D_END + 1)]

ABC_CUT = config.CLASSIFICATION["abc_cutoffs"]
XYZ_CUT = config.CLASSIFICATION["xyz_cutoffs"]
RAW = ROOT / config.DATA["raw_dir"]
OUT_MD = Path(__file__).resolve().parent / "xyz_check.md"

lines = []      # lines for the md file
notes = []      # things worth noting


def out(text=""):
    print(text)
    lines.append(text)


def table(df, index=True):
    out(tabulate(df, headers="keys", tablefmt="github", showindex=index, floatfmt=".3f"))
    out()


# ---------------------------------------------------------------
# 1) read data: the sales file is read in chunks, keeping only the store and departments needed
# ---------------------------------------------------------------
cal = pd.read_csv(RAW / "calendar.csv")
cal = cal[cal["d"].isin(DAY_COLS)].copy()
cal["month_key"] = cal["year"] * 100 + cal["month"]
assert len(cal) == 365, "period is not 365 days"

id_cols = ["item_id", "dept_id", "store_id"]
parts = []
for chunk in pd.read_csv(RAW / "sales_train_evaluation.csv", chunksize=3000):
    keep = chunk[(chunk["store_id"] == STORE) & (chunk["dept_id"].isin(DEPTS))]
    if len(keep):
        parts.append(keep[id_cols + DAY_COLS].copy())
    del chunk
sales = pd.concat(parts, ignore_index=True)

weeks = sorted(cal["wm_yr_wk"].unique())
prices = pd.read_csv(RAW / "sell_prices.csv")
prices = prices[(prices["store_id"] == STORE)
                & (prices["item_id"].isin(sales["item_id"]))
                & (prices["wm_yr_wk"].isin(weeks))]

# check the price data itself
dup = prices.duplicated(["item_id", "wm_yr_wk"]).sum()
if dup:
    notes.append(f"sell_prices: {dup} duplicate (item, week) rows")
bad_price = (prices["sell_price"].isna() | (prices["sell_price"] <= 0)).sum()
if bad_price:
    notes.append(f"{bad_price} rows with a missing or non-positive price")

# partial periods (weeks, months)
week_days = cal.groupby("wm_yr_wk").size()
month_days = cal.groupby("month_key").size()
partial_w = week_days[week_days < 7]
full_month_len = pd.to_datetime(cal["date"]).groupby(cal["month_key"]).first().dt.days_in_month
partial_m = month_days[month_days < full_month_len]
notes.append(
    f"The period boundaries create partial periods: {len(partial_w)} of {len(weeks)} weeks "
    f"({', '.join(f'{k}={v} days' for k, v in partial_w.items())}), "
    f"{len(partial_m)} of {len(month_days)} months "
    f"({', '.join(f'{k}={v} days' for k, v in partial_m.items())}). "
    "Partial periods have small totals and inflate the CV -> see 'without partial periods' below"
)


# ---------------------------------------------------------------
# 2) classification functions
# ---------------------------------------------------------------
def abc(revenue: pd.Series) -> pd.Series:
    r = revenue.sort_values(ascending=False)
    cum = r.cumsum() / r.sum()
    cls = np.where(cum <= ABC_CUT[0], "A", np.where(cum <= ABC_CUT[1], "B", "C"))
    return pd.Series(cls, index=r.index).reindex(revenue.index)


def cv_by(qty_long: pd.DataFrame, key: str, drop_keys=None) -> pd.Series:
    """qty_long: item_id, key, qty. Sum by key, then CV per item."""
    g = qty_long.groupby(["item_id", key])["qty"].sum()
    if drop_keys is not None:
        g = g[~g.index.get_level_values(key).isin(drop_keys)]
    g = g.unstack(key)
    return g.std(axis=1, ddof=0) / g.mean(axis=1)


def xyz(cv: pd.Series) -> pd.Series:
    return pd.Series(np.where(cv <= XYZ_CUT[0], "X", np.where(cv <= XYZ_CUT[1], "Y", "Z")),
                     index=cv.index)


def grid(a: pd.Series, x: pd.Series) -> pd.DataFrame:
    t = pd.crosstab(a, x).reindex(index=list("ABC"), columns=list("XYZ"), fill_value=0).astype(int)
    t.index.name, t.columns.name = "ABC", None
    return t


# ---------------------------------------------------------------
# 3) check by department
# ---------------------------------------------------------------
out(f"# M5 ABC-XYZ distribution check ({STORE}, d_{D_START} ... d_{D_END})")
out()
out(f"- Period: {cal['date'].iloc[0]} to {cal['date'].iloc[-1]} (365 days)")
out(f"- ABC thresholds (cumulative revenue share): {ABC_CUT}, XYZ thresholds (CV): {XYZ_CUT}  <- config.CLASSIFICATION")
out("- CV uses the population standard deviation (ddof=0)")
out()

overview, combos = [], []
d2w = dict(zip(cal["d"], cal["wm_yr_wk"]))
d2m = dict(zip(cal["d"], cal["month_key"]))

for dept in DEPTS:
    s = sales[sales["dept_id"] == dept].set_index("item_id")[DAY_COLS]
    n_total = len(s)

    # exclude items with any week without a price
    n_weeks_priced = prices.groupby("item_id")["wm_yr_wk"].nunique().reindex(s.index, fill_value=0)
    no_price = n_weeks_priced < len(weeks)
    zero_sales = s.sum(axis=1) == 0
    keep = ~no_price & ~zero_sales
    s = s[keep]

    long = s.reset_index().melt(id_vars="item_id", var_name="d", value_name="qty")
    long["wm_yr_wk"] = long["d"].map(d2w)
    long["month_key"] = long["d"].map(d2m)
    long = long.merge(prices[["item_id", "wm_yr_wk", "sell_price"]],
                      on=["item_id", "wm_yr_wk"], how="left")
    if long["sell_price"].isna().any():
        notes.append(f"{dept}: {long['sell_price'].isna().sum()} rows without a price among kept items")
    long["revenue"] = long["qty"] * long["sell_price"]

    revenue = long.groupby("item_id")["revenue"].sum()
    a = abc(revenue)
    zero_ratio = (long["qty"] == 0).mean()

    # zero sales in the last 28 days (likely discontinued or out of stock)
    tail_zero = (s.iloc[:, -28:].sum(axis=1) == 0).sum()
    if tail_zero:
        notes.append(f"{dept}: {tail_zero} kept items have zero sales in the last 28 days (likely discontinued or out of stock)")

    overview.append({
        "department": dept, "total": n_total,
        "excluded_no_price_week": int(no_price.sum()),
        "excluded_zero_sales": int((zero_sales & ~no_price).sum()),
        "(both reasons)": int((zero_sales & no_price).sum()),
        "kept": int(keep.sum()),
        "zero-sales day share": zero_ratio,
    })

    out(f"## {dept}")
    out()
    out(f"{n_total} items -> {int(no_price.sum())} excluded for a week without a price, "
        f"{int((zero_sales & ~no_price).sum())} more for zero sales -> {int(keep.sum())} kept")
    out(f"({int((zero_sales & no_price).sum())} items with both zero sales and a week without a price are counted "
        "under the price reason)")
    out()
    out(f"Share of days with zero sales: {zero_ratio:.1%}")
    out()
    abc_cnt = a.value_counts().reindex(list("ABC"), fill_value=0)
    out("ABC distribution: " + ", ".join(f"{k} {v}" for k, v in abc_cnt.items()))
    out()

    for unit, key, partial in [("Weekly", "wm_yr_wk", partial_w.index), ("Monthly", "month_key", partial_m.index)]:
        cv = cv_by(long, key)
        n_bad = int((~np.isfinite(cv)).sum())
        if n_bad:
            notes.append(f"{dept} {unit}: {n_bad} items with NaN/inf CV")
        x = xyz(cv)
        g = grid(a, x)

        # number of items whose XYZ changes without partial periods
        x2 = xyz(cv_by(long, key, drop_keys=partial))
        changed = int((x != x2).sum())
        g2 = grid(a, x2)

        xyz_cnt = x.value_counts().reindex(list("XYZ"), fill_value=0)
        out(f"### {unit} XYZ (median CV {cv.median():.2f})")
        out()
        out("XYZ distribution: " + ", ".join(f"{k} {v}" for k, v in xyz_cnt.items()))
        out()
        table(g.astype(str))
        out(f"Items whose XYZ changes when partial periods are dropped: {changed} / {len(x)}")
        out()

        cells = g.values.ravel()
        p = cells / cells.sum()
        ent = -(p[p > 0] * np.log(p[p > 0])).sum() / np.log(9)
        cells2 = g2.values.ravel()
        combos.append({
            "department": dept, "period": unit, "items": int(cells.sum()),
            "evenness (entropy, 1 = uniform)": ent,
            "smallest group": int(cells.min()),
            "empty groups": int((cells == 0).sum()),
            "groups < 5": int((cells < 5).sum()),
            "groups < 5 (without partial periods)": int((cells2 < 5).sum()),
        })

# ---------------------------------------------------------------
# 4) summary
# ---------------------------------------------------------------
out("## Summary")
out()
out("### Items by department")
out()
table(pd.DataFrame(overview).assign(**{"zero-sales day share": lambda d: d["zero-sales day share"].map("{:.1%}".format)}),
      index=False)

cdf = pd.DataFrame(combos).sort_values("evenness (entropy, 1 = uniform)", ascending=False)
out("### Filling of the 9 groups by department x period (most even first)")
out()
table(cdf, index=False)

best = cdf.iloc[0]
out(f"- Most even filling of the 9 groups: **{best['department']} / {best['period']}** "
    f"(evenness {best['evenness (entropy, 1 = uniform)']:.3f}, smallest group {best['smallest group']} items)")
weak = cdf[cdf["groups < 5"] > 0]
if len(weak):
    for _, r in weak.iterrows():
        out(f"- Combination with empty or small (< 5) groups: {r['department']} / {r['period']} "
            f"(smallest group {r['smallest group']}, empty groups {r['empty groups']}, groups < 5 {r['groups < 5']})")
else:
    out("- No combination has empty or small (< 5) groups")
out()

out("### Notes")
out()
for n in notes:
    out(f"- {n}")
out()

OUT_MD.write_text("\n".join(lines), encoding="utf-8")
print(f"Saved -> {OUT_MD.relative_to(ROOT)}")
