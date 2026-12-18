# Nyawy's Wordle Prediction Lab

A public forecasting experiment: before each day's Wordle exists, five models lock a ranked list of guesses.
Afterwards the lab scores them honestly (where did the real answer rank?) and keeps a permanent record.

- **Live site:** https://nancynyawira141.github.io/wordle-prediction-lab/
- **Local copy:** open `index.html` through a small server: `python3 -m http.server 8766` then http://wordlelab.localhost:8766/
- **Not affiliated with The New York Times.**

## What runs when
`.github/workflows/daily.yml` runs at 00:10 Arizona time (07:10 UTC) and does four things (`lab/lab.py daily`):
1. fetch **yesterday's** answer (never today's or tomorrow's),
2. score yesterday's locked forecast,
3. lock a forecast for **tomorrow** using answers through yesterday (an existing forecast is never overwritten),
4. rebuild `data/state.json`, which the website reads.

## Folders
| Path | What |
|---|---|
| `index.html`, `app.js`, `style.css` | the dashboard |
| `lab/model.py` | the five models and two baselines |
| `lab/lab.py` | backtest, daily job, scoring, site data |
| `lab/backfill.py` | one-time download of past answers |
| `data/history.json` | every past answer by date |
| `data/predictions/` | locked forecasts (`DATE.json` summary, `full/DATE.json.gz` the whole probability list) |
| `data/results.json` | live scored days |
| `data/backtest.json` | replay of 2025→ with settings tuned only on 2022–2024 |
| `data/weights.json` | model blend weights and when they were fit |
| `inputs/` | original answer list and word-frequency table (sources in `docs/`) |
| `docs/` | plain-language guide, progress log |
