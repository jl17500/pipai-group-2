# Scentbook | Shorter quiz and scent-note experiment

**Keep the faster quiz. Keep the new scoring models offline.** No new questions, extra user data, paid API calls, production changes or deployment are required.

## Quiz

The same four screens now take three fewer taps. Users rank their top three choices on each scent screen. The screen fills fourth place automatically. Tapping a chosen item removes it and reopens the remaining choices. The vertical layout and Back button are preserved. The server receives three complete rankings of four options each, plus the four existing background fields. No new ingredient terms or note-identification tasks appear.

Verified on 320 × 568, 390 × 844 and 1280 × 810 viewports with a disposable local database. The test covered undo, Back, submission of 16 fields and five returned products. See Research/Notes for the screenshots.

## Recover more dislikes

I added word patterns for strong, weak and unpleasant scents, negation and body-odor language to a local text classifier. They are learned features. A sentence about deodorant effectiveness alone should not imply that a reviewer dislikes the product's fragrance.

I selected a 0.74 dislike threshold using a 2020 calibration sample of 13,979 reviews, then fit on 49,208 pre-2021 references. The like threshold stayed at 0.85. The later comparison uses the same 38,331 reference examples as the previous experiment. Scores measure agreement with earlier machine judgments. They need human validation.

| Metric | Previous | Revised |
|---|---:|---:|
| Reference dislikes found | 3,512 of 7,552 | 4,373 of 7,552 |
| Dislike recall | 46.5% | 57.9% |
| Dislike precision | 92.6% | 89.1% |
| Dislikes in the 8,443 new sentences | 317 | 439 |
| Likes in the new sentences | 5,683 | 5,694 |
| Left unscored | 2,443 | 2,310 |

The revised classifier recovered 861 additional reference dislikes on net. It also incorrectly marked 536 cases as dislikes, up from 280. For now, use it to prioritize human review. No negative label from this experiment changes a user's recommendations.

## Fit note effects across eight categories

The offline model learns a shared effect for each note plus a more strongly regularized category adjustment. A separate history adjustment gives more weight to previously rated products with the same note, especially in the same category. It uses the existing product titles and Amazon scent fields. Review-derived note labels are excluded. The extra note features are withheld when parent descriptions could mix child variants.

Of 3,166 shortlisted scented candidates with valid weights, 1,218 had usable note terms, spanning 100 terms. These are metadata matches, not verified ingredients. Only 24 of 695 returning reviewers had a prior product with a matching term.

| Method | Brier error on 24,827 people |
|---|---:|
| Popularity with revised labels | 0.170877 |
| Previous research fit | 0.170631 |
| Revised dislikes only | 0.170584 |
| Revised dislikes plus category and note effects | 0.170760 |
| Also weight a person's history by note overlap | 0.170742 |

Lower is better. The last method scored worse than the previous fit by 0.000111, with a paired 95% interval for improvement from −0.000341 to +0.000123. Shampoo and body wash showed encouraging exploratory results. The gains did not generalize to all categories. These are binary preference experiments with the earlier time split described in EXPERIMENT.md. No Amazon reviewer supplied quiz answers.

## Do the top five improve?

For each of 38 people with enough separate products, I hid their last six reviews and ranked those six from earlier history. Training used only other people, only reviews before the start of each test year and only previously inferred reference labels. All 38 test people were excluded from every shared fit. New classifier predictions were excluded from these historical folds to avoid training on future information. The rank metric gives more credit to placing higher-rated products near the top. Higher NDCG@5 is better.

| Ranking method | NDCG@5 |
|---|---:|
| Popularity | 0.8986 |
| Four families | 0.8907 |
| Category and note effects | 0.8863 |
| Personal note overlap | 0.8863 |

Only four people shared any extracted note between earlier history and a hidden product. The paired 95% interval for the personalized method's difference versus popularity was −0.0269 to +0.0003. With just six known candidates per person, the scores do not measure discovery from the full catalog. They are not a percentage of people satisfied. Do not switch the app model on this evidence.

## Measure the actual first five

With the app dependencies installed and DATABASE_URL configured for the intended database, run `py -3.12 -m tools.reports.top_five_report` from the app folder. The tool opens a read-only transaction. It returns aggregate counts by model version and original rank, including how often a product was offered, swapped, rated and rated at least four stars. It also compares stored predictions to the latest ratings. The first five suggestions are identified by their shared insert timestamp. Subsequent replacements and extra pages are excluded. An offer does not prove that a user saw the item. Unrated offers count toward coverage and never count as negative opinions.

The local database contains testing activity, so no app outcome numbers from that database are presented here. Check coverage alongside error. Voluntary ratings are selective.

## Reproduce

Follow RECOVERY.md and EXPERIMENT.md first. Keep the original handoff ZIP separate. With research dependencies installed, run from the app folder in PowerShell.

```powershell
$archive = "$HOME\Downloads\scentbook_full_handoff.zip"
py -3.12 research\dislike.py $archive
py -3.12 research\note_ranking.py $archive
py -3.12 research\sentiment_audit.py --experiment data\notes
py -3.12 -m unittest discover -s research
```

The audit creates a local blind sample. Complete the human_label column with like, dislike or unclear before using the same audit command with --grade. Files under data/ stay private. The downloadable packet contains aggregate results and offline model coefficients, excluding review sentences, private identifiers and reviewer histories.
