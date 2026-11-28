# ADR 0002 — Gas price sources and priority

- Status: Accepted
- Date: 2026-11-28

## Context
The gas power cost (metric M2) needs a daily TTF price in EUR/MWh. No free source offers a
long daily history:

- EEX Neutral Gas Price (NGP) TTF is a daily index for a delivery day, but the free file covers
  only the last 60 days.
- ICE Endex TTF settlements were not available for free (ADR 0004).
- The World Bank Pink Sheet "Natural gas, Europe" is a long monthly series in USD/MMBtu, based
  on TTF.

## Decision
For each calendar day the gas price is taken, in this order:

1. **EEX NGP TTF** daily value, where we hold it;
2. **ICE Endex** (not used, ADR 0004);
3. **World Bank monthly** TTF, converted: `USD/MMBtu / 0.293071 MWh per MMBtu / USD per EUR`,
   with the monthly mean of the daily ECB reference rate.

The source used on every day is recorded in the `gas_source` column (`eex_ngp` or
`worldbank_monthly`; `missing` if neither exists).

**Continuous collection.** Each run of `fetch` downloads the 60-day NGP file, archives the
download and appends new days to a local history (`data/raw/eex_ngp/ttf_ngp_history.parquet`).
Collection started in late September 2026, so the daily series has no gaps from that date on and
grows with every weekly refresh.

**Cross-source check.** For each month with at least 15 NGP days, the monthly mean of NGP is
compared with the World Bank value; a relative gap above 10 % is a warning in the quality report.

## Consequences
- Before the NGP history starts, gas costs rest on a monthly average. Within a month the daily
  variation of gas prices is not captured, so M2 and the gas influence metric (M3) are less
  precise for 2024 and early 2025. The methodology reports a sensitivity analysis (monthly vs
  daily gas price).
- The products differ and this is documented in `docs/data-dictionary.md`: NGP is an index for a
  delivery day (day-ahead type), the World Bank series is a monthly average, and Ember uses
  front-month futures. Small differences from Ember's figures are expected.
- Raw NGP values are restricted: they stay local, only derived costs are published (ADR 0001).
- If a free, licensed daily history becomes available, it is added as a new priority level
  without changing the other sources.
