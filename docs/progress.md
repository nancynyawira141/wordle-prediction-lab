# Progress log

## 2026-12-17: v1 built and published
- Idea: Nancy's pasted "Wordle Prediction Lab" outline, improved (ties handled fairly, class-aware prior, live vs replayed kept separate, 2-day information gap, nothing auto-tuned after a miss).
- Data: past answers (2,007 puzzles, 2021-06-19 to 2026-12-16) read once from the public daily puzzle feed, dates up to yesterday only; word-frequency table (steve-kasica/wordle-words); original 2,315-answer list (cfreshman gist).
- Findings that shaped the models: last 90 days = 55% original-list words, 34% newer words, 10% repeats; repeats are almost all words last used 1,600+ days ago; 430 original-list words remain unused.
- Backtest (replay of 2025-01-01 to 2026-12-16, settings tuned on 2022-2024 only): Combined gives the true answer ~5.8x the probability random guessing would (Repeat base alone 5.6x); top-10 hit rate ~2.0% vs 0.1% random. Letter/pattern evidence adds little; most of the edge is "which words are even eligible".
- First live forecast locked 2026-12-17 23:04 Arizona time for 2026-12-18 (puzzle #2009), using answers through 2026-12-16. Its first score appears after midnight Arizona time on 2026-12-19.
- Automation: GitHub Actions `daily.yml`, 00:10 Arizona time (+2 backups). Manual test run triggered 2026-12-17.
- Live site: https://nancynyawira141.github.io/wordle-prediction-lab/  Repo: github.com/nancynyawira141/wordle-prediction-lab (public)
- NOT verified: no second-person review; live skill unknown (0 scored days); the NYT puzzle feed is undocumented and may change; backtest is after-the-fact.

## Open ideas
Monthly weight refit job; calibration chart once ~100 live days exist; add a "new word" candidate list beyond the top 8,000; alert if the feed breaks.
