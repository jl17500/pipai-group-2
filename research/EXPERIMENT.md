# Scentbook | What the recovered reviews taught us

**Keep the production recommender unchanged.** The extra reviews gave a small benefit in a returning-reviewer subgroup. Overall, the same model with the new labels did not clearly outperform the version without them. The experiment measures like versus dislike on inferred Amazon scent opinions. It does not validate app match percentages, quiz answers or top-five rankings.

## Sentiment triage

A local word and character TF-IDF logistic classifier learned from 49,208 previous machine labels. Overall Amazon stars, product names as metadata and reviewer identities are excluded from the feature set. The text itself can mention products. We used pre-2021 references, excluded batch reviewers and people with later reference outcomes, and excluded exact normalized training-text matches from validation. The 38,331 later validation examples measure agreement with Claude's earlier estimates. No independent human labels were available.

| Prediction at a 0.85 model threshold | Agreed with prior label | Fraction of prior class found |
|---|---:|---:|
| Like | 17,957 / 18,679 (96.1%) | 76.7% |
| Dislike | 3,512 / 3,792 (92.6%) | 46.5% |

Prior scores 4–5 count as likes and 1–2 as dislikes. A 3, missing opinion or low model confidence leads to abstention. The reference text could contain multiple sentences. The new batch uses one sentence per review selected by the earlier sampler, which favors direct opinion wording. This difference can change accuracy.

Of 8,443 new sentences, 5,683 were classified as like, 317 as dislike and 2,443 were left unscored. **94.7% of accepted labels were positive.** The classifier missed over half the prior dislikes in validation. Avoid interpreting the new sample as a population approval rate. Look closely at language about excessive strength and odor control, especially for deodorants.

## Experiment

Every test reviewer contributes one previously inferred binary outcome, their earliest qualifying review from January 2021 onward. No new machine label serves as a test answer. The recommendation fits exclude all test people. Only their earlier history enters personalized predictions. Categories and title-derived families feed a shared logistic model with category adjustments and product-level shrinkage. Review-derived product family weights and aggregate ratings are excluded. Catalog selection, child grouping and review sampling happened retrospectively, so this is still a historical simulation.

The original fit uses 32,837 earlier binary outcomes. The expanded fit adds 2,899 machine estimates at half weight. Another 594 earlier estimates extend 333 test profiles. The remaining 2,507 accepted estimates are excluded from this comparison by the time and reviewer rules. The export in Research/Experiment/offline-model.json contains the expanded fit's coefficients and 3,166 candidate product priors. These are conditional on an opinion being either positive or negative. Do not display them as personal matches.

### How much did prediction improve?

Lower Brier scores mean less error in predicted probabilities. The comparison keeps the test people fixed across methods. The original and expanded columns describe research fits, separate from the live app.

| Test set | People | Popularity | Original | Expanded |
|---|---:|---:|---:|---:|
| All | 24,827 | 0.170931 | 0.170731 | 0.170631 |
| No prior history | 24,134 | 0.171269 | 0.171186 | 0.171136 |
| With prior history | 693 | 0.159139 | 0.154882 | 0.153049 |
| History extended by new labels | 333 | 0.148918 | 0.148868 | 0.145590 |
| Parent unseen by either fit | 4,145 | 0.174225 | 0.174703 | 0.174505 |

The last two slices overlap other rows. The overall improvement over the original fit was 0.000100 (paired 95% bootstrap interval −0.000052 to +0.000240). Against popularity the expanded model gained 0.000300 (+0.000065 to +0.000517). That small difference includes changes to the model itself. For returning reviewers the gain over the original was 0.001833 (+0.000098 to +0.003619). For the 333 people with extended profiles, the gain was uncertain (−0.000378 to +0.006976).

Weighting past opinions more heavily when title families overlapped changed 82 predictions. Using only the person's general tendency to like products on top of the expanded product model scored 0.152605 for returning reviewers, slightly better than 0.153049 with family overlap. That difference is inconclusive. We lack evidence that title-derived overlap identifies individual scent preferences.

### Category checks

| Category | People | Original | Expanded |
|---|---:|---:|---:|
| Laundry | 3,199 | 0.159422 | 0.158125 |
| Lotion | 2,413 | 0.182531 | 0.181746 |
| Oil | 2,360 | 0.165746 | 0.165172 |
| Body mist | 3,725 | 0.179817 | 0.179839 |
| Body wash | 3,959 | 0.153234 | 0.153333 |
| Conditioner | 3,149 | 0.175616 | 0.175800 |
| Shampoo | 3,088 | 0.174593 | 0.174877 |
| Deodorant | 2,934 | 0.180128 | 0.181149 |

These subgroup checks are exploratory, without multiple-comparison correction. The bootstrap resamples people and does not capture shared product errors or training uncertainty.

## Next test

Use a blind human check before scaling labels. A private CSV with 64 cases has been prepared locally. Each category has three predicted likes, three dislikes and two abstentions, shuffled without showing the predictions. Mark only scent preference. Use unclear for mixed reactions, complaints about the package, deodorant effectiveness or comments that describe scent without judging it. Score classes separately because the sample is balanced by design. Then collect actual quiz responses and ratings with the predicted score saved before feedback. Evaluate on later ratings from people unseen in training.

## Reproduction

The package contains aggregate results and the frozen product model. The private reviews, review keys and person histories remain outside it. Follow RECOVERY.md first with the original Duet ZIP and raw review files. From the app folder in PowerShell run the following in a research environment. No network access is needed after installing dependencies.

```powershell
py -3.12 -m pip install -r research\requirements.txt
py -3.12 research\local_sentiment.py "$HOME\Downloads\scentbook_full_handoff.zip"
py -3.12 research\compare_history.py
py -3.12 research\sentiment_audit.py
py -3.12 -m unittest discover -s research
```

After completing data/experiment/private-audit.csv with like, dislike or unclear, run `py -3.12 research\sentiment_audit.py --grade`. Keep the data folder private. The experiment and dependencies are separate from the app.
