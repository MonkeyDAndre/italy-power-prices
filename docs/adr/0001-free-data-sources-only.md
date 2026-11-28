# ADR 0001 — Free data sources only

- Status: Accepted
- Date: 2026-11-28

## Context
The project must be reproducible by anyone, without paid subscriptions, and must respect the
licence of every dataset it touches. Italian day-ahead prices are published by the market
operator (GME), but its terms allow personal use only and reserve the right to restrict
automated analysis of the data. Exchange data (EEX, ICE Endex) is partly free to download but
its terms restrict systematic republication.

## Decision
1. Only sources that can be downloaded without payment, and without bypassing a login, are used:
   ENTSO-E Transparency Platform, World Bank Pink Sheet, ECB Data Portal, EEX auction reports
   and EEX Neutral Gas Price (NGP) files.
2. GME is excluded. Italian prices come from ENTSO-E (zonal day-ahead prices), and the Italian
   national price is a load-weighted average of the zones (design spec, metric M1). It is never
   called by the name of the GME national index.
3. Sources with restricted reuse (EEX auctions, EEX NGP) are used for **derived values only**:
   raw values stay in git-ignored `data/raw/` and `data/interim/`, are never committed, shown or
   exported in the dashboard or in CSV downloads. Only derived quantities (e.g. the gas power
   cost) may be published.
4. Sources that were checked and rejected are recorded with the reason (ICE: ADR 0004).
5. Each source's licence is listed in `docs/data-sources.md`. Where the exact terms are still to
   be verified (ENTSO-E, World Bank), the document says so.

## Consequences
- Anyone with an ENTSO-E token can rebuild the processed tables with one command.
- Results for Italy differ slightly from analyses based on the GME national index; the
  replication report (later plan) states and explains the differences.
- Gas and carbon prices are less granular than commercial data (monthly World Bank proxy, EEX
  auction price instead of futures). ADR 0002 describes the gas price rules.
- Derived values can also reveal restricted inputs: a daily gas power cost is an invertible
  formula of the day's gas and carbon prices. Published tables therefore carry the gas power
  cost only as monthly means and its gap to the price only as monthly quantiles; daily values
  stay in git-ignored `data/interim/` (data-sources.md, "Why only monthly gas-cost aggregates
  are published").
- The repository stays private and is shared by invitation only (design spec, section 9).
- Revisit if GME or ICE publish terms that allow free automated reuse.
