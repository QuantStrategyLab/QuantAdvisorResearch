# Stock watchlist

The artifact builder writes stock observations to `research_sections.stock_section`.
Each card shows the ticker, horizon, score, reasons, risks and report date.
The labels "Screen leader" and "Watchlist" describe research results.
The section sets `execution_allowed` to `false`.

## Pool and evidence

By default the builder uses `STOCK_POOL` in
[stock_config.py](../src/quant_advisor_research/stock_config.py) and computes
features from public prices. `QAR_R1000_SNAPSHOT` accepts a local CSV path or
an HTTPS URL. The [snapshot reader](../src/quant_advisor_research/r1000_snapshot.py)
requires a single date no more than 45 days before the cutoff and rejects
future dates. With usable rows the builder scores the snapshot and takes up
to 60 names. The section records the pool source and snapshot result.

The collectors read government feeds, SEC filings and ticker news. The event
ledger records the first time each URL was seen. The screen uses publication
dates within its 90-day window. Feed failures appear under `feeds`.
A card can rely on price and theme data alone. The risks flag the absence
of a filing or official item.

## Reading the scores

The [scoring rules](../src/quant_advisor_research/stock_scoring.py) combine
event evidence, theme momentum, quantitative features and price confirmation.
Short-term selection requires price confirmation. Medium-term leaders need
both theme and quantitative support. Scheduled builds use the quantitative
score for long-term context. They supply no AI bias or model client.

The minimum leader scores are 0.60 for short, 0.52 for medium and 0.62 for
long horizons. Component requirements also apply. Each stock appears once,
using its strongest classification and then its highest score. The page
shows up to 12 cards, with leaders first.

Breadth measures the share of stocks above their 200-day average among
those with data. Readings from 35% to below 55% trigger `soft_defense`.
Below 35% the label is `hard_defense`. Both flag risk on the cards.
