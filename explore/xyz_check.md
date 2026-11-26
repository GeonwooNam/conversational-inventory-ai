# M5 ABC-XYZ distribution check (CA_1, d_1577 ... d_1941)

- Period: 2015-05-24 to 2016-05-22 (365 days)
- ABC thresholds (cumulative revenue share): (0.8, 0.95), XYZ thresholds (CV): (0.5, 1.0)  <- config.CLASSIFICATION
- CV uses the population standard deviation (ddof=0)

## HOUSEHOLD_1

532 items -> 1 excluded for a week without a price, 0 more for zero sales -> 531 kept
(0 items with both zero sales and a week without a price are counted under the price reason)

Share of days with zero sales: 46.2%

ABC distribution: A 267, B 151, C 113

### Weekly XYZ (median CV 0.54)

XYZ distribution: X 233, Y 229, Z 69

| ABC   |   X |   Y |   Z |
|-------|-----|-----|-----|
| A     | 170 |  81 |  16 |
| B     |  50 |  89 |  12 |
| C     |  13 |  59 |  41 |

Items whose XYZ changes when partial periods are dropped: 26 / 531

### Monthly XYZ (median CV 0.38)

XYZ distribution: X 370, Y 134, Z 27

| ABC   |   X |   Y |   Z |
|-------|-----|-----|-----|
| A     | 208 |  50 |   9 |
| B     | 106 |  42 |   3 |
| C     |  56 |  42 |  15 |

Items whose XYZ changes when partial periods are dropped: 42 / 531

## FOODS_3

823 items -> 4 excluded for a week without a price, 0 more for zero sales -> 819 kept
(0 items with both zero sales and a week without a price are counted under the price reason)

Share of days with zero sales: 44.4%

ABC distribution: A 327, B 256, C 236

### Weekly XYZ (median CV 0.61)

XYZ distribution: X 268, Y 387, Z 164

| ABC   |   X |   Y |   Z |
|-------|-----|-----|-----|
| A     | 184 | 124 |  19 |
| B     |  75 | 142 |  39 |
| C     |   9 | 121 | 106 |

Items whose XYZ changes when partial periods are dropped: 18 / 819

### Monthly XYZ (median CV 0.46)

XYZ distribution: X 453, Y 276, Z 90

| ABC   |   X |   Y |   Z |
|-------|-----|-----|-----|
| A     | 231 |  81 |  15 |
| B     | 152 |  86 |  18 |
| C     |  70 | 109 |  57 |

Items whose XYZ changes when partial periods are dropped: 67 / 819

## HOUSEHOLD_2

515 items -> 0 excluded for a week without a price, 0 more for zero sales -> 515 kept
(0 items with both zero sales and a week without a price are counted under the price reason)

Share of days with zero sales: 73.7%

ABC distribution: A 266, B 139, C 110

### Weekly XYZ (median CV 0.89)

XYZ distribution: X 44, Y 274, Z 197

| ABC   |   X |   Y |   Z |
|-------|-----|-----|-----|
| A     |  44 | 186 |  36 |
| B     |   0 |  73 |  66 |
| C     |   0 |  15 |  95 |

Items whose XYZ changes when partial periods are dropped: 17 / 515

### Monthly XYZ (median CV 0.57)

XYZ distribution: X 210, Y 255, Z 50

| ABC   |   X |   Y |   Z |
|-------|-----|-----|-----|
| A     | 152 | 106 |   8 |
| B     |  47 |  85 |   7 |
| C     |  11 |  64 |  35 |

Items whose XYZ changes when partial periods are dropped: 62 / 515

## Summary

### Items by department

| department   |   total |   excluded_no_price_week |   excluded_zero_sales |   (both reasons) |   kept | zero-sales day share   |
|--------------|---------|--------------------------|-----------------------|------------------|--------|------------------------|
| HOUSEHOLD_1  |     532 |                        1 |                     0 |                0 |    531 | 46.2%                  |
| FOODS_3      |     823 |                        4 |                     0 |                0 |    819 | 44.4%                  |
| HOUSEHOLD_2  |     515 |                        0 |                     0 |                0 |    515 | 73.7%                  |

### Filling of the 9 groups by department x period (most even first)

| department   | period   |   items |   evenness (entropy, 1 = uniform) |   smallest group |   empty groups |   groups < 5 |   groups < 5 (without partial periods) |
|--------------|----------|---------|-----------------------------------|------------------|----------------|--------------|----------------------------------------|
| FOODS_3      | Weekly   |     819 |                             0.898 |                9 |              0 |            0 |                                      0 |
| FOODS_3      | Monthly  |     819 |                             0.890 |               15 |              0 |            0 |                                      0 |
| HOUSEHOLD_1  | Weekly   |     531 |                             0.863 |               12 |              0 |            0 |                                      0 |
| HOUSEHOLD_2  | Monthly  |     515 |                             0.841 |                7 |              0 |            0 |                                      0 |
| HOUSEHOLD_1  | Monthly  |     531 |                             0.796 |                3 |              0 |            1 |                                      1 |
| HOUSEHOLD_2  | Weekly   |     515 |                             0.782 |                0 |              2 |            2 |                                      2 |

- Most even filling of the 9 groups: **FOODS_3 / Weekly** (evenness 0.898, smallest group 9 items)
- Combination with empty or small (< 5) groups: HOUSEHOLD_1 / Monthly (smallest group 3, empty groups 0, groups < 5 1)
- Combination with empty or small (< 5) groups: HOUSEHOLD_2 / Weekly (smallest group 0, empty groups 2, groups < 5 2)

### Notes

- The period boundaries create partial periods: 2 of 53 weeks (11517=6 days, 11617=2 days), 2 of 13 months (201505=8 days, 201605=22 days). Partial periods have small totals and inflate the CV -> see 'without partial periods' below
- HOUSEHOLD_1: 9 kept items have zero sales in the last 28 days (likely discontinued or out of stock)
- FOODS_3: 21 kept items have zero sales in the last 28 days (likely discontinued or out of stock)
- HOUSEHOLD_2: 13 kept items have zero sales in the last 28 days (likely discontinued or out of stock)
