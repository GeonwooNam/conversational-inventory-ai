import numpy as np
import pandas as pd

import config


def abc_classify(stats: pd.DataFrame) -> pd.Series:
    """
    Assign A/B/C by cumulative revenue share.
    Input: table with item_id and revenue_total columns
    Output: 'A'/'B'/'C' Series in the same order as the input

    Rule: sort by revenue (descending); cumulative share = cumulative revenue / total revenue (including the item).
      Cumulative share <= abc_cutoffs[0] (0.80) -> A, <= abc_cutoffs[1] (0.95) -> B, otherwise C.
      (the item that pushes the share past 80% goes to B, not A)
    """
    cut_a, cut_b = config.CLASSIFICATION["abc_cutoffs"]
    rev = stats["revenue_total"].sort_values(ascending=False, kind="mergesort")
    cum_share = rev.cumsum() / rev.sum()
    cls = np.where(cum_share <= cut_a, "A", np.where(cum_share <= cut_b, "B", "C"))
    return pd.Series(cls, index=rev.index, name="abc").reindex(stats.index)


def xyz_classify(weekly: pd.DataFrame) -> pd.Series:
    """
    Assign X/Y/Z by the coefficient of variation CV = std / mean of weekly sales (output of data_prep.weekly_sales).
    Weekly, because daily sales have so many zero days that almost every item would be Z. Partial weeks are already
    removed in weekly_sales. The standard deviation is the population std (ddof=0).
    Output: 'X'/'Y'/'Z' Series indexed by item_id

    Rule: CV <= xyz_cutoffs[0] (0.5) -> X, <= xyz_cutoffs[1] (1.0) -> Y, otherwise Z.
    """
    cut_x, cut_y = config.CLASSIFICATION["xyz_cutoffs"]
    cv = weekly.std(axis=1, ddof=0) / weekly.mean(axis=1)
    cls = np.where(cv <= cut_x, "X", np.where(cv <= cut_y, "Y", "Z"))
    return pd.Series(cls, index=weekly.index, name="xyz")
