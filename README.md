# Italy's power prices: gas influence, solar hours and the evening peak

Reproducible analysis of Italian electricity prices from public data, following and extending
the methods of published energy think-tank analyses.

> Personal project, not affiliated with or endorsed by any employer. Uses only public data.

## Quick start

    uv sync
    copy .env.example .env   # then add your ENTSO-E token
    uv run italy-power all

## Development

    uv run pytest
    uv run ruff check . ; uv run ruff format --check . ; uv run mypy
