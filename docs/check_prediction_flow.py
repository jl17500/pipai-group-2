"""Exercise the first-rating reveal on an isolated local Scentbook test server."""
import argparse
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright


def run(browser, url, width, height, stars):
    page = browser.new_page(
        viewport={"width": width, "height": height},
        is_mobile=width < 600, has_touch=width < 600,
    )
    page.set_default_timeout(8000)
    page.goto(url + "?quiz=1", wait_until="domcontentloaded")
    dialog = page.locator("dialog")
    for index, choice in enumerate([2, 3, 1, 0]):
        dialog.locator(".question").nth(index).locator("button").nth(choice).click()
    dialog.locator(".actions .primary").click()
    for _ in range(3):
        for index in [0, 2, 1]:
            dialog.locator(".rank-option").nth(index).click()
        dialog.locator(".actions .primary").click()
    page.locator(".profile-banner").wait_for()

    def profile():
        return page.request.get(url + "api/profile").json()

    def select_shampoo():
        page.locator("button.log:visible").first.click()
        dialog.locator(".search input").fill("detox shampoo")
        # Clicking a result while the input has focus must not collapse the sheet.
        row = dialog.locator(".log-results .row").filter(has_text="OUAI").first
        if width < 600:
            row.tap()
        else:
            row.click()

    pid = "care-4439539646534"
    predicted = profile()["estimates"][pid]
    select_shampoo()
    expect(dialog.locator(".prediction-result")).to_have_count(0)
    dialog.get_by_role("button", name=f"{stars} stars", exact=True).click()
    summary = dialog.locator(".log-summary")
    if width < 600:
        summary.locator(".art").tap()
    else:
        summary.locator(".identity").click()
    expect(dialog.locator(".product-heading")).to_contain_text("Detox Shampoo")
    dialog.get_by_role("button", name="Back to log").click()
    expect(summary).to_be_focused()
    expect(dialog.get_by_role("button", name=f"{stars} stars", exact=True)).to_have_attribute("aria-pressed", "true")
    dialog.get_by_text("Save & see prediction").click()
    result = dialog.locator(".prediction-result")
    expect(result.locator("dd").first).to_have_text(f"{predicted:.1f}")
    expect(result.locator("dd").last).to_have_text(f"{stars:.1f}")
    assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth")
    row = profile()["ratings"][0]
    assert row["id"] == pid and row["firstPrediction"] == predicted and row["stars"] == stars
    dialog.get_by_text("Done", exact=True).click()
    select_shampoo()
    dialog.get_by_role("button", name="2 stars", exact=True).click()
    dialog.get_by_text("Update rating", exact=True).click()
    expect(dialog).to_have_count(0)
    assert profile()["ratings"][0]["firstPrediction"] == predicted
    page.close()
    return predicted


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-url", required=True, help="Local server using a disposable database")
    parser.add_argument("--chromium", help="Optional Chromium executable path")
    args = parser.parse_args()
    if urlparse(args.test_url).hostname not in ("127.0.0.1", "localhost", "::1"):
        parser.error("Run on a local test server with disposable data.")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        scores = [run(browser, args.test_url.rstrip("/") + "/", *case)
                  for case in [(390, 844, 4), (320, 568, 1), (1180, 721, 1)]]
        assert len(set(scores)) == 1, "Identical histories should have identical forecasts."
        print("First ratings, misses and edits verified at three viewport sizes.")
        browser.close()
