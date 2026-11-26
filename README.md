# ABC-XYZ Differentiated Inventory Policy with Monte Carlo Simulation

Advanced Programming (Prof. Mitali Sarkar), Team 6 final project.

Base paper: Zabraoui et al. (2026), "Conversational AI for inventory analytics: Leveraging large language models in supply chain management", *Computers & Industrial Engineering*.

## Overview

The EOQ module of the base paper applies one EOQ formula to every item and assumes constant demand and lead time. This project extends it in two directions:

1. **ABC-XYZ policy selection.** Items are split into 9 groups by revenue share (ABC) and demand variability (XYZ). Each group gets its own inventory policy and service level.
2. **Monte Carlo what-if simulation.** Demand and lead time are random. Each policy is simulated 1,000 times to compare cost, stockouts and service level, also under changed conditions.

```
M5 data -> preprocessing -> ABC-XYZ classification -> policy table per item
        -> Monte Carlo simulation -> comparison with benchmarks, sensitivity analysis, what-if scenarios
```

### Methods compared

| Method | Description |
|---|---|
| Baseline EOQ | One EOQ for every item, no safety stock (the EOQ module of the base paper) |
| Uniform SL | EOQ + reorder point + safety stock for every item, all at the same 95% service level (base paper eq. 5-6) |
| ABC-XYZ | Policy and service level by group (A 99%, B 95%, C 90%; see `config.GROUP_POLICY`) |
| Variant | ABC-XYZ, but plain EOQ also for the slow, irregular groups BZ, CY, CZ (for comparison only) |

All methods are simulated with the same random numbers per item (same demand and lead times), so differences come from the policies only.

### Policies by group

| | X (stable) | Y (variable) | Z (irregular) |
|---|---|---|---|
| **A** (top 80% of revenue) | EOQ + low safety stock | EOQ + reorder point + safety stock | Reorder point + high safety stock |
| **B** (next 15%) | EOQ | EOQ + reorder point + safety stock | Periodic review |
| **C** (last 5%) | EOQ | Periodic review | Order on demand |

## How to run

All commands are run from the project folder (`inventory-abcxyz/`).

### 1. Install the libraries

Requires Python 3.10 or later. The libraries are numpy, pandas, scipy, matplotlib, pytest and tabulate.

```
pip install -r requirements.txt
```

### 2. Run the full experiment

Runs preprocessing, classification, the method comparison, the sensitivity analysis and the what-if scenarios on the M5 data (about 11 minutes). The tables and figures are saved in `results/` (see [Results](#results)).

```
python main.py
```

## Data: M5

M5 is real daily sales data from Walmart, released for the M5 forecasting competition (2020): 10 stores in 3 US states, 3,049 items, 2011-01-29 to 2016-05-22 (1,941 days).

- The submitted package already includes the three files below in `data/raw/`, so `python main.py` runs as is.
- They are not in the GitHub repository (size and competition rules). For a fresh clone, download them from Kaggle "M5 Forecasting - Accuracy" (kaggle.com/c/m5-forecasting-accuracy), Data tab (requires login and accepting the competition rules), and put them in `data/raw/`:
  - `sales_train_evaluation.csv`: one row per store x item, one column per day (d_1 ... d_1941)
  - `calendar.csv`: day number d_n -> date and week (wm_yr_wk)
  - `sell_prices.csv`: price per store x item x week
- Scope (`config.DATA`): store CA_1, department HOUSEHOLD_1 (non-perishable household goods), last 365 days d_1577 to d_1941 (2015-05-24 to 2016-05-22).
- Excluded: items with a week without a price (launched mid-period), items with zero sales in the year, items with zero sales in the last 28 days (likely discontinued). 532 items -> 522 items.
- Per item: unit price (mean weekly price), mean and standard deviation of daily sales, annual revenue (for ABC), weekly sales over the 51 full weeks (for XYZ), and the 365 daily sales (for the bootstrap in the simulation).
- Limitation: M5 records sales, not demand (demand lost to stockouts is not recorded). Order cost, holding cost and lead time are not in the data and are assumed in `config.py`.

## Main assumptions (`config.py`)

| Item | Value |
|---|---|
| ABC thresholds | cumulative revenue share 80% / 95% |
| XYZ thresholds | CV of weekly sales 0.5 / 1.0 |
| Order cost | 40 per order |
| Holding cost | 20% of unit price per year |
| Lost-sale cost | 1.0 x unit price per lost unit |
| Lead time | uniform integer, 3-7 days |
| Simulation | daily steps, 3 years with the first year as warm-up, 1,000 runs, seed 42 |
| Daily demand | bootstrap from the item's actual 365 daily sales |
| Reorder decision | inventory position (on hand + on order); unmet demand is lost |

All numbers used by the code are in `config.py`; none are hard-coded elsewhere.

## Results

`python main.py` writes these files to `results/`:

| File | Paper section | Content |
|---|---|---|
| `5_1_classification.csv` | 5.1 | items, revenue share and policy per ABC-XYZ group |
| `5_2_comparison.csv`, `.png` | 5.2 | annual cost, fill rate and stockout days per method, by group, block and total |
| `5_3_sensitivity.csv`, `.png` | 5.3 | sensitivity to order cost, holding rate, lead time and lost-sale cost (x0.5, x1, x2) |
| `5_4_whatif.csv`, `.png` | 5.4 | what-if scenarios: demand +20% (with and without replanning), lead time x1.5 |
| `policy_table.csv` | | ABC-XYZ policy parameters per item (EOQ, safety stock, reorder point, review period) |
| `result_*.csv` | | per-item simulation results for each method (mean of 1,000 runs, 95% confidence interval) |

Total annual cost over the 522 items (from `5_2_comparison.csv`):

| Method | Total cost | vs Baseline EOQ |
|---|---:|---:|
| Baseline EOQ | 95,606 | |
| Uniform SL | 90,074 | -5.8% |
| ABC-XYZ | 91,726 | -4.1% |
| Variant | 90,796 | -5.0% |

## Files

```
config.py              all assumptions
main.py                runs the whole pipeline
src/
  data_prep.py         M5 preprocessing (filtering, prices, exclusions, item statistics)
  classification.py    ABC and XYZ classification
  policy.py            EOQ, safety stock, reorder point, review period; policy table per method
  schema.py            formats of the policy table, result table and demand history, with checks
  simulation.py        Monte Carlo engine (1,000 runs vectorized with numpy)
  experiments.py       Section 5.1-5.3 experiments and figures
  whatif.py            Section 5.4 what-if scenarios and figure
  mock.py              mock data for testing without M5
tests/                 tests (pytest)
explore/check_xyz.py   preliminary check of the ABC-XYZ distribution in M5 (output: explore/xyz_check.md)
data/raw/              M5 files (included in the submitted package)
results/               output of main.py
```
