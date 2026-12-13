# Scentbook | Restoring reviewer histories

**Adopt the new sampling method for the next labeling experiment. Keep the current app model.** The new sample retains 6.8 times as many repeat reviewers for the same number of review sentences. Whether it improves recommendations still needs a separate test.

I scanned 49,542,735 reviews from Amazon Reviews 2023 Beauty and Household. Both smell-mention counts match the original run (472,805 and 137,543). All 92,617 previous Step 3 review keys matched. The result was 425,325 eligible mentions across 2,630 shortlisted parent listings after exclusions and deduplication. A mention alone does not tell us whether someone liked a scent.

## Same budget, different samples

| Measure | Helpful first | Preserve histories |
|---|---:|---:|
| Sample sentences | 34,251 | 34,251 |
| Distinct parent listings | 2,630 | 2,630 |
| Distinct reviewers | 32,843 | 20,589 |
| At least two parents | 1,093 | 7,474 |
| At least three parents | 182 | 2,981 |
| Multiple care categories | 813 | 6,211 |
| Also mentioned a legacy perfume scent | 1,143 | 1,098 |

The new sample exchanges some reviewer breadth for longer histories. Keep the broader pool for popularity estimates. The comparison used the same eligible pool, latest review per person and canonical parent, and a maximum of 15 sentences per parent, one per review. The baseline sorts by helpful votes and length. The alternative fills histories spanning at least three products first, then pairs, favoring multiple categories, before filling remaining slots by helpfulness. It never picks based on star values. A parent is only a budget and deduplication unit. Exact child IDs are retained. The process skipped 41,369 mentions of ambiguous children under split parents. Unverified child mappings can still contain errors.

Restricting both samplers to explicit positive or negative phrases left 5,358 repeat reviewers versus 761. Only 340 versus 51 had both signs. Phrase rules agreed with 97.1% of previously inferred positive cases and 94.0% of negative cases among matched phrases, counting a neutral rating as disagreement. This measures agreement with earlier machine labels. It cannot replace an independent human check.

## Ranking and decision

The 64,630 eligible, previously scored reviews yielded 481 people with at least three distinct parent listings. Ties removed 203 pairs, leaving 278. Popularity earned 157.5/278 (56.7%) versus 156.5/278 (56.3%) for a simple personal adjustment based on words in product titles. It changed only three orderings. This one-pair difference is inconclusive. The diagnostic tests a simple adjustment, not a retrained v3.

The two files covered 1,266 legacy perfume parents. Of 406 with multiple children, ten had conflicting scent keywords. Check them before sharing labels across sizes. Candle variants remain unresolved.

## Next decision

Of the 34,251 selected sentences, 18,288 already have inferred ratings and 1,818 were previously examined without a rating. Of the remaining 14,145, 14,141 belong to repeat reviewers and 8,443 belong to histories spanning at least three parents. The private queue excludes every previously processed review, including abstentions. It has not been sent anywhere. Review a small, category-balanced sample manually before paying for any batch. Use the separate blind product sheet to check family labels. Keep product descriptors and reviewer outcomes separate, with disjoint people and strict time cutoffs for any future evaluation.

## What the files mean

The download's Research/Recovery directory contains the combined **offline** inventory, candidate links and aggregate diagnostics. The application still uses the original preview data. The inventory has one record per source ID. No reviewer IDs, review sentences or private matching key from Amazon are in the packet.

- catalog.jsonl includes 3,528 app records and 3,892 Amazon candidates from Claude's Step 5. These are 7,420 source rows before duplicate resolution. The 254 preview care entries retain their IDs, images and data. The 67 older care entries in the ZIP were superseded, including 61 differences in notes. Preserve the nested care object when exporting back to the app.
- All Amazon candidates need review. The 3,168 shortlisted **parents** set the sampling budget. Their children keep separate ASINs. Product status excludes 532 unscented items and 17 with missing family weights from scent matching. The 101 small rounding differences are normalized. Amazon family weights remain provisional. Parent review totals are named parent_rating_count. No price, image, rating or size has been copied from a possible match.
- possible-links.csv lists 43 title-based leads across 20 app products. This is a conservative shortlist. For example, the OUAI Hair Oil appears to match the 1.5 fl oz size. The OUAI Detox refill and OSEA oil differ in size. Check child barcode, size, pack, formula and scent before sharing any information.
- coverage.json compares samples under an identical budget per parent. The direct phrase check uses narrower words to assess the potential for explicit opinions. It is a diagnostic only. Positive phrases agree with an earlier inferred 4–5, negative with 1–2. An ambiguous phrase should be skipped. These checks cannot establish human accuracy.
- legacy-flags.json lists existing perfume parents whose children have conflicting dominant scent keywords. Each child entry contains ASIN, review volume and dominant keyword if available. Signals require at least 15 reviews, three hits and more than half of scent-term hits. This flags possible variant mixing, not proof. The two streams had no coverage of the legacy candle catalog.
- ranking-check.json is a small feasibility check. Users with at least three products supply one pair each. The two latest products are hidden together and compared at the earlier timestamp. The reference is product popularity shrunk to the category mean using only earlier data from other people outside the test group. A fixed adjustment uses prior opinions on products sharing title-derived families. Neither method sees a user's future ratings. Ties in actual ratings are excluded. Predicted ties get half credit. Catalog membership and the original review labels were selected retrospectively. This is not a prospective test of quiz accuracy or evidence to deploy a model.

## Reproduce locally

The ZIP includes the results already. For a fresh run, keep the original handoff ZIP in Downloads. Place Beauty_and_Personal_Care.jsonl.gz and Health_and_Household.jsonl.gz in ScentbookRaw under your home directory. The links are in REVIEW.md. No metadata downloads are required for this run.

From a **fresh** extracted Scentbook/app directory in PowerShell with Python 3.12, run the following. These scripts use the standard library and local files only. Keep data/ private. The two extracts need the same private.key to join pseudonymous reviewers across files. Regenerate both together if that key is lost.

```powershell
$archive = "$HOME\Downloads\scentbook_full_handoff.zip"
$raw = "$HOME\ScentbookRaw"
py -3.12 -m unittest discover -s research
py -3.12 research\reconcile.py $archive --out data\study
py -3.12 research\recover_reviews.py $archive Beauty_and_Personal_Care --raw-dir $raw
py -3.12 research\recover_reviews.py $archive Health_and_Household --raw-dir $raw
py -3.12 research\resample.py $archive
py -3.12 research\history_check.py
py -3.12 research\review_queue.py $archive
```

No scripts call a language model, push to GitHub, modify the database or deploy. New labeling is gated on review of the counts. The ranking check uses earlier inferred outcomes only.
