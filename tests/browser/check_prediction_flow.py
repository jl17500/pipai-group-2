"""Exercise the first-rating reveal on an isolated local Scentbook test server."""
import argparse
from check_signup import sign_up
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright


def check_discovery(page, url, profile):
    rows = page.request.get(url + "api/catalog").json()
    groups = {p["id"]: p.get("scentGroup", p["id"]) for p in rows}
    cards = page.locator(".grid:visible").first.locator(".card")
    expect(cards).to_have_count(5)
    initial = profile()["matches"]
    titles = cards.locator(".view").all_text_contents()
    page.get_by_role("button", name="Show 5 more").click()
    expect(cards).to_have_count(10)
    assert cards.locator(".view").all_text_contents()[:5] == titles
    expanded = profile()["matches"]
    assert expanded[:5] == initial
    with page.expect_response("**/api/matches") as response:
        cards.nth(1).get_by_role("button", name="Swap").click()
    swapped = response.value.json()["matches"]
    assert swapped[:1] + swapped[2:] == expanded[:1] + expanded[2:]
    assert len({groups[p["id"]] for p in [*expanded, swapped[1]]}) == 11
    expect(cards.nth(1).locator(".view")).not_to_have_text(titles[1])
    category = page.get_by_label("Choose category")
    for key in ("perfume", "candle"):
        category.select_option(key)
        expect(page.locator(".grid:visible").nth(1).locator(".card").first).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def run(browser, url, width, height, stars):
    page = browser.new_page(
        viewport={"width": width, "height": height},
        is_mobile=width < 600, has_touch=width < 600,
    )
    page.set_default_timeout(8000)
    pilot_events = []
    page.on("request", lambda req: pilot_events.append(req.url) if "/api/pilot/events" in req.url else None)
    entry = {390: "quiz", 320: "quiz/", 1180: "?quiz=1"}[width]
    page.goto(url + entry, wait_until="domcontentloaded")
    dialog = page.locator("dialog")
    expect(dialog.locator(".quiz")).to_be_visible()
    page.reload(wait_until="domcontentloaded")
    expect(dialog.locator(".quiz")).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_have_count(0)
    expect(page).to_have_url(url)
    page.goto(url + entry, wait_until="domcontentloaded")
    for _ in range(3):
        for index in [0, 2, 1]:
            dialog.locator(".rank-option").nth(index).click()
        dialog.locator(".actions .primary").click()
    expect(dialog.locator(".quiz-prefs")).to_be_visible()
    dialog.get_by_role("button", name="Finish now").click()
    sign_up(page)
    expect(page).to_have_url(url + "#matches")

    def profile():
        return page.request.get(url + "api/profile").json()

    expect(page.locator(".profile-banner h1")).to_be_focused()
    first = page.locator(".grid:visible").first.locator(".card .view").first
    first.click()
    expect(dialog.locator(".match-explanation")).to_have_count(0)
    dialog.locator(".score-line").first.click()
    expect(dialog.locator(".match-explanation")).to_be_visible()
    assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth")
    dialog.locator(".score-line").first.click()
    expect(dialog.locator(".match-explanation")).to_have_count(0)
    page.keyboard.press("Escape")
    check_discovery(page, url, profile)

    prompt = page.get_by_role("button", name="Rate a scent you know")

    def select_shampoo(first_rating=False):
        (prompt if first_rating else page.locator("button.log:visible").first).click()
        dialog.locator(".search input").fill("detox shampoo")
        # Clicking a result while the input has focus must not collapse the sheet.
        row = dialog.locator(".log-results .row").filter(has_text="OUAI").first
        if width < 600:
            row.tap()
        else:
            row.click()

    pid = "care-4439539646534"
    predicted = profile()["estimates"][pid]
    expect(page.locator(".rating-prompt")).to_contain_text("0 of 5 rated")
    select_shampoo(first_rating=True)
    comparison = dialog.get_by_role("checkbox", name="Help improve recommendations")
    expect(dialog.locator(".rating input[type=checkbox]")).to_have_count(0)
    expect(comparison).to_have_count(0)
    assert profile()["comparePredictions"]
    assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth")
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
    with page.expect_request("**/api/rate") as submission:
        dialog.get_by_text("Save & see prediction").click()
    context = submission.value.post_data_json
    assert context["source"] == "log" and context["reviewsSeen"] is False
    assert isinstance(context["seen"], bool)
    result = dialog.locator(".prediction-result")
    expect(result.locator("dd").first).to_have_text(f"{predicted:.1f}")
    expect(result.locator("dd").last).to_have_text(f"{stars:.1f}")
    assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth")
    row = profile()["ratings"][0]
    assert row["id"] == pid and row["firstPrediction"] == predicted and row["stars"] == stars
    dialog.get_by_text("Done", exact=True).click()
    expect(prompt).to_be_visible()
    expect(page.locator(".rating-prompt")).to_contain_text("1 of 5 rated")
    select_shampoo()
    dialog.get_by_role("button", name="2 stars", exact=True).click()
    dialog.get_by_text("Update rating", exact=True).click()
    expect(dialog).to_have_count(0)
    assert profile()["ratings"][0]["firstPrediction"] == predicted
    expect(page.locator(".rating-prompt")).to_contain_text("1 of 5 rated")
    page.locator("header .account").click()
    expect(comparison).to_be_checked()
    expect(dialog.get_by_role("checkbox", name="Share my ratings")).not_to_be_checked()
    security = dialog.locator(".account-security")
    security.locator("summary").click()
    expect(security.get_by_label("Current password")).to_be_visible()
    assert security.evaluate("""el => {
        const [logout, remove] = el.querySelectorAll("button");
        const title = el.querySelector("summary").getBoundingClientRect();
        return logout.getBoundingClientRect().top - title.bottom >= 8 &&
               Math.abs(logout.getBoundingClientRect().left - remove.getBoundingClientRect().left) < 1;
    }""")
    assert dialog.evaluate("el => el.scrollHeight > el.clientHeight && el.scrollWidth <= el.clientWidth")
    if not page.evaluate("matchMedia('(forced-colors: active)').matches"):
        expect(dialog).to_have_css("scrollbar-width", "none")
        page.wait_for_function("""() => {
            const tools = document.querySelector("dialog.account .modal-tools");
            return parseFloat(getComputedStyle(tools, "::after").height) > 0;
        }""", timeout=3000)
    security.locator("summary").click()
    comparison.click()
    expect(comparison).not_to_be_checked()
    page.keyboard.press("Escape")
    if width == 320:
        with page.expect_response("**/api/feedback-settings"):
            page.get_by_role("button", name="Dismiss rating reminder").click()
    else:
        for product in profile()["matches"][:4]:
            assert page.request.post(url + "api/rate", data={"id": product["id"], "stars": 4}).ok
        assert len(profile()["ratings"]) == 5
    page.reload(wait_until="domcontentloaded")
    expect(page.locator(".profile-banner")).to_be_visible()
    expect(prompt).to_have_count(0)
    assert not profile()["comparePredictions"]
    page.locator("header .account").click()
    expect(comparison).not_to_be_checked()
    if width == 1180:
        comparison.click()
        expect(comparison).to_be_checked()
        page.keyboard.press("Escape")
        page.locator("button.log:visible").first.click()
        dialog.locator(".search input").fill("tide original")
        dialog.locator(".log-results .row").filter(has_text="Tide").first.click()
        dialog.locator(".log-summary .identity").click()
        for selector in (".review-link", ".score-line"):
            score = dialog.locator(selector).first
            score.scroll_into_view_if_needed()
            expect(score).to_be_in_viewport(ratio=0.5)
        dialog.get_by_role("button", name="Back to log").click()
        dialog.get_by_role("button", name="4 stars", exact=True).click()
        with page.expect_request("**/api/rate") as submission:
            dialog.get_by_text("Save & see prediction").click()
        context = submission.value.post_data_json
        assert context["seen"] and context["reviewsSeen"], context
        expect(dialog.locator(".prediction-result")).to_be_visible()
    assert not pilot_events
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
        print("Discovery, swaps, first ratings and edits verified at three viewport sizes.")
        browser.close()
