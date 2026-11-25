"""
가짜 정책 표. 실제 데이터 쪽이 끝나기 전에 시뮬레이션 담당이 이걸로 먼저 작업한다.
형식은 schema.POLICY_TABLE_COLUMNS 와 같다.
"""

import numpy as np
import pandas as pd

import config
from src import policy as pol


def make_mock_policy_table(n_items: int = 30, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    groups = list(config.GROUP_POLICY)
    rows = []
    for i in range(n_items):
        group = groups[i % len(groups)]
        abc, xyz = group[0], group[1]
        mean = float(rng.uniform(5, 50))
        cv = {"X": 0.3, "Y": 0.7, "Z": 1.3}[xyz]
        std = mean * cv
        price = float(rng.uniform(1, 20))
        rows.append(
            pol.build_policy_row(
                item_id=f"MOCK_{i:03d}",
                abc=abc,
                xyz=xyz,
                unit_price=price,
                demand_mean=mean,
                demand_std=std,
            )
        )
    return pd.DataFrame(rows)
