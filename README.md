# line-balance-capacity

**Live demo:** https://rohitn04.github.io/line-balance-capacity/

![Live demo preview](docs/preview.png)

Time study, Lean waste identification, line balancing, and capacity planning for a manual electronics final-assembly cell.

**Data: simulated.** 330 stopwatch observations (8 value-add elements + 3 observed waste elements, 30 cycles each) with performance ratings. Not company data.

## Methods
- Standard time = mean observed x performance rating x (1 + 12% PF&D allowance)
- Sample size check per element: n' = (40 sqrt(n Σx² − (Σx)²) / Σx)², ±5% at 95% confidence
- Takt = 252,000 available s/week (2 shifts x 5 days x 7 productive h) / 1,600 units
- Line balancing: Ranked Positional Weight with precedence constraints
- Capacity scenarios at +20% and +40% demand

## Results
| | As-is | Future state |
|---|---|---|
| Operators (stations) | 6 | 5 |
| Bottleneck vs. 157.5 s takt | 165.7 s (functional test + fixture wait), misses takt | 153.4 s, meets takt |
| Max weekly output | 1,520 (80 short of demand) | 1,643 |
| Balance efficiency | 67.1% | 77.4% |

- Waste: 73.5 s per unit (11.0% of the as-is cycle): waiting for the test fixture 35.1 s, walking to the parts rack 25.1 s, searching for driver bits 13.3 s. Kaizen: second test fixture, point-of-use bins, shadow board.
- Theoretical minimum is 4 stations; precedence and the 130.6 s functional test leave 5.
- Capacity: +20% demand (131.2 s takt) works with 6 stations but with 0.6 s of margin at test; +40% (112.5 s takt) cannot run on one line because functional test (130.6 s) exceeds takt, so it needs a parallel tester.
- **Limitation:** hand soldering (CV 23%) needs 81 cycles for ±5% accuracy, not 30, and the waste elements need 55 to 228, so those standards are provisional until more cycles are timed.

Outputs: `out/time_study_workbook.xlsx` (live formulas for standard time, takt, theoretical minimum) and Power BI-ready `fact_observations.csv` / `dim_elements.csv`. `pytest` (4 tests).
