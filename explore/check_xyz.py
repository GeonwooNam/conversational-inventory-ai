"""
M5 데이터에서 ABC-XYZ 분포가 실험에 쓸 만한지 확인하는 스크립트. (src/ 는 건드리지 않음)

실행 (레포 루트에서):  python explore/check_xyz.py
출력: 터미널 표 + explore/xyz_check.md

분류 기준값은 config.CLASSIFICATION 에서 가져온다.
  - ABC: 매출 내림차순 누적 비중(자기 자신 포함)이 abc_cutoffs[0] 이하면 A, abc_cutoffs[1] 이하면 B, 나머지 C
  - XYZ: CV = 표준편차(모집단, ddof=0) / 평균. xyz_cutoffs[0] 이하 X, xyz_cutoffs[1] 이하 Y, 나머지 Z
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from tabulate import tabulate

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config  # noqa: E402

# 이번 확인용 범위 (사용자 지정)
STORE = "CA_1"
DEPTS = ["HOUSEHOLD_1", "FOODS_3", "HOUSEHOLD_2"]
D_START, D_END = 1577, 1941          # 마지막 365일
DAY_COLS = [f"d_{i}" for i in range(D_START, D_END + 1)]

ABC_CUT = config.CLASSIFICATION["abc_cutoffs"]
XYZ_CUT = config.CLASSIFICATION["xyz_cutoffs"]
RAW = ROOT / config.DATA["raw_dir"]
OUT_MD = Path(__file__).resolve().parent / "xyz_check.md"

lines = []      # md 저장용
notes = []      # 이상한 점


def out(text=""):
    print(text)
    lines.append(text)


def table(df, index=True):
    out(tabulate(df, headers="keys", tablefmt="github", showindex=index, floatfmt=".3f"))
    out()


# ---------------------------------------------------------------
# 1) 데이터 읽기: 판매 파일은 청크로 읽으며 필요한 매장·부서 줄만 남긴다
# ---------------------------------------------------------------
cal = pd.read_csv(RAW / "calendar.csv")
cal = cal[cal["d"].isin(DAY_COLS)].copy()
cal["month_key"] = cal["year"] * 100 + cal["month"]
assert len(cal) == 365, "기간이 365일이 아님"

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

# 가격 데이터 자체 점검
dup = prices.duplicated(["item_id", "wm_yr_wk"]).sum()
if dup:
    notes.append(f"sell_prices 에 (품목, 주) 중복 {dup}건")
bad_price = (prices["sell_price"].isna() | (prices["sell_price"] <= 0)).sum()
if bad_price:
    notes.append(f"가격이 비었거나 0 이하인 행 {bad_price}건")

# 덜 찬 구간(주·월) 확인
week_days = cal.groupby("wm_yr_wk").size()
month_days = cal.groupby("month_key").size()
partial_w = week_days[week_days < 7]
full_month_len = pd.to_datetime(cal["date"]).groupby(cal["month_key"]).first().dt.days_in_month
partial_m = month_days[month_days < full_month_len]
notes.append(
    f"기간 경계 때문에 덜 찬 구간이 있음: 주 {len(weeks)}개 중 {len(partial_w)}개 "
    f"({', '.join(f'{k}={v}일' for k, v in partial_w.items())}), "
    f"월 {len(month_days)}개 중 {len(partial_m)}개 "
    f"({', '.join(f'{k}={v}일' for k, v in partial_m.items())}). "
    "덜 찬 구간은 합계가 작게 잡혀 CV를 키운다 → 아래 '덜 찬 구간 제외 시' 비교 참고"
)


# ---------------------------------------------------------------
# 2) 분류 함수
# ---------------------------------------------------------------
def abc(revenue: pd.Series) -> pd.Series:
    r = revenue.sort_values(ascending=False)
    cum = r.cumsum() / r.sum()
    cls = np.where(cum <= ABC_CUT[0], "A", np.where(cum <= ABC_CUT[1], "B", "C"))
    return pd.Series(cls, index=r.index).reindex(revenue.index)


def cv_by(qty_long: pd.DataFrame, key: str, drop_keys=None) -> pd.Series:
    """qty_long: item_id, key, qty. key 단위로 합한 뒤 품목별 CV."""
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
# 3) 부서별 확인
# ---------------------------------------------------------------
out(f"# M5 ABC-XYZ 분포 확인 ({STORE}, d_{D_START}~d_{D_END})")
out()
out(f"- 기간: {cal['date'].iloc[0]} ~ {cal['date'].iloc[-1]} (365일)")
out(f"- ABC 기준(누적 매출 비중): {ABC_CUT}, XYZ 기준(CV): {XYZ_CUT}  ← config.CLASSIFICATION")
out("- CV는 모집단 표준편차(ddof=0) 사용")
out()

overview, combos = [], []
d2w = dict(zip(cal["d"], cal["wm_yr_wk"]))
d2m = dict(zip(cal["d"], cal["month_key"]))

for dept in DEPTS:
    s = sales[sales["dept_id"] == dept].set_index("item_id")[DAY_COLS]
    n_total = len(s)

    # 가격 없는 주가 하나라도 있는 품목 제외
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
        notes.append(f"{dept}: 남은 품목인데 가격이 빈 행 {long['sell_price'].isna().sum()}건")
    long["revenue"] = long["qty"] * long["sell_price"]

    revenue = long.groupby("item_id")["revenue"].sum()
    a = abc(revenue)
    zero_ratio = (long["qty"] == 0).mean()

    # 기간 끝 28일 연속 판매 0 (단종·입고 중단 의심)
    tail_zero = (s.iloc[:, -28:].sum(axis=1) == 0).sum()
    if tail_zero:
        notes.append(f"{dept}: 남은 품목 중 마지막 28일 판매가 전부 0인 품목 {tail_zero}개 (단종·재고 없음 의심)")

    overview.append({
        "부서": dept, "전체": n_total,
        "제외_가격없는주": int(no_price.sum()),
        "제외_판매합0": int((zero_sales & ~no_price).sum()),
        "(두 사유 모두)": int((zero_sales & no_price).sum()),
        "남은 품목": int(keep.sum()),
        "판매0인 날 비율": zero_ratio,
    })

    out(f"## {dept}")
    out()
    out(f"전체 {n_total}개 → 가격 없는 주 있음 {int(no_price.sum())}개 제외, "
        f"판매합 0 {int((zero_sales & ~no_price).sum())}개 추가 제외 → 남은 {int(keep.sum())}개")
    out(f"(판매합 0이면서 가격 없는 주도 있는 품목 {int((zero_sales & no_price).sum())}개는 가격 사유로 셈)")
    out()
    out(f"일별 판매량 0인 날 비율: {zero_ratio:.1%}")
    out()
    abc_cnt = a.value_counts().reindex(list("ABC"), fill_value=0)
    out("ABC 분포: " + ", ".join(f"{k} {v}개" for k, v in abc_cnt.items()))
    out()

    for unit, key, partial in [("주별", "wm_yr_wk", partial_w.index), ("월별", "month_key", partial_m.index)]:
        cv = cv_by(long, key)
        n_bad = int((~np.isfinite(cv)).sum())
        if n_bad:
            notes.append(f"{dept} {unit}: CV가 NaN/inf인 품목 {n_bad}개")
        x = xyz(cv)
        g = grid(a, x)

        # 덜 찬 구간 제외 시 XYZ가 바뀌는 품목 수
        x2 = xyz(cv_by(long, key, drop_keys=partial))
        changed = int((x != x2).sum())
        g2 = grid(a, x2)

        xyz_cnt = x.value_counts().reindex(list("XYZ"), fill_value=0)
        out(f"### {unit} XYZ (CV 중앙값 {cv.median():.2f})")
        out()
        out("XYZ 분포: " + ", ".join(f"{k} {v}개" for k, v in xyz_cnt.items()))
        out()
        table(g.astype(str))
        out(f"덜 찬 {unit[0]} 구간을 빼고 계산하면 XYZ가 바뀌는 품목: {changed}개 / {len(x)}개")
        out()

        cells = g.values.ravel()
        p = cells / cells.sum()
        ent = -(p[p > 0] * np.log(p[p > 0])).sum() / np.log(9)
        cells2 = g2.values.ravel()
        combos.append({
            "부서": dept, "집계": unit, "품목 수": int(cells.sum()),
            "균등도(엔트로피, 1=완전균등)": ent,
            "최소 그룹": int(cells.min()),
            "0개 그룹": int((cells == 0).sum()),
            "5개 미만 그룹": int((cells < 5).sum()),
            "(덜 찬 구간 제외 시) 5개 미만 그룹": int((cells2 < 5).sum()),
        })

# ---------------------------------------------------------------
# 4) 요약
# ---------------------------------------------------------------
out("## 요약")
out()
out("### 부서별 품목 처리")
out()
table(pd.DataFrame(overview).assign(**{"판매0인 날 비율": lambda d: d["판매0인 날 비율"].map("{:.1%}".format)}),
      index=False)

cdf = pd.DataFrame(combos).sort_values("균등도(엔트로피, 1=완전균등)", ascending=False)
out("### 부서 × 집계 단위별 9개 그룹 채움 (균등도 높은 순)")
out()
table(cdf, index=False)

best = cdf.iloc[0]
out(f"- 9개 그룹이 가장 고르게 채워지는 조합: **{best['부서']} · {best['집계']}** "
    f"(균등도 {best['균등도(엔트로피, 1=완전균등)']:.3f}, 최소 그룹 {best['최소 그룹']}개)")
weak = cdf[cdf["5개 미만 그룹"] > 0]
if len(weak):
    for _, r in weak.iterrows():
        out(f"- 0개 또는 5개 미만 그룹이 있는 조합: {r['부서']} · {r['집계']} "
            f"(최소 그룹 {r['최소 그룹']}개, 0개 그룹 {r['0개 그룹']}개, 5개 미만 그룹 {r['5개 미만 그룹']}개)")
else:
    out("- 0개이거나 5개 미만인 그룹이 있는 조합: 없음")
out()

out("### 계산 중 확인된 점")
out()
for n in notes:
    out(f"- {n}")
out()

OUT_MD.write_text("\n".join(lines), encoding="utf-8")
print(f"저장 → {OUT_MD.relative_to(ROOT)}")
