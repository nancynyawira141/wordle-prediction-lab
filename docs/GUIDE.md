# Nyawy's Wordle Prediction Lab: guide

## The idea in one paragraph
Wordle's editors pick one answer a day. Can a model do better than luck at guessing it? Every night the lab **locks** a ranked list of guesses for tomorrow, *before* the answer exists in any data it reads. After the day ends it checks where the real answer landed in that list, updates a permanent scoreboard, and starts over. The point is not a magic oracle; it is an honest, growing experiment.

## What you see on the website
| Section | What it shows |
|---|---|
| **Tomorrow's forecast** | Five best guesses with probabilities, a "how sure" meter, why the top guess scored well, and a box to look up any word. |
| **Today** | Yesterday's locked top guess. The answer is deliberately hidden until the day is over, so nothing is spoiled. |
| **Review** | After each scored day: where the answer ranked, what the model preferred and why, which model did best. |
| **Scoreboard** | Exact-hit, Top-3/5/10/20 rates, average rank of the real answer, and "× better than random", for 5 models + 2 baselines. Two tabs: **Live** (locked in advance) and **Backtest** (replayed, labelled). |
| **Time machine** | Pick a recent day, see the guesses coloured like Wordle against the real answer, copy an emoji card or download an image. Replay only. |
| **Calendar** | Whether Christmas, New Year etc. get themed answers (so far: no). |
| **Charts** | Skill over time, where the answer lands, rolling hit rate, month-by-month table. |
| **History** | Every locked forecast next to the real answer. |

## Words used
- **Locked / frozen:** saved once; the job refuses to overwrite it. GitHub's commit history shows the time.
- **Rank of the real answer:** if the model sorted all ~4,000+ candidate words from most to least likely, what position was the real answer? #1 = exact hit.
- **Top-10 hit rate:** share of days the answer was in the model's first 10.
- **× better than random:** how many times more probability the model gave the real answer than picking at random would (geometric average).
- **Backtest:** replaying the models over past days using only data from before each day. Useful, but not the same as a live forecast.
- **Baseline:** a deliberately simple guess a model must beat. "Unused words" = equal chance for any word never used before.

## The five models (all numbers come from past answers; no AI text model inside)
1. **Repeat**: base layer. Splits probability between words already used, never-used words from the original 2,315 list, and newer words, using the share of last year's answers that came from each group.
2. **Historical**: letter-by-position habits, vowel counts, double letters (recent answers weigh more).
3. **Language**: how common the word is in everyday English.
4. **Pattern**: overlap with the last three answers, same first/last letter as yesterday, weekday-vs-commonness habits.
5. **Combined**: Repeat + weighted blend of 2-4. Weights fit on 2022-2024 only for the backtest; live weights re-fit monthly on the trailing two years of past data.

## Honest limits
- Wordle answers are human choices. A big edge is unlikely; the live record will tell us.
- Candidates = original 2,315 answers + the 3,000 most common English words + every past answer. A brand-new rare word is outside it and counts as a miss.
- "Why the model preferred X" explanations describe which signals scored higher. They are not proof of the editors' reasoning.
- The puzzle feed the lab reads is NYT's public daily JSON, which is undocumented and could change or disappear.
- Not affiliated with The New York Times.

## Where things live
See `README.md`. The website: `index.html`, `app.js`, `style.css`; data in `data/`.
