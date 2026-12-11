# Methodology

This document defines every metric the project computes and states the assumptions and
limitations behind it. It is written for analysts who want to check or reuse the numbers. Code
references point to `src/italy_power/metrics/`; column definitions are in
[`data-dictionary.md`](data-dictionary.md).

Figures quoted below come from the run of 2026-11-28 (data from 2024-01-01 to 2026-11-28).

## 1. Data sources

Prices, load and generation come from the ENTSO-E Transparency Platform. The gas price comes from
the World Bank Pink Sheet (monthly, converted with the ECB USD/EUR rate) and, from 2026-09-28,
from the EEX Neutral Gas Price TTF (daily). The carbon price is the EEX EUA primary auction
price. Licences, coverage and known data issues are in [`data-sources.md`](data-sources.md); the gas source priority is in
[ADR 0002](adr/0002-gas-price-sources.md).

EEX values are restricted: raw EEX prices stay in `data/raw/` and `data/interim/` (git-ignored)
and are never committed. EEX has agreed to the publication of derived values, so the committed
tables contain the daily gas power cost (`gas_cost_daily`), the per-interval cost and gap, and the
monthly aggregates (data-sources.md, "EEX agreement on derived values").

**Impossible values.** Each ENTSO-E series has a plausibility range (`config.VALUE_RANGES`):
prices from −500 to 5,000 €/MWh, load and generation from 0 to 120,000 MW. A value outside it
cannot be real (for example 20.8 million MW of Swiss load on 2026-12-03 at 23:00 UTC), so it is
discarded and the interval is treated as missing, exactly like an interval the source never
published. Validation and the build apply the same rule (`cleaning.py`), the `range` check
reports each case as a warning, and every discarded value is listed in
`reports/discarded_values.csv`. Missing intervals are warnings, flagged when they exceed 1 % of
a series; they never stop the pipeline, so one bad point cannot block the refresh of all other
data.

## 2. Time handling

- **Storage in UTC.** Every timestamp is a timezone-aware UTC instant marking the start of the
  interval.
- **Local hours.** All hour windows (midday, gas-peak hours, solar hours, evening peak) and all
  calendar days are in each area's own local time, hour-beginning: "hour 19" is 19:00–20:00 on
  the local clock (`config.area_tz`, `common.add_local_time`). Every area uses `Europe/Rome`
  (CET/CEST) except GR, which uses `Europe/Athens` (one hour ahead), so a window covers the same
  time of day in every country.
- **Hourly aggregation.** Values are averaged within each UTC hour (`common.to_hourly`). CET and
  Athens offsets are whole hours, so a UTC hour is also a local hour.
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
seven zones have both a price and a load value. It is labelled "Italy (load-weighted)": it is a
reconstruction from ENTSO-E data, not the official national index, which is computed with its
own rules. In practice the two are close, within a few €/MWh on annual and monthly averages.

Interval-level metrics for Italy (gas influence, hour windows, spreads) are computed on this
national price, not averaged from zonal results: an hour counts as gas-influenced for Italy when
the national price is at or above the gas power cost, whatever the individual zones did.

The dashboard compares countries: its area filters offer Italy only as this national aggregate,
next to every neighbour the metric has data for, all selected by default. Zonal results stay in
the metric tables and can be explored in the Data explorer.

On the hourly table after 2025-10-01, each zone's hourly price is the mean of its four
quarter-hours, weighted by the hourly mean zonal load. This differs very slightly from the
hourly mean of the 15-minute national price.

**Averages over time** (`prices.average_price`) are load-weighted where load exists (every
area; ENTSO-E load covers more than 99 % of hours):

    average = Σ_t price(t) × load(t) / Σ_t load(t)

and simple means for hours or areas without load.
Load weighting gives each hour the weight of the energy consumed in it, so it is closer to what
consumers pay on average. Many published monthly averages are simple means of hourly prices, and
the two can differ by a few €/MWh, so the dashboard shows the load-weighted averages labelled as
such ("load-weighted"), with the simple means alongside.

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

Short-run marginal cost of a typical combined-cycle gas plant, per day
(`gas_cost.gas_power_cost`):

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

**Sources of the assumptions.** The 50 % efficiency on a higher heating value basis (the basis
TTF is quoted on) is the factor ACER uses for the cost of producing electricity from gas
([Key developments in EU gas and electricity markets 2025](https://www.acer.europa.eu/sites/default/files/documents/Publications/2025_ACER_Gas_Electricity_Key_Developments.pdf), p. 28, note 1).
The carbon intensity (0.37 tCO₂/MWh) and the variable O&M (€2/MWh) are the values in Ember's
[European electricity prices and costs](https://ember-energy.org/data/european-electricity-prices-and-costs/).
The carbon intensity is consistent with the IPCC default emission factor for natural gas,
56.1 tCO₂/TJ on a net calorific value basis (2006 IPCC Guidelines, Vol. 2, Ch. 2, Table 2.2):
0.202 t per MWh of gas (net), about 0.182 t per MWh on a gross basis (gross/net ratio ≈ 1.11),
so 0.36–0.37 t per MWh of electricity at 50 % efficiency.

**Products.** TTF is the benchmark gas price in continental Europe and the only free daily
source. It is applied to every country, so the gas power cost is the same everywhere and the
countries' results are comparable; national hubs (PSV for Italy, PVB for Spain) are not used.
The EUA auction price is close to, but not the same as, the front-December futures price.

## 6. Gas influence

**Definition** (`gas_influence.flag_intervals`, `share`). An interval is *gas-influenced* when
the day-ahead price is at or above the gas power cost of its local day: at that price a gas
plant can be the marginal plant setting the price. It is the measure ACER uses to track the role
of gas in price setting, the "percentage of hours when electricity day-ahead prices were equal
or above costs of producing electricity from gas"
([ACER 2025](https://www.acer.europa.eu/sites/default/files/documents/Publications/2025_ACER_Gas_Electricity_Key_Developments.pdf), p. 28):

    influenced(t) = price(t) ≥ SRMC(local_date(t))
    gas influence = (number of influenced intervals) / (number of intervals with price and SRMC)

It is computed on hourly prices by default, and on 15-minute prices
from 2025-10-01 for the Italian zones and Italy. Intervals are unweighted (each hour counts
once). The gap `price − SRMC` is computed per interval and published with the SRMC in the
interval tables (`srmc_eur_mwh`, `gap_eur_mwh`) and as monthly quantiles per area
(`gas_gap_monthly`).

**Limitations**

- **Coal is not considered.** An hour counts as gas-influenced whenever the price reaches the
  gas power cost, even if a coal plant was the marginal plant. Where coal still runs (DE_LU, GR, SI), the share measures hours priced at or
  above gas cost, not hours set by gas.
- **TTF for every country.** Italian gas plants buy gas at the PSV hub, which usually trades a
  few €/MWh above TTF (to be verified), so the Italian gas power cost is slightly underestimated
  and the Italian gas-influenced share may be slightly **overestimated**. The Spanish hub (PVB)
  has traded close to TTF, so the effect for Spain is likely smaller and its sign depends on the
  period.
- **Monthly gas before 2026-09-28.** Before the EEX daily history starts, every day of a month
  shares the same gas price. Day-to-day gas moves are lost, so hours near the threshold can be
  classified on the wrong side. We can measure the effect only for October 2026, the one full
  month with both sources: with the daily price Italy is gas-influenced in 76.2 % of hours, with
  the monthly price 70.7 % (−5.5 pp); Spain 41.9 % vs 35.7 % (−6.2 pp). The sign and size will
  differ in other months.
- **Sensitivity to efficiency.** A ±5 pp change in efficiency moves Italy's share by about
  10–22 pp (Gas influence page, "Assumptions and sensitivity"). The threshold is a modelling
  choice, not a fact: the share should be read as an order of magnitude.
- **`monthly_gas_only` scenario.** The sensitivity table includes a scenario that uses the World
  Bank monthly price for every day. It silently has no rows for days whose month the World Bank
  has not yet published (in the 2026-11-28 run, November 2026). Compare scenarios only over
  months present in all of them.

**Extensions available in the tables:** hour × month heatmap (`heatmap`), monthly gap
quantiles (`gap_quantiles`, table `gas_gap_monthly`), share by wind + solar share bin (`share_by_wind_solar`), and the sensitivity
table `gas_influence_sensitivity` (efficiency 45 / 50 / 55 %, monthly-only gas) by area and
month.

## 7. Gas hours vs solar hours

**Fixed windows** (`hours.classify_fixed`), local hour-beginning, as defined in Ember's
analysis of Italian prices:

- gas-peak hours: 00–05 and 17–22 (00:00–06:00 and 17:00–23:00);
- solar hours: 07–15 (07:00–16:00);
- other: hours 06 and 16 and 23.

Average price per window is the simple mean of hourly prices, with the count of zero or
negative prices.

**Mix-based classes** (`hours.classify_by_mix`), after a classification Ember applied to
Germany: an hour is
*gas-dependent* if gas_share > 20 % and *solar-rich* if solar_share > 20 % of total generation
in the same area. The classes can overlap and do not cover all hours. Mix-based classes exist
for every area with generation data (Italy, its zones and all the neighbours).

## 8. Evening peak

The evening peak is the local hour 19 (19:00–20:00), when solar output has gone and demand is
still high (`evening_peak.evening_peak_daily`, `evening_summary`). Over a period of days D:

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

**Daily spread** (`spread.daily_spread`, the definition used in Ember's analysis of storage
in Italy). For each area and local day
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
values over a period. It is indicative only and not comparable with a project revenue estimate.

Extension: `solar_share_daily` (solar generation / total generation per local day) to relate
spread to solar.

## 10. Limitations

- **Not the national index.** The Italian national price is reconstructed from zonal prices and
  ENTSO-E load; it is close to, but not the same as, the market operator's index.
- **Gas price.** TTF for every country; monthly before 2026-09-28; EEX NGP day-ahead index rather
  than national hub prices; EUA auction rather than futures.
- **ENTSO-E completeness.** Generation types are omitted in some intervals and counted as zero;
  area-level gaps are 0.12 % of intervals in the Italian areas and 0.18 % in ES, and the
  `main_type_coverage` check warns about months in which Solar, Fossil Gas or Wind Onshore is
  missing or sparse (none in the 2026-11-28 run); battery data start in 2025 and are missing for
  some zones; IT_CALA shows long runs of 0 MW gas generation. Load and generation for the
  current day are partial. ENTSO-E generation is not always identical to TSO statistics.
- **Generation as reported to ENTSO-E.** CH reports no `Fossil Gas` generation (Switzerland has
  almost no gas-fired plants), so its gas share is zero.
- **15-minute view** covers the Italian areas only.
- **Arbitrage** is an upper bound (perfect foresight, no ordering constraint, one cycle).

## 11. Disclosure of AI use

Code written with Claude Code under the author's direction; every function is covered by tests;
results checked against published figures (see [`validation.md`](validation.md)) and against
independent sources (cross-source gas check).
