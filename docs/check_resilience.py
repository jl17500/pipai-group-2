"""Exercise interrupted quizzes, blocked images, slow catalogs and failed form submissions."""
import argparse
from check_signup import sign_up
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def check_cutouts(browser, url):
    """Simulate both layers failing without depending on external image hosts."""
    photo = Path(__file__).resolve().parents[1] / 'frontend/src/cutouts/care-4439539646534.webp'
    for failure in ('none', 'local', 'both'):
        page = browser.new_page(viewport=dict(width=390, height=844))
        def intercept(route):
            request = route.request
            if request.resource_type != 'image':
                return route.continue_()
            if urlsplit(request.url).hostname == 'cdn.shopify.com' and failure == 'local':
                return route.fulfill(path=photo)
            if (urlsplit(request.url).hostname != urlsplit(url).hostname or
                    (failure != 'none' and 'care-4439539646534' in request.url)):
                return route.abort()
            return route.continue_()

        page.route('**/*', intercept)
        page.goto(url, wait_until='domcontentloaded')
        card = page.locator('.card').filter(has_text='Detox Shampoo').first
        if failure == 'both':
            expect(card.locator('.missing-photo')).to_have_text('OUAINo photo')
        else:
            kind = 'cutout' if failure == 'none' else 'brand-image'
            expect(card.locator(f'img.{kind}.ready')).to_be_visible()
        page.close()


def check(browser, url, width, height, output):
    page = browser.new_page(viewport=dict(width=width, height=height),
                            is_mobile=width < 600, has_touch=width < 600)
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def snap(name):
        if output:
            output.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=output / f"{width}-{name}.png")

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def step(n):
        expect(page.locator("dialog .progress")).to_have_text(f"Step {n} of 4")

    pending = []
    page.route("**/api/catalog*", lambda route: pending.append(route))
    page.route("**/assets.unileversolutions.com/**", lambda route: route.abort())
    page.goto(url, wait_until="domcontentloaded")
    expect(page.locator(".hero button")).to_be_visible()
    expect(page.locator(".loading-grid .art").first).to_be_visible()
    page.wait_for_timeout(3000)
    snap("loading")
    page.locator(".hero button").click()
    step(1)
    pending.pop().continue_()
    page.unroute("**/api/catalog*")
    for answer in ["Clean linen", "Leather", "Coconut", "Next",
                   "Bakery", "Spring garden", "Wood fire", "Next", "Cedar & sandalwood"]:
        button(answer).click()
    step(3)
    for kind in ("outside", "close"):
        if kind == "outside":
            page.mouse.click(4, 4)
        else:
            button("Close").click()
        expect(page.locator("dialog")).to_have_count(0)
        page.locator(".hero button").click()
        step(3)
        expect(button("Cedar & sandalwood, rank 1")).to_have_attribute("aria-pressed", "true")
    snap("resumed-quiz")
    page.go_back()
    step(2)
    expect(button("Bakery, rank 1")).to_be_visible()
    button("Back").click()
    step(1)
    for answer in ["Clean linen, rank 1", "Leather, rank 2", "Coconut, rank 3"]:
        expect(button(answer)).to_have_attribute("aria-pressed", "true")
    page.go_forward()
    step(2)
    button("Next").click()
    step(3)
    expect(button("Cedar & sandalwood, rank 1")).to_be_visible()
    page.keyboard.press("Escape")
    step(2)
    page.go_back()
    step(1)
    page.go_back()
    expect(page.locator("dialog")).to_have_count(0)
    field = page.locator(".explore .search input")
    field.fill("AXE")
    card = page.locator(".card").filter(has_text="Aqua Bergamot Premium Body Wash").first
    # The retailer is blocked. Both surfaces should still have the actual photo.
    photo = card.locator(".art img.ready")
    expect(photo).to_be_visible()
    expect(photo).to_have_attribute("src", "/photos/care-axe-52875cb487.webp")
    expect(card.locator(".art .note")).to_have_count(0)
    snap("photo")
    card.locator(".view").click()
    dialog = page.locator("dialog")
    expect(dialog.locator(".product-view > .art img.ready")).to_have_attribute(
        "src", "/photos/care-axe-52875cb487.webp")
    snap("photo-detail")
    button("Rate").click()
    button("3.5 stars").click()
    page.context.set_offline(True)
    button("Save rating").click()
    err = dialog.locator(".rating [role=alert]")
    expect(err).to_contain_text("Couldn’t save")
    expect(err).to_be_in_viewport()
    expect(button("Save rating")).to_be_in_viewport()
    expect(button("3.5 stars")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".error")).to_have_count(0)
    snap("offline")
    page.context.set_offline(False)
    button("Save rating").click()
    expect(button("Update rating")).to_be_visible()
    expect(err).to_have_count(0)
    button("Close").click()
    page.locator("header .account").click()
    dialog.locator("button.link").filter(has_text="Sign in").click()
    dialog.locator("[name=username]").fill("unknown_test")
    dialog.locator("[name=password]").fill("deliberately-wrong")
    dialog.locator("form button").click()
    err = dialog.locator("form [role=alert]")
    expect(err).to_contain_text("Incorrect email, username or password")
    expect(err).to_be_in_viewport()
    expect(dialog.locator("form button")).to_be_in_viewport()
    snap("password")
    dialog.locator("[name=password]").fill("new-input-value")
    expect(err).to_have_count(0)
    expect(page.locator(".error")).to_have_count(0)
    # A completed submission must never seed the next retake, even when
    # the profile response arrives before the browser finishes navigating.
    button("Close").click()
    card.locator(".view").click()
    dialog.locator(".score-line").first.click()
    step(1)
    button("Next").click()
    step(2)
    button("Next").click()
    step(3)
    for answer in ["Rose & peony", "Vanilla & tonka bean", "Next"]:
        button(answer).click()
    page.context.set_offline(True)
    dialog.locator(".actions .primary").click()
    expect(dialog.locator(".form-error")).to_be_in_viewport()
    step(4)
    page.context.set_offline(False)
    dialog.locator(".actions .primary").click()
    sign_up(page)
    page.locator("header .account").click()
    dialog.locator(".switch-test").filter(has_text="Retake").click()
    step(1)
    expect(dialog.locator("[aria-pressed=true]")).to_have_count(0)
    assert not errors, errors
    page.close()
    print(width, "passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-url", required=True)
    parser.add_argument("--chromium")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if urlsplit(args.test_url).hostname not in ("localhost", "127.0.0.1", "::1"):
        parser.error("Use a local test server with disposable data.")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        check_cutouts(browser, args.test_url)
        for case in [(390, 844), (320, 568), (1280, 840)]:
            check(browser, args.test_url, *case, args.screenshots)
        browser.close()
