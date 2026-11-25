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
    from src.mock import make_mock_policy_table, make_mock_demand_history

    table = make_mock_policy_table()
    history = make_mock_demand_history(table)
    schema.validate_demand_history(history, table)
    schema.validate_policy_table(table)
    table.to_csv(RESULTS / "mock_policy_table.csv", index=False)
    print(f"가짜 정책 표 {len(table)}개 품목 저장 → results/mock_policy_table.csv")

    try:
        result = simulation.simulate_table(table, history)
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
    history = data_prep.demand_history(daily)

    stats["abc"] = classification.abc_classify(stats).values
    stats["xyz"] = stats["item_id"].map(classification.xyz_classify(data_prep.weekly_sales(daily)))

    proposed_table = policy.build_policy_table(stats)
    schema.validate_policy_table(proposed_table)
    schema.validate_demand_history(history, proposed_table)
    proposed_table.to_csv(RESULTS / "policy_table.csv", index=False)

    # 5.1 분류 결과
    experiments.classification_summary(stats).to_csv(RESULTS / "5_1_classification.csv")

    # 5.2 기준 EOQ · 동일 SL · ABC-XYZ · 비교안 (같은 seed → 같은 수요·리드타임, 공통 난수)
    results = experiments.run_methods(stats, history)
    for name, result in results.items():
        schema.validate_result_table(result)
        result.to_csv(RESULTS / experiments.RESULT_FILES[name], index=False)
    comparison = experiments.compare_with_baseline(results)
    comparison.to_csv(RESULTS / "5_2_comparison.csv", index=False)
    experiments.plot_comparison(comparison, RESULTS / "5_2_comparison.png")

    # 5.3 민감도 분석
    sens = experiments.sensitivity(stats, history)
    sens.to_csv(RESULTS / "5_3_sensitivity.csv", index=False)
    experiments.plot_sensitivity(sens, RESULTS / "5_3_sensitivity.png")

    # 5.4 what-if (혁신 2): 현장 상황이 바뀌면 그룹별 비용·품절이 어떻게 달라지나
    from src import whatif
    wi = whatif.run_scenarios(stats, history)
    wi.to_csv(RESULTS / "5_4_whatif.csv", index=False)
    whatif.plot_whatif(wi, RESULTS / "5_4_whatif.png")
    print("완료 → results/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    RESULTS.mkdir(exist_ok=True)
    run_mock() if args.mock else run_full()
