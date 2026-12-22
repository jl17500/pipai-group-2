# Scentbook operations

Run commands from the repository root. For PowerShell, start with [local development](../README.md#local-development). The [team guide](README.md) covers signup, study enrollment and reports. See the [quiz comparison](quiz-options.md) for the three quiz formats.

## Local development

See the [cold-start audit and optional quiz ranking test](cold-start.md) for the catalog fingerprints, the existing quiz's note signals and the limits of the match percentages.

Use Node 22.12+ and Python 3.12. Set DATABASE_URL to a development PostgreSQL database, using the environment or a git-ignored .env file. Use a separate database for tests.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
export DATABASE_URL=postgresql://localhost/scentbook
MIGRATION_DATABASE_URL="$DATABASE_URL" .venv/bin/python -m backend.maintenance migrate
.venv/bin/python app.py
```

In a second terminal, run `cd frontend && npm ci && npm run dev`. Open http://localhost:5173. Vite proxies /api to Flask on port 5050. For a single server, run `npm run build` from frontend and open the Flask URL instead.

```bash
export TEST_DATABASE_URL=postgresql://localhost/scentbook_test
MIGRATION_DATABASE_URL="$TEST_DATABASE_URL" .venv/bin/python -m backend.maintenance migrate
.venv/bin/python -m unittest tests.test_library
```

## Production deployment

1. Back up the dedicated Scentbook database. As its owner, set `MIGRATION_DATABASE_URL` only in a one-off migration job and run `python -m backend.maintenance migrate`.
2. Create a separate login with `CREATE ROLE scentbook_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;` once. Set its password through the database provider or psql's `\password scentbook_runtime`. Run `psql "$MIGRATION_DATABASE_URL" -v ON_ERROR_STOP=1 -f db/runtime_grants.sql` as owner after each migration. Use only this restricted login in the web and cleanup services' `DATABASE_URL`. Keep ownership and migration credentials out of those services. Use a private connection or verified TLS.
3. The Docker image enables `SCENTBOOK_PRODUCTION=1`. Set it explicitly outside Docker. Serve through HTTPS. When exactly one trusted proxy overwrites forwarded client IP and protocol headers, block direct access and set `TRUST_PROXY=1`. Plain HTTP gets 403. Configure HTTP redirects at the edge and health checks over HTTPS. Confirm the public response has HSTS and the session cookie has Secure, HttpOnly and SameSite=Lax.
4. Create a separate Railway service with the runtime URL and config path `/railway.cleanup.toml`. It runs `python -m backend.maintenance cleanup` hourly at minute 15. Keep the web service on its own configuration. Alert on failed jobs. It removes expired sessions and throttle records and up to 500 guests older than 30 days without an active session or active pilot enrollment per run. Review backlog before increasing frequency.
5. Start with two Gunicorn workers and set container CPU and memory limits in the host dashboard after measuring model memory. Monitor 429 and 503 responses and database timeouts. Production permits 120 API requests per IP per minute and 10 per sensitive action per IP per 15 minutes. Login also limits attempts by identifier. Check shared-network traffic before changing limits.

### Retention and deletion

Registered profiles stay until deletion. Account → Account security and deletion requires a password and confirmation for permanent removal, including the profile's survey responses, follow relationships, saved items, purchases, reports, pilot records and sessions. Signing out everywhere retains the profile. Separate anonymous survey submissions without a profile are outside account deletion. Review these monthly and retire them once the approved research period ends. Set backup expiration to 30 days in the provider, restrict restores, and reapply deletions before restored data returns to service. Regenerate private reports and destroy outdated exports separately. Follow the [pilot guide](pilot.md) for withdrawal without deleting an account.

### Verification

Run the full checks from the repository root with a separate, disposable `TEST_DATABASE_URL` set in your shell. The quiz replay writes synthetic profiles to that database.

~~~sh
.venv/bin/python -m unittest discover -v
.venv/bin/python -m tools.evaluation.check_quiz_parity
node --test frontend/*.test.js
~~~

## Free email signup

Visitors can browse the catalog, save products, log ratings and complete the quiz. Seeing recommendations and using social features requires an account with an email and a completed quiz. A visitor who signs up first goes directly to the quiz. A visitor who finishes first can register to keep that guest library or sign in to apply the new quiz to an existing account. Signing in does not merge guest lists.

The existing schema initializer adds an optional email column and a case-insensitive unique index. Existing accounts can sign in by username and add an email once. Email stays out of the public profile, friend feed and study exports. The server validates email format and uniqueness. It does not verify mailbox ownership or send email. Email-based password recovery is unavailable. Use a separate test database for browser checks.

## Test profiles in a private preview

After building the frontend and setting a development DATABASE_URL, run `.venv/bin/gunicorn --bind 0.0.0.0:3000 preview:app`. Open `/?profiles=1` or choose **Try a test profile** in Account. Maya and Zoe prefer fresh scents, Iris and Nina floral, Theo and Kai woody, Luna and Remy sweet. Each starts with saves across thirteen categories and ratings across twelve. The only aftershave is saved for later. Compare Bal d’Afrique or Tide Original across all eight. Select a profile to open its lists. Use the account button to switch or exit. The app keeps your original session.

The eight profiles share synthetic activity. Anyone with preview access can edit them. Changes persist across restarts. They use the separate PostgreSQL schema `scentbook_demo` and stay out of the normal shelf export. Use only fictional data in the preview profiles. The production entry point `app:app` disables profile switching unless `SCENTBOOK_TEST_ACCOUNTS=1` is set.

To show the test accounts on the live site:

1. Run `python -m backend.maintenance test-accounts` once with `MIGRATION_DATABASE_URL` set to the owner connection. This creates `scentbook_demo` and lets the web role use it. It leaves real accounts alone and is safe to repeat.
2. Set `SCENTBOOK_TEST_ACCOUNTS=1` on the web service and redeploy.

Every visitor can then open and edit the samples from Account. Remove the variable to hide them again.

## Reviewer login

Run `python -m backend.maintenance reviewer` with `MIGRATION_DATABASE_URL` set to the owner's public connection. It prints a read-only URL once. That login sees four views in the `review` schema (people, quiz_answers, ratings, recommendations) with coded people, and none of the original tables. It leaves out emails, usernames, password hashes, demographics and anyone who turned off **Help improve recommendations**. Never share the owner URL. To end access, run `drop owned by scentbook_reviewer; drop role scentbook_reviewer;` as owner.

## Interface and data

- The React app lives in frontend/src. The Scentbook mark is a custom SVG in frontend/public. The hero, 16 featured product illustrations and ingredient images are generated artwork. The app includes 120 locally served cutouts and 7,876 on-demand WebP thumbnails. If a local photo fails, the card tries the source image before showing the brand and “No photo”. The Votivo Christmas Sage tin has a known incorrect image and skips both sources.
- The 3,877 Amazon care thumbnails live in `frontend/public/care/`, keyed by parent ASIN. To rebuild these and the smaller phone banner, install Pillow and run `python -m tools.catalog.build_thumbnails PATH_TO_JPEGS` with local copies of the selected images from `catalog/amazon_care.json`. Keep their original filenames. Check image permissions before distributing them. The app build and tests use the checked-in WebPs and require no downloads.
- Thumbnails in `frontend/public/photos/` use the catalog ID as the filename. Their sources are the image fields in catalog/care.json and catalog/listings.json, with the Michael Kors correction documented in `frontend/src/productArt.js`. For a new product, add its WebP at up to 384 px on the longest side, then run `python -m tools.catalog.photo_palette` with Pillow installed. Commit the updated thumbnail index with the image. The app uses the packaging tint, with a scent-based fallback for neutral packaging. Manual overrides live in `frontend/src/packaging.json`.
- The original model contains 3,274 perfume and candle listings. catalog/listings.json matches ASINs to store names, image filenames, published star ratings and rating counts from [Amazon Reviews 2023](https://amazon-reviews-2023.github.io/) product metadata. The product page and review sort use the published average_rating and rating_number for each parent ASIN. The ranking model’s internal statistic stays separate. The catalog reflects that snapshot. Availability, images and packaging may change.
- catalog/care.json adds 859 products from [brand catalogs and Amazon listings](../research/INTAKE.md) for the original total of 4,133, including hair care, lotions, oils and laundry. Each record includes a source link. The source ledger is catalog/care_sources.csv. Scent tags and family assignments are editorial approximations. Check product identities, image usage rights and brand claims before a public launch.
- [The December 19 batch](catalog-sources.md) adds 226 products from catalog/additions.json. The three products in the rating suggestions (Old Spice Fiji wash, Swagger deodorant and method Pure Peace) use local thumbnails. The other 223 use external photos. Restart after updating the catalog. Regenerate private fingerprint files if you use them. The bundled cues work without a rebuild.
- backend/library_api.py serves the catalog and manages server-side libraries. Guest cookies and signed-in sessions expire after 30 days. Registration preserves the guest library. Signing into an existing account switches libraries without merging. Accounts use hashed passwords and random HTTP-only session cookies. Public sharing exposes only the username and latest 50 product ratings with dates to signed-in followers. See the production deployment steps above for rate limits and retention.
- For design testing, use disposable credentials. Never commit user data or database URLs.

## Recommendation defaults

Production (`app:app`) and the private preview (`preview:app`) use the same ranking defaults. Only the preview enables fictional profiles. The [packaged perfume weights](../model/perfume_cues.json) and fourth-pick rule work from a clean checkout. The ranking update requires no additional downloads or quiz retakes. Previous lists stay in place. New batches use the updated ranking.

See [release checks and rollback](cold-start.md#production-defaults) before deployment. Existing environment overrides still take precedence.

## Recommendation scope

The Scentbook interface uses an experimental [shared ranking model](model-plan.md) in backend/library_api.py. The v2 quiz coefficients come from simulated ratings. Eight care categories borrow the scent-family coefficients learned on perfumes and candles. After a rating, a shared regression fitted on 4,842 Amazon training reviews adjusts related products. A 90% match means 4.5 estimated stars out of five. The percentage has no probability interpretation. The legacy API and generated exports retain their original behavior. The shared model has no proven advantage over popularity.

The original [smell-model](https://github.com/jl17500/smell-model) uses a different survey. The [scent-models rating loop](https://github.com/pgue25/scent-models/tree/rating-loop) uses survey_responses and product_ratings. Only products shown by the quiz are written to that feedback table through the new interface. Rating edits update the original response and product pair. Suggestions retain rank, model version, wildcard, score and swap status. Treat swaps as missing feedback. Self-selected ratings and bookmarks live in shelf.

The additive schema migration records the server estimate, model version, quiz context and time before a first rating. Edits preserve the snapshot. Removal clears it. Existing rows have unknown context. The private shelf export includes the original scent ranks and reports coverage and mean absolute error by category, source and version. Use a migrated database and exclude preview fixtures.

## Review kit

After building the frontend, run `.venv/bin/python docs/studio/build.py` to generate a searchable product notebook, the photo checker and review CSV in frontend/dist/studio. For a project download, run `git archive --format=zip --prefix=scentbook/ -o frontend/dist/studio/scentbook-source.zip HEAD`. These files are for private preview. The normal production build does not publish the review kit.

## Product corrections

Guests and members can flag a listing from its detail view or the Log a scent screen. Submissions stay private in catalog_reports. A repeat report by the same profile for the same issue and product updates the original row. Access is limited to the database team. Review the highest-volume issues first, then check product_id against the catalog and mark reviewed rows with resolved_at. Avoid sharing free text or profile IDs in the photo CSV.

```sql
select product_id, reason, count(*) as reports, max(reported_at) as latest
from catalog_reports where resolved_at is null
group by product_id, reason order by reports desc, latest desc;
```

## Price comparisons and ratings

catalog/offers.json includes US price observations from December 12–15, 2026. Each row names the retailer, exact listing URL, size and listed price in USD. Rows without a store icon use the retailer’s initial. Source icon URLs are in docs/studio/store-icons.json. A crossed-out price is the seller’s stated comparison price. Taxes, shipping and subscription offers are excluded. Verify currency, availability, merchant permissions, imagery and exact variants before public use. No affiliate parameters are added. Ranking uses price for the same size within the product. Open /?product=B00XYM5Q2I&view=shop to test.

For a later complete snapshot, use the studio store-offers.csv as a template. Update price and listPrice from permitted sources, retain the exact URLs and sizes, and run `python -m tools.catalog.record_prices path/to/new.csv YYYY-MM-DD` with the observation date. Review the diff, restart the server and regenerate the kit. The chart compares retailers for the selected size. Tap a store to isolate its history, or drag across the chart to inspect prices by date. Stores with identical histories share a line. The headline compares the selected price with the first observation in the window. If unchanged, it shows the gap to the next retailer when there is a single cheapest offer. This process is manual. No background crawler is running. Price history expands when two or more dated observations exist. The 7, 30 and 90 day windows end on the latest observation for the selected size. The chart plots only recorded dates. “Similar scents for less” requires the same category and labeled size, at least two shared notes and a price at least 10% lower. These are suggestions based on notes. They have not been tested as dupes.

Store links do not record purchases. Rate a scent after trying it, whether it was a sample, a gift or a purchase. Existing purchase records can still be removed from the product page without changing the star rating.

## Cross-category research

Run `python -m tools.reports.export_shelf` offline against a research-approved database with DATABASE_URL and a private random RESEARCH_EXPORT_KEY of at least 32 bytes. The script writes private_exports/shelf.csv once. Keep the key stable and separate from exports. Use only authorized participant records. Each profile has one pseudonym across quiz attempts. Multiple accounts on different devices cannot be linked reliably.

**Help improve recommendations** controls both the [comparison report](pilot.md#compare-predictions-on-regular-accounts) and the CSV. Both require a retained first-rating snapshot and a currently eligible regular account. Guests, opt-outs and historical ratings without a snapshot are excluded. The replay uses the same rule. The quiz and top-five aggregates exclude opted-out accounts and only count quizzes from the current participation period.

The evaluation CSV contains a keyed profile code, quiz ranks, product information, first and latest ratings, UTC dates, predictions, suggestion context and score visibility. It omits credentials, demographics, exact timestamps and purchases. Compare forecasts against `first_rating`. The `rating` field reflects later edits. The code links retakes and is pseudonymous. Limit access and securely retire previous files when consent changes. Turning the setting off cannot recall copies already generated. Recreate exports from current records before analysis. Shared training requires separate permission.

## Check a prediction before the first rating

In a fresh session, take the quiz and create a free test account. Use + to search for a familiar scent and rate it. When a prediction exists, the log flow hides it until the first save. The comparison uses the server’s pre-rating snapshot and requires a match with the estimate the browser held before submission. Rating edits preserve that snapshot. Removing a rating clears it. The owner receives the snapshot in firstPrediction. The friends feed excludes it.

This interaction demonstrates inference. A user could already have seen a score in another view, and an app demo does not measure population accuracy. For a live demo, have the participant choose the product and write down the rating before opening the app.

For a repeatable browser check, build the frontend and start app:app on loopback port 3083 with DATABASE_URL set to a disposable test database. The script creates disposable accounts and ratings. Install Playwright in a separate test environment, then run the commands below. The checks cover a close example, a large miss, edits, and mobile search focus.

```sh
python -m playwright install chromium
python tests/browser/check_prediction_flow.py --test-url http://127.0.0.1:3083
```

The [quiz model experiment](quiz-candidate.md) covers the optional candidate, scoring safeguards, validation results and rollback. It is disabled by default.

For regular accounts, run [quiz_results.sql](../db/reports/quiz_results.sql) in Postgres. Each newly unlocked quiz stores its initial scent families, ordered recommendations and percentages in survey_responses.initial_result. Retakes create separate rows. Older results stay unknown. The report counts accounts separately from retakes and compares initial scores with current star ratings linked to those suggestions. Unrated matches are excluded from error calculations. A returned result does not establish which cards were seen.

Ratings immediately personalize related scores and future picks for that account. They do not automatically retrain the shared coefficients. Use the private export above to evaluate later model changes.

See the [natural usage pilot guide](pilot.md) for private invitations, rehearsal and evaluation.
