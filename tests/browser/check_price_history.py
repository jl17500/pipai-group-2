"""Regression tests on an isolated local Scentbook server. Extra observations are test-only."""
import argparse
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, expect


def run(browser, base, width, height, mode, output):
    page = browser.new_page(viewport=dict(width=width, height=height), is_mobile=width<600, has_touch=width<600)
    page.set_default_timeout(9000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    pid = {"triple":"B00APOPOKC", "equal":"care-4439539646534", "one":"care-tide-original"}.get(mode, "B0C4CG4NCZ")
    if mode == "fixture":
        def fixture(route):
            response = route.fetch()
            data = response.json()
            product = next(row for row in data if row["id"] == pid)
            for offer in product["offers"]:
                if offer["size"] == "100 ml":
                    prices = ([295, 270, 270, 262, 274, 253, 252, 265, 243, 246, 249] if offer["price"] < 300
                              else [330, 330, 330, 305, 315, 290, 306, 330, 330, 310, 330])
                    offer["history"] = [[f"2026-11-{d:02d}", p] for d,p in zip(range(3,25,2), prices)]
            route.fulfill(response=response, json=data)
        page.route("**/api/catalog*", fixture)
    page.goto(base + "/?product=" + pid + "&view=shop", wait_until="domcontentloaded")
    loc = page.locator
    loc(".store-line").first.wait_for()
    if mode == "one":
        expect(loc(".trend")).to_have_count(0)
        page.close()
        return
    loc(".trend summary").click()
    expect(loc(".chart")).to_be_visible()
    page.wait_for_timeout(350)
    if output:
        page.screenshot(path=output/f"{mode}-{width}.png")
    assert loc("dialog").evaluate("el=>el.scrollWidth<=el.clientWidth")
    if mode=="equal":
        expect(loc(".chart-label")).to_contain_text("All 3 stores")
        expect(loc(".chart-plot polyline")).to_have_count(1)
    else:
        expected=3 if mode=="triple" else 2
        expect(loc(".chart-plot polyline")).to_have_count(expected)
        expect(loc(".store-key button")).to_have_count(expected)
        if mode=="standard":
            expect(loc(".price-context")).to_contain_text("$100.01 less")
            expect(loc(".chart-amount strong")).to_have_text("$229.99")
        if mode=="fixture":
            expect(loc(".chart-amount")).to_contain_text("Down $65.01")
        loc(".store-key button").last.click()
        expect(loc(".chart-plot polyline")).to_have_count(1)
        expect(loc(".chart-amount strong")).to_have_text("$330")
        loc(".store-key button").last.click()
        expect(loc(".chart-plot polyline")).to_have_count(expected)
    loc(".date-stepper button").first.click()
    expect(loc(".date-stepper time")).not_to_have_text("Dec 13")
    loc(".chart input").press("End")
    expect(loc(".date-stepper time")).to_have_text("Dec 13")
    if width < 600:
        box=loc(".chart-plot").bounding_box()
        page.touchscreen.tap(box["x"]+1, box["y"]+30)
        expect(loc(".date-stepper time")).not_to_have_text("Dec 13")
    for days in ["7D","30D","90D","All"]:
        button=loc(".price-windows button").filter(has_text=days)
        button.click()
        expect(button).to_have_attribute("aria-pressed","true")
        if days=="7D" and mode=="fixture":
            expect(loc(".chart-plot")).to_have_count(0)
    if mode=="standard":
        loc(".size-pills button").filter(has_text="50 ml").first.click()
        expect(loc(".chart-label")).to_contain_text("50 ml")
        expect(loc(".chart-amount strong")).to_have_text("$235")
    assert not errors, errors
    print(mode, width, 'passed', flush=True)
    page.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-url", required=True)
    parser.add_argument("--screens", type=Path)
    parser.add_argument("--chromium")
    args=parser.parse_args()
    if urlparse(args.test_url).hostname not in ("127.0.0.1","localhost","::1"):
        parser.error("Use a disposable local test server.")
    if args.screens:
        args.screens.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium)
        for case in [(390,844,"standard"),(320,568,"triple"),(390,844,"equal"),(390,844,"fixture"),
                     (1180,721,"standard"),(390,844,"one")]:
            run(browser, args.test_url.rstrip("/"), *case, args.screens)
        browser.close()
