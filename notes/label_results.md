# Hand-label results (2026-11-27)

How well the tag rules (`rules_v1`) and FinBERT match a human on Benzinga headlines.

- **Labels:** `data/derived/labels/label_sample__v1.csv` (228 rows, made by `scripts/make_label_sample.py`)
- **Scoring:** `scripts/score_labels.py`
- **Sample:** complete sessions only, drawn evenly by year (2015–2026). 3 per year per tag group (36 each for template, halt, rating, earnings) and 7 per year untagged (84). Each article's group is its first True tag, in the order template > halt > rating > earnings > untagged.
- **Method:** labeled from the headline alone (no author, tags or scores shown, rows shuffled), discussing context with an LLM; final calls were mine. Same first-fit order as the rules: template, halt, rating, earnings, macro, company, other. Sentiment is `pos` / `neg` / `neu` as an investor would read it; `neu` for factual or mixed.

## Decisions

- **`rules_v1` is frozen.** These labels measure it. No `rules_v2` before VIX.
- **Macro is rare (11/228, 5%)**, so no macro tag and no weighted variant.
- **Index variants:** `all`, `no_templates`, `core` (drops template, halt, rating, earnings).

## Confusion table: rules' group (rows) vs. my label (columns)

| group | template | halt | rating | earnings | macro | company | other |
|---|---|---|---|---|---|---|---|
| template | **36** | 0 | 0 | 0 | 0 | 0 | 0 |
| halt | 0 | **36** | 0 | 0 | 0 | 0 | 0 |
| rating | 2 | 0 | **34** | 0 | 0 | 0 | 0 |
| earnings | 1 | 0 | 0 | **35** | 0 | 0 | 0 |
| untagged | 2 | 1 | 0 | 6 | 11 | 54 | 10 |

## Tag accuracy

| tag | precision | recall (weighted) |
|---|---|---|
| template | 100% (36/36) | 82% |
| halt | 100% (36/36) | 67% |
| rating | 94% (34/36) | 100% |
| earnings | 97% (35/36) | 79% |

- **Precision is the solid number.** It comes straight from each group's 36 rows. The 3 "errors" (2 in rating, 1 in earnings) were templates the template rule missed; the rating/earnings content was right.
- **Recall is rough.** It's weighted by real group size (one untagged row stands for ~13,700 articles, one halt row for ~770), so a single miss swings it a lot. Halt's 67% comes from one row and isn't meaningful. Earnings' 79% is the real finding: roughly 1 in 5 earnings headlines go untagged.
- **What leaks into `core`:** of the 84 untagged rows, 75 (89%) are macro/company/other. 6 earnings (7%), 2 templates and 1 halt slipped through. This is a limitation to report.

## The 12 misses

| my label | rules' group | headline |
|---|---|---|
| earnings | untagged | Accenture Tops Q4 Expectations, Guides Inline |
| earnings | untagged | OFS Credit Co Q2 Core NII $0.37 Beats $0.23 Estimate |
| earnings | untagged | TripAdvisor Misses The Boat On Earnings |
| earnings | untagged | Nvidia Steamrolls Q3 Estimates Fueled By Record Gaming, Data Center And Pro Viz Revenues |
| earnings | untagged | Archer-Daniels-Midland CEO Juan Luciano Says Expects Full-Year 2022 Earnings To Top $7/Share, Up From Prior Guidance Of $6.50 |
| earnings | untagged | Haynes Sees FY23 Revenues 15%-20% Higher Than FY22; Sees Q2 2023 Revenues Higher Than Q1 2023 And Q2 2022 |
| halt | untagged | InspireMD Resumes Trade +130% |
| template | earnings | 5 Small-Cap Industrial Goods Stocks With The Highest EPS Growth Forecast For Next 5 Years |
| template | rating | Benzinga's Top Upgrades |
| template | rating | Benzinga's Top Upgrades, Downgrades For May 1, 2019 |
| template | untagged | Morning Brief: Top Stories Dominating Financial Media on Wednesday, April 6 |
| template | untagged | Benzinga's Volume Movers |

**Patterns:** none of these is a wrong match; they're phrasings the rules don't know.
- **Earnings** written like news stories ("tops expectations", "misses", "steamrolls estimates", "sees FY23", "NII") instead of the data format the rule expects (`EPS`, `Q3 sales`, `guidance`).
- **Halt:** the rule needs "shares" before "resume trading".
- **Templates:** recurring Benzinga roundup columns ("Top Upgrades", "Volume Movers", "Morning Brief", "5 … Stocks With The Highest …") aren't in the template rule.

These are candidates for a future `rules_v2`, which would need a fresh labeled sample to measure fairly.

## FinBERT vs. my sentiment

- **Agreement:** 63% overall (weighted to real group sizes). Chance is 33%. The FinBERT paper reports ~86% on Financial PhraseBank, so it's weaker on Benzinga headlines.

| group | agreement | rows |
|---|---|---|
| earnings | 64% | 36 |
| halt | 61% | 36 |
| rating | 64% | 36 |
| template | 86% | 36 |
| **untagged (`core`)** | **57%** | 84 (about ±11 pts) |

**My sentiment (rows) vs. FinBERT's top label (columns):**

| my_sent | pos | neg | neu |
|---|---|---|---|
| pos | **50** | 11 | 19 |
| neg | 7 | **28** | 16 |
| neu | 10 | 18 | **69** |

- **The errors are mostly neutral confusion, not sign flips.** pos↔neg happened only 18 times out of 228 (8%); 63 of the 85 disagreements involve `neu`. For an index built on `p_pos - p_neg`, that adds noise toward 0 rather than bias.
- **The positive lean is in the headlines, not FinBERT.** I labeled 80 pos / 51 neg / 97 neu; FinBERT gave 67 / 57 / 104. FinBERT is slightly *less* positive than me, so the 37% positive share across all headlines reflects the news itself. That's another reason for the rolling z-score.
