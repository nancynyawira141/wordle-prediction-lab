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

## 2026-12-17 (later): v1.1
- Calendar check added: 98 festive days in the history, 2 answers matched my hand-made theme lists (chance ~0.35). Lists were written after seeing some holiday answers, so the test flatters the idea. Calendar signal fitted weight 0 on 2022-2024 (47 festive days) so it does not change forecasts yet. Christmas answers 2021-25: picky, extra, evoke, share, prism.
- Time machine: replay of the last 45 days (information cutoff 2 days before each date), Wordle-coloured board, emoji card, downloadable image. Backdated demo for Dec 17 (answer read once at the owner's request): real answer ranked #5,705 of 8,001 = a miss. The nightly job still only reads yesterday's answer.
- New visuals: letter heat keyboard, letter-by-letter consensus, Wordle-style board. Model version 1.1 (the already-locked Dec 18 forecast stays v1.0).

## 2026-12-17 (late): top 10 + plain-language fixes
- Nancy asked why the same words (QUASI, RIFLE...) appear in every day's forecast. Answer (now on the page): the model has no day-specific signal; its ranking of unused words moves only when a word is used. Added "What kind of word will it be?" (61% never-used original-list word / 29% newer word / 10% comeback) and a "why the same guesses" card; average overlap with the previous day's top 10 is shown.
- Headline list, time machine, history and image card now use the top 10 guesses. (Locked Dec 18 forecast already stored its top 20.)

## 2026-12-17 (late): rename + colour pass
- Renamed to "Nyawy's Wordle Prediction Lab" (owner's request). Repo/URL unchanged.
- New: confidence dial, colourful KPI tiles, rainbow rank bars, accent colours per card, brighter background.

## 2026-12-17 (late): model v1.2
Changes (each tested on past data; see caveats):
- "Where answers come from" mix now fades with a 30-day half-life (was 60). Class log-loss on 2025-26: 0.563 vs 0.570.
- Comebacks: eligibility now keyed on the puzzle number of first use (all 33 repeats so far came from the earliest puzzles, mostly #1-#190, each only once); words already used twice are almost never picked.
- Separate blend weights for original-list vs newer words are fitted, but 2022-24 holds too few newer-word answers, so they equal the global weights for now. Live weights refit on the trailing 730 days.
- Replay skill vs random: 5.8x -> 6.0x (small). Kind-of-word forecast log-loss 0.466 vs 0.510 for a last-year-average baseline (9% better).
- Caveat: the comeback rule was designed after seeing the 2026 repeats, so the 2026 part of the replay flatters it.
- Sandbox test (fake answers, fake date) confirmed daily scoring + locking works end to end; no real network call for future dates.
