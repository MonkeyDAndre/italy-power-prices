# Methodology

This document defines every metric the project computes, states the assumptions behind it, and
compares our results with the figures Ember has published. It is written for analysts who want
to check or reuse the numbers. Code references point to `src/italy_power/metrics/` and
`src/italy_power/replication.py`; column definitions are in
[`data-dictionary.md`](data-dictionary.md).

Figures quoted below come from the run of 2026-11-28 (data from 2024-01-01 to 2026-11-28).

## 1. Data sources

Prices, load and generation come from the ENTSO-E Transparency Platform. The gas price comes from
the World Bank Pink Sheet (monthly, converted with the ECB USD/EUR rate) and, from 2026-09-28,
from the EEX Neutral Gas Price TTF (daily). The carbon price is the EEX EUA primary auction
price. Licences, coverage, known data issues and excluded sources (GME, ICE Endex) are in
[`data-sources.md`](data-sources.md); the gas source priority is in
[ADR 0002](adr/0002-gas-price-sources.md).

EEX values are restricted: raw EEX prices stay in `data/raw/` and `data/interim/` (git-ignored)
and are never committed. EEX has agreed to the publication of derived values, so the committed
tables contain the daily gas power cost (`gas_cost_daily`), the per-interval cost and gap, and the
monthly aggregates (data-sources.md, "EEX agreement on derived values").

## 2. Time handling

- **Storage in UTC.** Every timestamp is a timezone-aware UTC instant marking the start of the
  interval.
- **Local hours.** All hour windows (midday, gas-peak hours, solar hours, evening peak) and all
  calendar days are in Italian local time (`Europe/Rome`), hour-beginning: "hour 19" is
  19:00–20:00 local time. The same local clock is used for the other countries; all comparison
  areas except GR share the CET/CEST offset. For GR, "hour 19" is 20:00–21:00 Athens time.
- **Hourly aggregation.** Values are averaged within each UTC hour (`common.to_hourly`). Italian
  and CET offsets are whole hours, so a UTC hour is also a local hour.
- **15-minute switch.** Day-ahead prices switch from 60 to 15 minutes on 2025-10-01 (CH on
  2026-11-04); Italian load switches on 2024-12-31. Hourly tables average the four quarter-hour
  values of each hour. The 15-minute tables (`prices_15min`, `gas_influence_15min`) keep the
  native quarter-hours from 2025-10-01 and cover the Italian zones and Italy only.
- **DST.** Local days have 23, 24 or 25 hours. Hour-of-day groupings use the local hour, so on
  the October change the repeated hour 02 counts twice and on the March change hour 02 is absent.
  Daily metrics require at least 20 hourly prices, which every DST day meets.

## 3. Italian national price

ENTSO-E publishes Italian prices per bidding zone only. The national price `IT` is the
load-weighted average of the seven zonal prices (`prices.national_price`):

    price_IT(t) = Σ_z price_z(t) × load_z(t) / Σ_z load_z(t)

with z ∈ {NORD, CNOR, CSUD, SUD, CALA, SICI, SARD}. It is computed only for intervals where all
seven zones have both a price and a load value. It is labelled "Italy (load-weighted)" and is
not the national index of the Italian market operator: that index is computed on the operator's
own data with its own rules, and its data are not used here (ADR 0001). In practice the two are
close (R1, R2 and R7 below match within €3/MWh).

On the hourly table after 2025-10-01, each zone's hourly price is the mean of its four
quarter-hours, weighted by the hourly mean zonal load. This differs very slightly from the
hourly mean of the 15-minute national price.

**Averages over time** (`prices.average_price`) are load-weighted where load exists (Italian
zones, Italy, Spain):

    average = Σ_t price(t) × load(t) / Σ_t load(t)

and simple means elsewhere (FR, DE_LU, AT, CH, SI, GR, for which load is not downloaded).
Load weighting is Ember's stated method for multi-zone countries, but Ember's published monthly
averages match simple means more closely (R7, R8 in §10). The dashboard therefore shows the
load-weighted averages labelled as such ("load-weighted"), with the simple means available
alongside.

## 4. Generation categories

Generation is the ENTSO-E "actual generation per production type", aggregated to hours
(`mix.generation_mix`). Only rows with direction `generation` count, except battery charging.

| Category | ENTSO-E production types |
|---|---|
| Solar | Solar |
| Wind | Wind Onshore, Wind Offshore |
| Renewable | Solar, Wind Onshore, Wind Offshore, Hydro Run-of-river and pondage, Hydro Water Reservoir, Biomass, Geothermal, Other renewable, Marine |
| Gas | Fossil Gas |
| Fossil | Fossil Gas, Fossil Hard coal, Fossil Oil, Fossil Coal-derived gas, Fossil Brown coal/Lignite, Fossil Oil shale, Fossil Peat |
| Storage (excluded from total generation) | Hydro Pumped Storage, Energy storage |
| Battery discharge / charge | Energy storage, generation / consumption direction |

- **Total generation** is the sum of all generation types except storage. The mix shares
  (`solar_share`, `wind_solar_share`, `gas_share`, …) are shares of this total.
- **Shares of demand** (evening peak) divide by actual total load instead.
- **Missing rows.** A type that does not report in an hour is counted as 0 in that hour. That is
  correct for types that did not run but understates the category when a report is missing.
  Area-level gaps (no type reporting) are 0.12 % of intervals in every Italian area and 0.18 %
  in ES (2026-11-28 run; see data-sources.md). Because an area-level check cannot see a month in
  which only some types report, the `main_type_coverage` check also warns when Solar, Fossil
  Gas or Wind Onshore is absent or below 95 % coverage in a local month (it flags IT_SUD,
  2024-05, which held Biomass only until it was re-fetched).
- **Sparse series to keep in mind.** `Energy storage` appears in ENTSO-E only from 2025-01-01, so
  battery values before 2025 are "not published", not zero. It is not published for IT_CALA
  and IT_SUD, and for ES only from late October 2025. IT_SARD reports no `Fossil Gas` at any
  hour (no gas plants), and IT_CALA reports 0 MW of `Fossil Gas` (rows present, value 0) in
  about 4,000 hours. Several consumption series
  (coal, oil, solar, wind) exist only for a few weeks and are ignored.

## 5. Gas power cost

Short-run marginal cost of a gas plant, per day, following Ember (`gas_cost.gas_power_cost`):

    SRMC(d) = gas(d) / η + CI(η) × EUA(d) + O&M

- η = 0.50 (efficiency, HHV basis);
- CI(η) = 0.37 × 0.50 / η tCO₂/MWh (0.37 at 50 %);
- O&M = €2/MWh variable operation and maintenance;
- gas(d): TTF in €/MWh. From 2026-09-28 the EEX NGP daily index for delivery day d; before
  that, the World Bank monthly "Natural gas, Europe" value of the month containing d, converted
  as `USD/MMBtu / 0.293071 / (USD per EUR, monthly mean of ECB daily rates)`. Each day records its
  `gas_source`;
- EUA(d): EEX primary auction clearing price, carried forward on days without an auction.

In the 2026-11-28 run, 1,001 days use the monthly World Bank value and 61 days the daily EEX
index. Monthly mean SRMC ranged from €74/MWh (Feb 2024) to €213/MWh (Nov 2026).

Products differ from Ember's: Ember uses front-month TTF (or national hubs, see below) and
front-December EUA futures; the auction price is close to, but not the same as, the futures
price.

## 6. Gas influence

**Definition** (`gas_influence.flag_intervals`, `share`). An interval is *gas-influenced* when
the day-ahead price is at or above the gas power cost of its local day:

    influenced(t) = price(t) ≥ SRMC(local_date(t))
    gas influence = (number of influenced intervals) / (number of intervals with price and SRMC)

It is computed on hourly prices by default (comparable with Ember), and on 15-minute prices
from 2025-10-01 for the Italian zones and Italy. Intervals are unweighted (each hour counts
once). The gap `price − SRMC` is computed per interval and published with the SRMC in the
interval tables (`srmc_eur_mwh`, `gap_eur_mwh`) and as monthly quantiles per area
(`gas_gap_monthly`).

**Limitations**

- **No coal condition.** Ember counts an hour as gas-set only when gas is also more expensive
  than coal. No free coal price is available, so the condition is not applied. Italy and Spain
  burn little coal (to be verified), so the effect there should be small; it can matter more
  for DE_LU, GR and SI, whose results are therefore an upper bound relative to Ember's method.
- **TTF for every country.** Ember uses each country's own gas hub (PSV for Italy, PVB for
  Spain); we use TTF for all countries because it is the only free source. Since PSV usually
  trades a few €/MWh above TTF (to be verified), our Italian gas power cost is slightly
  underestimated and the Italian gas-influenced share may be slightly **higher** than Ember's.
  PVB has traded close to TTF, so the effect for Spain is likely smaller and its sign depends on
  the period.
- **Monthly gas before 2026-09-28.** Before the EEX daily history starts, every day of a month
  shares the same gas price. Day-to-day gas moves are lost, so hours near the threshold can be
  classified on the wrong side. We can measure the effect only for October 2026, the one full
  month with both sources: with the daily price Italy is gas-influenced in 76.2 % of hours, with
  the monthly price 70.7 % (−5.5 pp); Spain 41.9 % vs 35.7 % (−6.2 pp). The sign and size will
  differ in other months.
- **Sensitivity to efficiency.** A ±5 pp change in efficiency moves the result by much more than
  the replication tolerance (see R9 below). The threshold is a modelling choice, not a fact.
- **`monthly_gas_only` scenario.** The sensitivity table includes a scenario that uses the World
  Bank monthly price for every day. It silently has no rows for days whose month the World Bank
  has not yet published (in the 2026-11-28 run, November 2026). Compare scenarios only over
  months present in all of them.

**Extensions available in the tables:** hour × month heatmap (`heatmap`), monthly gap
quantiles (`gap_quantiles`, table `gas_gap_monthly`), share by wind + solar share bin (`share_by_wind_solar`), and the sensitivity
table `gas_influence_sensitivity` (efficiency 45 / 50 / 55 %, monthly-only gas) by area and
month.

## 7. Gas hours vs solar hours

**Fixed windows** (Ember, `hours.classify_fixed`), local hour-beginning:

- gas-peak hours: 00–05 and 17–22 (00:00–06:00 and 17:00–23:00);
- solar hours: 07–15 (07:00–16:00);
- other: hours 06 and 16 and 23.

Average price per window is the simple mean of hourly prices, with the count of zero or
negative prices.

**Mix-based classes** (`hours.classify_by_mix`), as Ember does for Germany: an hour is
*gas-dependent* if gas_share > 20 % and *solar-rich* if solar_share > 20 % of total generation
in the same area. The classes can overlap and do not cover all hours. Mix-based classes exist
only for areas with generation data (Italy, its zones, Spain).

## 8. Evening peak

The evening peak is the local hour 19 (19:00–20:00), the hour Ember calls "7–8 pm"
(`evening_peak.evening_peak_daily`, `evening_summary`). Over a period of days D:

    fossil share of demand  = Σ_D fossil_MW(19h) / Σ_D load_MW(19h)
    battery share of demand = Σ_D battery_discharge_MW(19h) / Σ_D load_MW(19h)
    battery discharge (GW)  = mean_D battery_discharge_MW(19h) / 1000

Shares are ratios of sums (equivalent to energy-weighted). Demand is ENTSO-E actual total load;
the share of demand not met by domestic fossil or batteries is met by renewables, hydro,
pumped storage and net imports. Battery figures before 2025 are not available (see §4).

Extensions: daily profile of load and generation by source per local hour
(`daily_profile`, the "duck curve", groupable by season), and the evening ramp
(`evening_ramp`): per day, net load = load − solar − wind; trough = minimum net load in local
hours 10–16, peak = maximum net load in hours 16–22; ramp = (peak − trough) / hours between them
(at least 1).

## 9. Daily spread and battery arbitrage

**Daily spread** (Ember storage analysis, `spread.daily_spread`). For each area and local day
with at least 20 hourly prices, sort the hourly prices p₍₁₎ ≤ … ≤ p₍ₙ₎:

    spread = mean(7 highest) − mean(7 lowest)

Period values are the simple mean of daily spreads. After 2025-10-01 the hourly prices are
means of quarter-hours, so intra-hour spreads are not captured.

**Battery arbitrage, upper bound.** For a 1 MW battery of duration d ∈ {2, 4} h, one cycle per
day, round-trip efficiency 85 %:

    value(d) = 0.85 × Σ (d highest hourly prices) − Σ (d lowest hourly prices)   [€ per MW per day]

This is an **upper bound with perfect foresight**: it assumes the day's prices are known, it does
not require the cheapest hours to come before the most expensive ones, it ignores degradation,
grid fees, ancillary-service revenue, imbalance risk and the battery's own price impact, and it
allows only one cycle. `profitable_days` counts days with positive value and sums the positive
values over a period. It is indicative only and not comparable with a project revenue estimate;
it can be read against the 200-cycle MACSE break-even that Ember mentions.

Extension: `solar_share_daily` (solar generation / total generation per local day) to relate
spread to solar.

## 10. Replication of Ember figures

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
| R9a | Italy gas-influenced hours, Jan–May 2026 (%) | P | 75 | 76.8 | +1.8 | ±10 | match | TTF instead of PSV, monthly instead of daily gas, no coal condition. |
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

**Weighting of time averages (R7, R8).** Our period averages are load-weighted (spec M1). For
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
2026 (§6). The match for Italy is within tolerance but rests on a threshold that moves by about
9–21 pp with ±5 pp of efficiency (−21.4 / +8.9 pp for 45 % / 55 % efficiency); it should be read
as "the same order of magnitude as Ember", not as an independent confirmation to one decimal.

**R9 tolerance.** The ±10 pp tolerance is generous for Spain's 9 %: any value from 0 to 19 %
would match, so R9b has weak discriminating power and confirms only that Spain is rarely
gas-influenced.

## 11. What goes beyond the published analyses

The metric tables already support these extensions (spec §6.1); the dashboard will expose them.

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

## 12. Limitations

- **Not the national index.** The Italian national price is reconstructed from zonal prices and
  ENTSO-E load; it is close to, but not the same as, the market operator's index.
- **Gas price.** TTF for every country; monthly before 2026-09-28; EEX NGP day-ahead index rather
  than front-month futures; EUA auction rather than futures. Gas influence ignores the coal
  condition.
- **ENTSO-E completeness.** Generation types are omitted in some intervals and counted as zero;
  area-level gaps are 0.12 % of intervals in the Italian areas and 0.18 % in ES, and the
  `main_type_coverage` check warns about months in which Solar, Fossil Gas or Wind Onshore is
  missing or sparse (none in the 2026-11-28 run); battery data start in 2025 and are missing for
  some zones; IT_CALA shows long runs of 0 MW gas generation. Load and generation for the
  current day are partial. ENTSO-E generation is not always identical to TSO statistics.
- **Load only where downloaded.** Averages for FR, DE_LU, AT, CH, SI and GR are simple means.
  Generation-based metrics cover Italy, its zones and Spain only.
- **15-minute view** covers the Italian areas only.
- **Arbitrage** is an upper bound (perfect foresight, no ordering constraint, one cycle).
- **Replication** compares with figures read from published text; tolerances are our choice.
  R3 needs its benchmark source re-checked.

## 13. Disclosure of AI use

Code written with Claude Code under the author's direction; every function is covered by tests;
results checked against published figures (replication table) and against independent sources
(cross-source gas check).
