"""
Run everything.

  python main.py          # real data (needs M5 in data/raw)
  python main.py --mock   # simulation only, on a mock policy table
  python main.py --only lost-sale-class   # only the lost-sale-cost-by-class experiment (about 2-3 minutes)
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
    print(f"Saved mock policy table ({len(table)} items) -> results/mock_policy_table.csv")

    result = simulation.simulate_table(table, history)
    schema.validate_result_table(result)
    result.to_csv(RESULTS / "mock_result.csv", index=False)
    print("Saved result -> results/mock_result.csv")


def load_data():
    """M5 -> item statistics with ABC and XYZ classes, and the demand history."""
    from src import data_prep, classification

    sales, calendar, prices = data_prep.load_raw()
    daily = data_prep.to_item_daily(sales, calendar)
    daily = data_prep.attach_prices(daily, prices)
    stats = data_prep.item_stats(daily)
    history = data_prep.demand_history(daily)

    stats["abc"] = classification.abc_classify(stats).values
    stats["xyz"] = stats["item_id"].map(classification.xyz_classify(data_prep.weekly_sales(daily)))
    return stats, history


def run_lost_sale_by_class(stats, history):
    """Lost-sale cost by ABC class (config.LOST_SALE_BY_CLASS)."""
    from src import experiments

    out = experiments.lost_sale_by_class(stats, history)
    out.to_csv(RESULTS / "5_3_lost_sale_by_class.csv", index=False)
    experiments.plot_lost_sale_by_class(out, RESULTS / "5_3_lost_sale_by_class.png")
    print("Saved -> results/5_3_lost_sale_by_class.csv, .png")


def run_full():
    from src import experiments, whatif

    stats, history = load_data()
    proposed_table = policy.build_policy_table(stats)
    schema.validate_policy_table(proposed_table)
    schema.validate_demand_history(history, proposed_table)
    proposed_table.to_csv(RESULTS / "policy_table.csv", index=False)

    # 5.1 classification result
    experiments.classification_summary(stats).to_csv(RESULTS / "5_1_classification.csv")

    # 5.2 Baseline EOQ, Uniform SL, ABC-XYZ, Variant (same seed -> same demand and lead times, common random numbers)
    results = experiments.run_methods(stats, history)
    for name, result in results.items():
        schema.validate_result_table(result)
        result.to_csv(RESULTS / experiments.RESULT_FILES[name], index=False)
    comparison = experiments.compare_with_baseline(results)
    comparison.to_csv(RESULTS / "5_2_comparison.csv", index=False)
    experiments.plot_comparison(comparison, RESULTS / "5_2_comparison.png")

    # 5.3 sensitivity analysis
    sens = experiments.sensitivity(stats, history)
    sens.to_csv(RESULTS / "5_3_sensitivity.csv", index=False)
    experiments.plot_sensitivity(sens, RESULTS / "5_3_sensitivity.png")

    # 5.3 lost-sale cost by ABC class: does differentiation pay off when stockout losses differ by class?
    run_lost_sale_by_class(stats, history)

    # 5.4 what-if: how cost and stockouts by group change when conditions change
    wi = whatif.run_scenarios(stats, history)
    wi.to_csv(RESULTS / "5_4_whatif.csv", index=False)
    whatif.plot_whatif(wi, RESULTS / "5_4_whatif.png")
    print("Done -> results/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--only", choices=["lost-sale-class"], help="run one experiment only")
    args = parser.parse_args()
    RESULTS.mkdir(exist_ok=True)
    if args.mock:
        run_mock()
    elif args.only == "lost-sale-class":
        run_lost_sale_by_class(*load_data())
    else:
        run_full()
