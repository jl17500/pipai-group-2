"""Check every Discover card and variant on a disposable local Scentbook server."""
import argparse
from pathlib import Path
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.catalog.normalize_sizes import normalize


def check_sizes(rows):
    for p in rows:
        for offer in p.get("offers", []):
            label, form = normalize(offer["rawSize"], offer.get("format"))
            assert (offer["size"], offer.get("format")) == (label, form), (p["id"], offer)


# Compare each footer with its own row. The name is intentionally clamped,
# so measure its visible box rather than treating hidden lines as overflow.
MEASURE = """cards => {
  const rowBottom = new Map();
  return cards.map(card => {
    const name = card.querySelector('.identity strong');
    const footer = card.querySelector('.card-footer');
    const box = card.getBoundingClientRect();
    const id = card.dataset.product || name.textContent;
    const issues = [];
    if (!footer || !footer.innerText.trim() || !footer.offsetHeight || getComputedStyle(footer).visibility !== 'visible')
      issues.push('missing footer');
    if (footer) {
      const line = footer.getBoundingClientRect();
      const y = Math.round(box.top);
      if (!rowBottom.has(y)) rowBottom.set(y, line.bottom);
      if (Math.abs(line.bottom - rowBottom.get(y)) > 1 || Math.abs(line.bottom - box.bottom) > 1)
        issues.push('misaligned footer');
    }
    if (name.offsetHeight > 2 * parseFloat(getComputedStyle(name).lineHeight) + 1)
      issues.push('name exceeds two lines');
    for (const el of [card, ...card.querySelectorAll('.view,.identity,small,.descriptor,strong,.card-footer')]) {
      const r = el.getBoundingClientRect();
      if (el.scrollWidth > el.clientWidth + 1 || (el !== name && el.scrollHeight > el.clientHeight + 1)
          || r.left < box.left - 1 || r.right > box.right + 1 || r.bottom > box.bottom + 1)
        issues.push('overflow: ' + (el.className || el.tagName));
    }
    return {id, issues, text: footer?.innerText.trim()};
  });
}"""


def check_cards(page, url, rows):
    products = {p["id"]: p for p in rows}
    assert rows and len(rows) == len(products)
    cards = page.locator(".explore .card")
    seen = set()
    # Bound DOM and image memory while keeping the app's real lazy loading and sorting.
    page.route("**/api/catalog*", lambda route: route.fulfill(json=batch))
    for start in range(0, len(rows), 200):
        batch = rows[start:start + 200]
        page.goto(url, wait_until="domcontentloaded")
        expect(cards.first).to_be_visible()
        page.evaluate("() => document.fonts.ready")
        while (count := cards.count()) < len(batch):
            page.locator(".next-batch").evaluate("el => el.scrollIntoView()")
            cards.nth(count).wait_for(state="attached")
        for result in cards.evaluate_all(MEASURE):
            pid = result["id"]
            assert not result["issues"], (pid, result["issues"])
            assert pid not in seen, pid
            seen.add(pid)
            p = products[pid]
            text = result["text"]
            if p.get("offers"):
                labels = set()
                for offer in p["offers"]:
                    size = offer["size"]
                    stores = {o["store"] for o in p["offers"] if o["size"] == size}
                    labels.add(f"{len(stores)} stores" if len(stores) > 1 and not offer.get("format") else size)
                suffix = text.partition("·")[2].strip()
                assert text.startswith("$") and suffix in labels, (pid, text, labels)
            elif p.get("average") and p.get("reviewCount"):
                assert text == f"{p['average']:.1f} ★ ({p['reviewCount']:,})", (pid, text)
            else:
                assert text == "See where to buy", (pid, text)
    assert seen == set(products), seen.symmetric_difference(products)
    page.unroute("**/api/catalog*")


def check_gallery_and_log(page, url, width):
    page.goto(url + "/?product=care-4969962537004", wait_until="domcontentloaded")
    gallery = page.locator("dialog .note-gallery")
    expect(gallery).to_be_visible()
    expect(gallery).to_have_accessible_name("Scent notes")
    expect(gallery).to_have_attribute("tabindex", "0")
    for _ in range(20):
        page.keyboard.press("Tab")
        if gallery.evaluate("el => el === document.activeElement"):
            break
    expect(gallery).to_be_focused()
    assert gallery.evaluate("el => getComputedStyle(el).outlineStyle !== 'none'")
    for _ in range(3):
        page.keyboard.press("ArrowRight")
    expect(gallery).not_to_have_js_property("scrollLeft", 0)
    page.keyboard.press("Escape")
    page.locator("button.log:visible").first.click()
    rows = page.locator(".log-results .row")
    expect(rows.first).to_contain_text("Fiji")
    expect(rows.first.locator("img.ready")).to_have_attribute("src", "/photos/old-spice-236.webp")
    expect(rows.nth(1)).to_contain_text("Tide")
    expect(rows.nth(2).locator("img.ready")).to_have_attribute("src", "/care/B0C6H24TP3.webp")
    # Count completed transfers for this navigation, excluding cancelled preloads.
    requests = page.evaluate("""performance.getEntriesByType('resource')
        .filter(entry => entry.transferSize > 0).map(entry => new URL(entry.name).pathname)""")
    assert requests.count("/api/catalog") == 1
    banners = [path for path in requests if path in ("/discover.webp", "/discover-mobile.webp")]
    assert banners == ["/discover-mobile.webp" if width <= 560 else "/discover.webp"], banners
    page.locator(".log-picker input").fill("Mama Bee Belly Butter")
    expect(rows.first.locator("img.ready")).to_have_attribute("src", "/care/B000Y16BEE.webp")
    rows.first.click()
    page.locator(".log-summary").click()
    short = page.locator("dialog .note-gallery")
    expect(short).to_be_visible()
    assert short.evaluate("el => el.scrollWidth <= el.clientWidth && !el.hasAttribute('tabindex')")


def check_edges(page, url):
    page.goto(url, wait_until="domcontentloaded")

    def card(pid):
        return page.locator(f'.card[data-product="{pid}"]')

    detail = page.locator(".product-view:visible")
    jar = card("care-538465337388").locator(".art img.ready")
    expect(jar).to_be_visible()
    assert jar.evaluate("""img => {
      const frame = img.parentElement.getBoundingClientRect(), rect = img.getBoundingClientRect();
      return getComputedStyle(img).objectFit === 'contain' && rect.left >= frame.left && rect.right <= frame.right;
    }""")
    card("care-tide-original").locator(".card-review").click()
    expect(detail.locator(".review-link")).to_contain_text("4.4 ★ (3,206) · Tide.com")
    page.go_back()
    card("B001DTSDEM").locator(".card-review").click()
    expect(detail.locator(".review-link small")).to_contain_text("Amazon")
    page.go_back()
    card("care-gain-original").get_by_text("See where to buy").click()
    expect(detail.locator(".store-line").first).to_be_visible()
    expect(detail.locator(".review-link")).to_have_count(0)
    page.go_back()
    card("care-6709437694022").locator(".price-jump").click()
    expect(detail.locator(".store-line").first).to_be_visible()
    expect(detail).not_to_contain_text("Standard")
    expect(detail.locator(".size-pills")).to_have_count(0)
    page.go_back()
    page.locator(".explore .search input").fill("amber perfume oil")
    card("care-9843285508").locator(".price-jump").click()
    group = detail.get_by_role("group", name="Choose format")
    for label in ("Roll-On", "Dab-On"):
        group.get_by_text(label, exact=True).click()
        expect(detail.locator(".detail-price")).to_contain_text(label)
    page.go_back()
    page.locator(".explore .search input").fill("Strong Scented Pure Vanilla Soy Candle")
    long_name = card("B01LE9JBDM")
    name = long_name.locator(".identity strong").text_content()
    long_name.locator(".view").click()
    expect(detail.locator(".product-heading h2")).to_have_text(name)
    page.go_back()
    page.locator(".explore .search input").fill("zzzxnomatchxzzz")
    expect(page.get_by_text("No scents found", exact=True)).to_be_visible()
    page.goto(url + "#lists")
    expect(page.get_by_text("Save a scent for later")).to_be_visible()
    for tab, title in (("Tried", "What have you tried?"), ("Favorites", "Find your favorites")):
        page.locator(".tabs button").filter(has_text=tab).click()
        expect(page.get_by_text(title, exact=True)).to_be_visible()
    page.goto(url + "#matches")
    expect(page.locator(".hero button")).to_be_visible()
    page.locator("header .account").click()
    heading = page.locator("dialog.account h2")
    expect(heading).to_have_text("@" + "w" * 32)
    assert heading.evaluate("e => e.scrollWidth <= e.clientWidth")
    assert page.locator("dialog.account").evaluate("e => e.scrollWidth <= e.clientWidth")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-url", required=True)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    base = args.test_url.rstrip("/")
    if urlsplit(base).hostname not in ("localhost", "127.0.0.1", "::1"):
        parser.error("Use a local test server with disposable data.")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        rows = pw.request.new_context().get(base + "/api/catalog?offers=4").json()
        for width, height in ((1280, 840), (390, 844)):
            page = browser.new_page(viewport=dict(width=width, height=height),
                                    is_mobile=width < 600, has_touch=width < 600)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(8000)
            page.route("https://**/*", lambda route: route.abort())
            page.route("**/api/profile", lambda route: route.fulfill(
                json=dict(username="w" * 32, saved=[], ratings=[], sharing=False)))
            check_cards(page, base, rows)
            check_sizes(rows)
            check_edges(page, base)
            check_gallery_and_log(page, base, width)
            assert not errors, errors
            print(width, len(rows), "cards passed", flush=True)
            page.close()
        browser.close()
