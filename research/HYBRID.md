# Scentbook | Learning from ratings without adding quiz questions

**Keep the existing quiz and scoring defaults.** The experimental profile matcher responds to individual likes and dislikes. Its offline accuracy is close to the previous four-family benchmark, and the top-five sample is too small to show a reliable gain.

## What changed

The quiz file, questions, order, required fields and scoring inputs are unchanged. The app continues to use its existing catalog of 3,528 products. The downloadable Research/Hybrid folder includes their vectors and separate profiles for 3,166 Amazon candidates. The candidate IDs have not been added to the live catalog.

The profile vocabulary groups familiar notes into accords. For example, lemon and bergamot have separate coordinates and share a citrus coordinate. A sparse unit vector makes exact matches stronger than broad similarities. These are evidence weights, not measurements of chemical concentrations.

For Amazon candidates the pipeline checks listing scent fields, titles and scent-related phrases in feature bullets and descriptions. It skips conflicting listings, unusually broad assortments and parent-level notes on known split variants. Candidate notes inferred solely from reviews need support from at least two different people. Strength requires at least three votes and a two-thirds majority. The review scan keeps up to 15 short excerpts per parent, excludes known sentiment and evaluation reviewers, and applies time cutoffs. Earlier ranking folds only use earlier review evidence. Metadata, shortlist selection and variant splitting are retrospective, so live testing still matters.

| Coverage | Products |
|---|---:|
| Eligible candidate products | 3,166 |
| Previous title and scent-field method | 1,218 |
| New profile with at least a note or accord | 1,628 |
| At least one specific note | 1,296 |
| Sufficient intensity evidence | 34 |

The new method covers 51.4% versus 38.5% before. The broader measure includes general accords like fresh. The extra 410 records are a net count, not proof that every description is accurate. Intensity is unknown for most products. Review the source tags in candidate-profiles.jsonl before importing them. A note extracted from marketing copy may be an ingredient or a comparison.

## Personalization

A global preference model shares information across categories and fits smaller category-specific adjustments for individual notes. Each rating contributes its difference from the prior prediction. The update estimates the person's general rating tendency, then a category effect, then scent similarity, then same-category similarity. Each step is damped to limit the impact of one opinion.

The opt-in app implementation starts with the same quiz predictions as the current app. It calculates updates from each profile's most recent 40 ratings using app catalog notes. Edits replace earlier opinions and removing a rating removes its effect. The target product cannot predict itself. Bookmarks and swaps are not dislikes. Existing suggestions keep their positions and recorded initial predictions. Displayed estimates and subsequent recommendations respond to current ratings.

The offline Amazon experiment uses inferred binary preferences and its own fitted prior. The app uses quiz-based star estimates. The offline coefficients cannot be substituted directly for app match percentages.

## Results

The time-based test compared methods on 24,827 people. Global fits used only earlier reviews from other people. Each target is a prior machine-labeled review, never one of the new classifier predictions. Lower Brier error is better.

| Method | All | Returning (695) |
|---|---:|---:|
| Popularity | 0.170831 | 0.158594 |
| Four-family reference | 0.170584 | 0.153365 |
| Enriched product prior alone | 0.170962 | 0.159464 |
| Enriched with personal history | 0.170770 | 0.152610 |

The returning-user gain over the four-family approach was 0.000755 with a paired 95% interval from −0.001297 to +0.002941. The overall gain was −0.000186 with an interval from −0.000375 to +0.000013. Shampoo was promising, but oils and deodorant regressed. The subgroup results are exploratory.

For each of 38 people with enough separate reviews, I hid the latest six products and ranked them from earlier history. Models were trained with other people before the start of each test year. The score rewards placing higher-rated products near the top. Higher NDCG@5 is better.

| Method | NDCG@5 |
|---|---:|
| Popularity | 0.8986 |
| Four families | 0.8907 |
| Enriched product prior | 0.8940 |
| Personal profile | 0.8922 |
| Pairwise ranker | 0.8892 |

The profile gained 0.0015 over four families (95% interval −0.0123 to +0.0142). Seventeen people had a shared vector coordinate between history and test products. This can include broad accords. Ranking six known purchases is much easier than recommending five from a catalog, and these users did not take our quiz.

A collaborative comparison required three people to have reviewed both products. Only 46 product links qualified and none changed the held-out binary predictions. Pairwise ranking had zero to 53 usable training comparisons per historical fit. When no pairs were available the ranker fell back to profile scores. Neither method warrants a production rollout.

## Local use

Use the app setup in README.md. The following PowerShell commands opt into the profile matcher for a local app process. Use a separate development database. The setting applies to the library and matches API and records a separate policy version. The legacy /api/recommend endpoint retains v2.

```powershell
$env:SCENTBOOK_PROFILE_MODEL = "1"
.\.venv\Scripts\python.exe app.py
```

Stop that process and remove the setting with `Remove-Item Env:SCENTBOOK_PROFILE_MODEL` to restore the default. There is no schema change. No experimental setting is enabled in the shared preview.

For a later quiz study, `tools/evaluation/quiz_replay.py` uses a read-only database connection and prints aggregate errors only. It compares the quiz-only star estimate with three alternatives. Each alternative neutralizes a different ranking grid by averaging its model inputs over all 24 possible orders. On profiles with earlier ratings, it also compares both matchers. The script uses the quiz active at first rating, the latest retained outcome and only earlier rating values whose edit timestamp precedes the target. Deleted or superseded history cannot be reconstructed. The mean absolute error weights each profile equally. The ranking-grid diagnostic cannot establish whether a shorter quiz improves completion. That needs a future randomized test with real users.

No real-user results are claimed. The local database contains test activity. Keep the full quiz as the control until real feedback is available.

## Reproduce the research

Follow RECOVERY.md, EXPERIMENT.md and NOTES.md first. From the app directory with research dependencies installed, run the following in PowerShell.

```powershell
$archive = "$HOME\Downloads\scentbook_full_handoff.zip"
py -3.12 research\enrich.py $archive
py -3.12 research\hybrid.py $archive
py -3.12 -m unittest discover -s research
```

Use a new output directory for repeat runs. Both scripts accept --out. The package contains aggregate metrics, product vectors and the research fit. Keep data/ private. Review excerpts, reviewer IDs and user histories are excluded from the download.
