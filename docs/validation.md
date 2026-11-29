# Validation against published figures

Internal validation of the pipeline: our values next to figures published by Ember, the
differences between the two methods, and what the project adds. It is not part of the
dashboard. Definitions are in [`methodology.md`](methodology.md); the check is run by
`italy-power replicate` (`src/italy_power/replication.py`).

Figures quoted below come from the run of 2026-11-28 (data from 2024-01-01 to 2026-11-28).

## 1. Comparison with published figures

`italy-power replicate` computes our value for each figure Ember has published and writes
[`reports/replication.json`](../reports/replication.json). A deviation does not fail the build;
it is explained here. No computation was changed to approach Ember's values.

Sources: S = "Energy storage can help cut Italy's power prices" (2026-11-26); E = European
Electricity Review 2026, chapter 2; P = "Renewables shield Spanish consumers from elevated gas
prices" (2026-06-16).

| # | Figure | Src | Ember | Ours | Diff | Tol. | Status | Explanation |
|---|---|---|---|---|---|---|---|---|
| R1 | Italy daily spread 2024 (€/MWh) | S | 46 | 45.7 | −0.3 | ±3 | match | Same definition; national price from zonal ENTSO-E prices instead of the market operator's index. |
| R2 | Italy daily spread 2025 (€/MWh) | S | 48 | 47.7 | −0.3 | ±3 | match | As R1; Q4 2025 hourly prices are quarter-hour means. |
| R3 | Italy midday price 11–14h, Sept 2025 (€/MWh) | E | 14 | 85.6 | +71.6 | ±3 | deviation | Not a computation error; see below. |
| R4 | Italy fossil share of demand 19–20h, Sept 2025 (%) | E | 52 | 48.5 | −3.5 | ±5 | match | The chapter text confirms "share of demand" and 7–8 pm. Ember combines the Italian grid operator's and ENTSO-E generation data; we use ENTSO-E only, which can explain part of the gap. |
| R5 | Italy battery discharge 19–20h, Sept 2025 (GW) | E | 1.1 | 1.24 | +0.14 | ±0.3 | match | ENTSO-E `Energy storage` discharge; Ember's battery series may come from a different source or scope. |
| R6a | Italy battery share of evening-peak demand, H1 2025 (%) | S | 1.3 | 1.37 | +0.07 | ±0.5 | match | Evening peak assumed to be 19–20h. |
| R6b | Same, H1 2026 (%) | S | 2.8 | 2.95 | +0.15 | ±0.5 | match | As R6a. |
| R7 | Italy average price, March 2026 (€/MWh) | P | 143 | 145.2 | +2.2 | ±3 | match | Our time average is load-weighted; the simple mean of the same hours is 143.4, so Ember's figure is probably a simple mean (see below). |
| R8 | Spain average price, March 2026 (€/MWh) | P | 42 | 44.9 | +2.9 | ±3 | match | As R7: the simple mean is 41.8. Close to the tolerance edge because of the weighting. |
| R9a | Italy gas-influenced hours, Jan–May 2026 (%) | P | 75 | 76.8 | +1.8 | ±10 | match | TTF instead of PSV, monthly instead of daily gas. |
| R9b | Spain gas-influenced hours, Jan–May 2026 (%) | P | 9 | 8.1 | −0.9 | ±10 | match | TTF instead of PVB, monthly gas. |

**Summary:** 10 match, 1 deviation, 0 not available.

**R3 investigation.** The computation was checked against the stated definition: area `IT`,
local hours 11, 12 and 13 (11:00–14:00), September 2025, simple mean of hourly prices. Our
value is €85.6/MWh (€88.6/MWh load-weighted); every Italian zone lies between €80 and €88. The
lowest daily midday average in Italy that month was €18.3/MWh (14 September), and the lowest
monthly midday average in the whole 2024–2026 period was €45.9/MWh (May 2025). An Italian
monthly midday price of €14/MWh is not consistent with the ENTSO-E data. The same window gives
€13.3/MWh for Spain and €11.5/MWh for France, so the benchmark value most likely refers to a
different country or metric. On 2026-11-28 the chapter 2 web page of the review did not contain
the €14/MWh figure, so the benchmark entry itself needs to be checked against the original
chart before it is shown as a replication target. The computation is left unchanged.

**Weighting of time averages (R7, R8).** Our period averages are load-weighted (methodology §3). For
March 2026 the simple means are €143.4/MWh (Italy) and €41.8/MWh (Spain), both within €0.5 of
Ember's figures, while the load-weighted values are €145.2 and €44.9. Ember's published monthly
averages therefore look like simple means of hourly prices. The project keeps the load-weighted
average as its documented definition; the dashboard shows it labelled "load-weighted", with the
simple mean alongside, and the choice should be reviewed before more monthly benchmarks are
added.

**R9 sensitivity** (Jan–May 2026, hourly, 3,623 hours):

| Scenario | Italy | Spain |
|---|---|---|
| Efficiency 45 % | 55.4 % | 4.6 % |
| Efficiency 50 % (default) | 76.8 % | 8.1 % |
| Efficiency 55 % | 85.7 % | 13.0 % |
| Monthly gas only, 50 % | 76.8 % | 8.1 % |

In Jan–May 2026 every day already uses the monthly World Bank price, so the blended and
monthly-only scenarios are identical; the daily-vs-monthly effect can only be seen from October
2026 (methodology §6). The match for Italy is within tolerance but rests on a threshold that moves by about
9–21 pp with ±5 pp of efficiency (−21.4 / +8.9 pp for 45 % / 55 % efficiency); it should be read
as "the same order of magnitude as Ember", not as an independent confirmation to one decimal.

**R9 tolerance.** The ±10 pp tolerance is generous for Spain's 9 %: any value from 0 to 19 %
would match, so R9b has weak discriminating power and confirms only that Spain is rarely
gas-influenced.

## 2. Differences from Ember's method

- **National price.** Ember uses the Italian market operator's national index; we reconstruct the
  national price from zonal ENTSO-E prices and load (methodology §3). R1, R2 and R7 match within
  €3/MWh.
- **Time averages.** Ember states load weighting for multi-zone countries, but its published
  monthly averages match simple means more closely (R7, R8). We keep load-weighted averages as
  primary and show simple means alongside.
- **Gas price.** Ember uses day-ahead settlement prices at each country's gas hub (TTF, PSV for
  Italy, PVB for Spain); we use TTF for every country, monthly (World Bank) before 2026-09-28
  and the EEX NGP daily index after. PSV usually trades a few €/MWh above TTF (to be verified),
  so our Italian gas power cost is slightly lower and the Italian gas-influenced share may be
  slightly higher than Ember's. PVB has traded close to TTF.
- **Carbon price.** Ember uses front-December EUA futures; we use the EEX primary auction price,
  which is close to, but not the same as, the futures price.
- **Generation data.** For the Italian evening peak Ember combines the grid operator's and
  ENTSO-E generation data; we use ENTSO-E only.

## 3. Coverage beyond the published analyses

The metric tables support these extensions; the dashboard shows them.

- **Zonal detail:** every price, gas-influence, spread and evening-peak metric for the seven
  Italian bidding zones.
- **Monthly series:** all metrics from January 2024 to November 2026, not a single period.
- **15-minute view:** prices and gas influence at native 15-minute resolution from October 2025
  for Italy and its zones, next to the hourly results.
- **Spain and neighbours:** gas influence, prices and spreads for ES, FR, DE_LU, AT, CH, SI, GR;
  generation-based metrics for ES.
- **Gap distribution:** quantiles of price − gas power cost, not only the share above it.
- **Heatmap:** gas influence by local hour × month.
- **Wind + solar bins:** gas influence as a function of the wind + solar share of generation.
- **Sensitivity:** gas influence with 45 / 50 / 55 % efficiency and with monthly-only gas.
- **Fixed windows vs mix classes, weekday vs weekend, zero and negative prices** in solar hours.
- **Duck curve:** daily profile of load and generation by source, by season.
- **Evening ramp:** MW per hour from the midday net-load trough to the evening peak.
- **Spread distribution** and spread vs daily solar share.
- **Battery arbitrage upper bound:** 2 h and 4 h, one cycle, 85 % round-trip, per zone.
