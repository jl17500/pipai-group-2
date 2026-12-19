"""Regression test on a disposable local server for the shop and product history."""
import argparse
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def run(browser, base, w, h):
    page = browser.new_page(viewport=dict(width=w, height=h), is_mobile=w<600, has_touch=w<600)
    page.set_default_timeout(8000)
    errors = []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.goto(base, wait_until='domcontentloaded')
    field = page.locator('.explore .search input')
    field.fill('vanilla')
    expect(page.locator('.hero')).to_have_count(0)
    card = page.locator('.card .view').first
    expect(card).to_be_in_viewport()
    card.click()
    product = page.locator('.product-view:visible')
    price = product.locator('.detail-price')
    expect(price).to_be_in_viewport(ratio=1)
    expect(price).to_contain_text('$26')
    price.click()
    expect(product.locator('.stores')).to_be_in_viewport()
    expect(product.locator('.store-line')).to_have_count(2)
    product.locator('.size-pills button').filter(has_text='240 ml').first.click()
    expect(price).to_contain_text('$39')
    expect(product.locator('.report-line')).to_contain_text('View price')
    row = product.locator('.recommendation').first
    row.scroll_into_view_if_needed()
    y = row.bounding_box()['y']
    row.click()
    expect(page.locator('.product-view')).to_have_count(2)
    page.go_back()
    expect(page.locator('.product-view')).to_have_count(1)
    expect(price).to_contain_text('$39')
    assert abs(row.bounding_box()['y']-y)<6
    page.go_back()
    expect(page.locator('dialog')).to_have_count(0)
    expect(field).to_have_value('vanilla')
    page.go_forward()
    expect(product.locator('h2')).to_contain_text('Cheirosa')
    page.locator('dialog button.close').click()
    expect(page.locator('dialog')).to_have_count(0)
    field.fill('wood sage')
    candle = page.locator('.card').filter(has_text='Candle').filter(has_text='Jo Malone').first
    expect(candle).to_be_visible()
    expect(candle.locator('.price-jump')).to_have_count(0)
    candle.locator('.view').click()
    expect(price).to_have_count(0)
    product.get_by_role('button',name='Where to buy').click()
    expect(product.locator('.store-line')).to_have_attribute('href','https://www.amazon.com/dp/B00NX64AF4')
    expect(product.locator('.more-trigger')).to_be_visible()
    product.locator('.more-trigger').click()
    product.locator('.product-options').get_by_text('Report issue').click()
    expect(product.locator('.report-form select')).to_be_focused()
    page.go_back()
    expect(field).to_have_value('wood sage')
    field.fill('')
    expect(page.locator('.hero')).to_be_visible()
    assert not errors, errors
    page.close()
    print(w,'passed',flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test-url', required=True)
    parser.add_argument('--chromium')
    args = parser.parse_args()
    if urlsplit(args.test_url).hostname not in ('127.0.0.1','localhost','::1'):
        parser.error('Use a local test server.')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chromium)
        for w,h in [(390,844),(320,568),(1280,840)]:
            run(browser,args.test_url,w,h)
        browser.close()
