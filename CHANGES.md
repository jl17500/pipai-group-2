# Discover and product details

- Align the last line of each Discover row. Show the price first, then the review score and count when available, then “See where to buy” if neither exists. Product pages name the review source.
- Keep the original retailer label in `rawSize`. Hide “Standard”, distinguish formats and refills, and accept existing price CSVs. Run `python -m tools.catalog.normalize_sizes` to audit labels or add `--write` to update them.
- Wrap long account names clear of the close button. The two-line name limit and full product titles are unchanged.

Run `python tests/browser/check_discover.py --test-url http://127.0.0.1:5050` against a disposable local build. It checks every card at 1280 and 390 pixels.

Photos for review include Dove Uplift (printed size badge), Gain Original (floral backdrop) and Brazilian Bum Bum Cream (tight label in the original cutout). No photos changed.
