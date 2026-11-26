"""
Tests of preprocessing and classification. Skipped when the M5 files are not in data/raw.

Expected values were computed with the current config (CA_1, HOUSEHOLD_1, d_1577 ... d_1941, thresholds 0.80/0.95,
0.5/1.0, 28 days). If the config scope changes these tests are skipped and the expected values must be recomputed.
"""

from pathlib import Path

import pandas as pd
import pytest

import config
from src import classification, data_prep, policy, schema

EXPECTED_SCOPE = {
    "store_id": "CA_1", "dept_id": "HOUSEHOLD_1", "start_d": "d_1577", "end_d": "d_1941",
    "trailing_zero_days": 28,
}
EXPECTED_CUTOFFS = {"abc_cutoffs": (0.80, 0.95), "xyz_cutoffs": (0.5, 1.0)}

RAW_FILES = ["sales_train_evaluation.csv", "calendar.csv", "sell_prices.csv"]


@pytest.fixture(scope="module")
def built():
    raw = Path(config.DATA["raw_dir"])
    if not all((raw / f).exists() for f in RAW_FILES):
        pytest.skip("M5 files not found in data/raw/")
    if any(config.DATA.get(k) != v for k, v in EXPECTED_SCOPE.items()) or \
            any(tuple(config.CLASSIFICATION[k]) != v for k, v in EXPECTED_CUTOFFS.items()):
        pytest.skip("config scope or thresholds changed; expected values must be recomputed")
    sales, calendar, prices = data_prep.load_raw()
    daily = data_prep.to_item_daily(sales, calendar)
    daily = data_prep.attach_prices(daily, prices)
    stats = data_prep.item_stats(daily)
    history = data_prep.demand_history(daily)
    weekly = data_prep.weekly_sales(daily)
    stats["abc"] = classification.abc_classify(stats).values
    stats["xyz"] = stats["item_id"].map(classification.xyz_classify(weekly))
    return {"daily": daily, "stats": stats, "history": history, "weekly": weekly}


def test_item_count(built):
    assert built["stats"]["item_id"].nunique() == 522
    excluded = {"HOUSEHOLD_1_441", "HOUSEHOLD_1_092", "HOUSEHOLD_1_541"}
    assert not excluded & set(built["stats"]["item_id"])


def test_daily_columns(built):
    cols = {"item_id", "d", "date", "wm_yr_wk", "qty", "price", "revenue"}
    assert cols <= set(built["daily"].columns)
    assert built["daily"]["price"].notna().all()
    assert len(built["daily"]) == 522 * 365


def test_item_stats_values(built):
    s = built["stats"].set_index("item_id")
    assert s["revenue_total"].sum() == pytest.approx(1078701.25, abs=0.05)
    r = s.loc["HOUSEHOLD_1_001"]
    assert r["unit_price"] == pytest.approx(5.97, abs=1e-3)
    assert r["demand_mean"] == pytest.approx(0.7178, abs=1e-3)
    assert r["demand_std"] == pytest.approx(0.8882, abs=1e-3)   # ddof=0
    assert r["revenue_total"] == pytest.approx(1564.14, abs=0.01)


def test_demand_history(built):
    h = built["history"]
    assert h.shape == (522, 365)
    assert list(h.columns) == list(range(365))
    # first 5 days of the first item (d_1577 ... d_1581)
    assert h.loc["HOUSEHOLD_1_001"].iloc[:5].tolist() == [0, 2, 0, 1, 0]
    assert (h == 0).to_numpy().mean() == pytest.approx(0.459, abs=0.001)


def test_weekly_sales(built):
    assert built["weekly"].shape[1] == 51
    assert 11517 not in built["weekly"].columns and 11617 not in built["weekly"].columns


def test_abc_xyz_grid(built):
    s = built["stats"]
    assert s["abc"].value_counts().to_dict() == {"A": 264, "B": 149, "C": 109}
    assert s["xyz"].value_counts().to_dict() == {"X": 251, "Y": 212, "Z": 59}
    grid = pd.crosstab(s["abc"], s["xyz"]).reindex(index=list("ABC"), columns=list("XYZ"))
    assert grid.values.tolist() == [[177, 74, 13], [59, 80, 10], [15, 58, 36]]


def test_policy_table_connects(built):
    table = policy.build_policy_table(built["stats"])
    schema.validate_policy_table(table)
    schema.validate_demand_history(built["history"], table)
