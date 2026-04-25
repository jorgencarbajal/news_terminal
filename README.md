# Market Risk Terminal

## Goal

Build a private market-risk dashboard that runs locally on a Raspberry Pi and is accessible from a phone on the same home network.

The app should help identify recent news that may be driving markets, with a focus on geopolitical, macro, energy, credit, trade, and policy events. It should avoid getting dominated by company-specific earnings noise.

## Current direction

Keep the first version simple and local.

- Use Python as the main language
- Use SQLite for local storage
- Use Streamlit for the first dashboard
- Use local classification rules before adding AI or external classifiers
- Focus on recent market-moving news
- Add external data/news APIs later as replaceable source adapters

Finnhub or similar financial/news APIs may be useful later, but the project should not start by depending on one API. The first priority is to build the core pipeline and data shape.

## Phase 1 MVP

- Create a small Python project structure
- Define the SQLite schema for stored articles/events
- Add manual seed data for initial testing
- Classify headlines with simple local rules
- Map articles/events to affected assets
- Display recent items in a Streamlit dashboard
- Run locally on a Raspberry Pi
- Make the dashboard accessible from a phone through the Pi's local IP address
- No public website, login system, or domain required yet

## Core pipeline

```text
news source or manual seed
        -> stored article/event in SQLite
        -> local category and asset rules
        -> risk/freshness scoring
        -> Streamlit dashboard
```

## Initial data model

The first stored unit should be an article/event record.

Likely fields:

- headline
- source
- url
- published_at
- summary
- category
- affected_assets
- risk_score
- freshness_score
- noise_score
- is_active
- notes
- created_at

## Event categories

- geopolitical
- macro
- energy
- banking/credit
- trade/sanctions
- company-specific
- earnings/noise

## Assets to track

- SPY
- QQQ
- VIX
- oil
- gold
- USD
- sector ETFs

## Dashboard views

The first dashboard should prioritize recent, market-relevant information.

- top recent events
- risk scores
- affected assets
- category labels
- recent headlines
- notes

## Initial stack

- Python
- SQLite
- pandas
- requests
- Streamlit

## Later considerations

Possible future additions:

- Finnhub or another financial news API
- RSS/news source adapters
- AI-assisted classification
- grouped themes/events from multiple articles
- alerts for high-risk recent events
- richer charts and asset impact views
- FastAPI and custom frontend if Streamlit becomes limiting

## Deployment target

Raspberry Pi running on the home network.

Run command:

```bash
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```
