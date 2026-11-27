# ADR 0004 — ICE Endex TTF settlements

- Status: Accepted
- Date: 2026-11-28

## Context
Daily TTF prices are needed for the gas power cost. EEX NGP is free for 60 days only; the
World Bank series is monthly. ICE Endex is the primary TTF exchange; its market data policy
restricts redistribution without consent.

## Findings
Check made on 2026-11-28 using public pages only, without login, registration or credentials.

| URL | Result |
|---|---|
| https://www.ice.com/products/27996665/Dutch-TTF-Natural-Gas-Futures | No price-data download offered. Only a product specification PDF (`/api/productguide/spec/27996665/pdf`), not prices. A "Data" tab exists; its content was not rendered to an unauthenticated fetch. |
| https://www.ice.com/products/27996665/Dutch-TTF-Natural-Gas-Futures/data | Content not retrievable without a browser session; no file link, and no statement that history is free. Site shows a "LOGIN" link (`sso.ice.com/memberLogin`). Not pursued further. |
| https://www.ice.com/marketdata/reports | ICE Endex lists only generic "Futures" and "Options" reports; no TTF report named, no historical date selection stated. End-of-day .csv packages are "available for purchase on a subscription basis". |
| https://www.ice.com/publicdocs/data/ICE_EOD_Market_Summary_Reports_Fee_Schedule.pdf | Fee schedule for EOD reports with order links (buyicedata, data subscription). Text not machine-readable here; a search snippet reports paid back-history charges (e.g. USD 50 per quarter for another ICE product). No free tier seen. |

Format: no file was downloadable without an account or payment. History depth: not
confirmed (none accessible). Terms: the paid-subscription wording above; the owner's own
policy note is that redistribution needs ICE consent. Where a page could not be read
without a browser or account, it is recorded as "requires account / not accessible" and
not pursued (no bypass attempted).

## Decision
ICE is not used: no free history is available without an account.

## Consequences
Gas price priority in the methodology is: (1) EEX NGP TTF daily, where collected;
(2) World Bank monthly TTF converted to EUR/MWh. The `gas_source` column still records the
source per day. The design spec is updated (source table, M2, section 10). No `sources/ice.py`
connector is planned. This can be revisited if ICE publishes a free history or the owner
obtains licensed access.
