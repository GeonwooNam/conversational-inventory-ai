"""
전체 실행.

  python main.py          # 실제 데이터 (data/raw 에 M5 필요)
  python main.py --mock   # 가짜 정책 표로 시뮬레이션만 확인
"""

import argparse
from pathlib import Path

from src import schema, policy, simulation

RESULTS = Path("results")


def run_mock():
    from src.mock import make_mock_policy_table

    table = make_mock_policy_table()
    schema.validate_policy_table(table)
    table.to_csv(RESULTS / "mock_policy_table.csv", index=False)
    print(f"가짜 정책 표 {len(table)}개 품목 저장 → results/mock_policy_table.csv")

    try:
        result = simulation.simulate_table(table)
    except NotImplementedError:
        print("시뮬레이션 엔진 미구현 (src/simulation.py)")
        return
    schema.validate_result_table(result)
    result.to_csv(RESULTS / "mock_result.csv", index=False)
    print("결과 저장 → results/mock_result.csv")


def run_full():
    from src import data_prep, classification, experiments

    sales, calendar, prices = data_prep.load_raw()
    daily = data_prep.to_item_daily(sales, calendar)
    daily = data_prep.attach_prices(daily, prices)
    stats = data_prep.item_stats(daily)

    stats["abc"] = classification.abc_classify(stats).values
    stats["xyz"] = stats["item_id"].map(classification.xyz_classify(daily))

    proposed_table = policy.build_policy_table(stats)
    baseline_table = policy.build_baseline_table(proposed_table)
    schema.validate_policy_table(proposed_table)
    proposed_table.to_csv(RESULTS / "policy_table.csv", index=False)

    proposed = simulation.simulate_table(proposed_table)
    baseline = simulation.simulate_table(baseline_table)

    experiments.classification_summary(proposed_table).to_csv(RESULTS / "5_1_classification.csv")
    experiments.compare_with_baseline(proposed, baseline).to_csv(RESULTS / "5_2_comparison.csv")
    experiments.sensitivity(stats).to_csv(RESULTS / "5_3_sensitivity.csv")
    print("완료 → results/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    RESULTS.mkdir(exist_ok=True)
    run_mock() if args.mock else run_full()
