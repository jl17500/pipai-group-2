"""Local browser checks of both scent-first quizzes and the legacy control."""
import argparse
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import expect, sync_playwright


def quiz(browser, url, mode, width, height, folder):
    page = browser.new_page(viewport=dict(width=width,height=height),
                            is_mobile=width<600, has_touch=width<600)
    page.set_default_timeout(8500)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url.rstrip('/')+'/?quiz=1&mode='+mode, wait_until="domcontentloaded")
    d = page.locator("dialog")
    def snap(name):
        if folder:
            folder.mkdir(parents=True, exist_ok=True)
            page.wait_for_timeout(350)
            assert d.evaluate('el=>el.scrollWidth<=el.clientWidth+1')
            page.screenshot(path=folder/f'{width}-{name}.png')
    def forward():
        d.locator('.actions .primary').click()
    expect(d.locator('.progress')).to_be_visible()
    if mode=='classic':
        for i in range(4):
            d.locator('.question').nth(i).locator('button').first.click()
        forward()
    # Three families tie on aggregate ranks.
    orders = [[0,1,2,3],[2,0,1,3],[1,2,0,3]]
    for k, order in enumerate(orders):
        if k == 0:
            snap(mode)
        if mode=='pairs':
            names = [['Clean linen','Fresh flowers','Leather','Coconut'],
                     ['Air after rain','Spring garden','Wood fire','Bakery'],
                     ['Lemon & bergamot','Rose & peony','Cedar & sandalwood','Vanilla & tonka bean']][k]
            buttons = d.locator('.pair-options button')
            for _ in range(5):
                if not buttons.count():
                    break
                texts = [s.strip() for s in buttons.all_inner_texts()]
                best = min(texts, key=lambda t:order.index(names.index(t)))
                d.get_by_role('button',name=best,exact=True).click()
            expect(d.locator('.pair-results li')).to_have_text([names[i] for i in order])
        else:
            for index in order[:3]:
                d.locator('.rank-option').nth(index).click()
        forward()
    if mode!='classic':
        expect(d.locator('.quiz-prefs')).to_be_visible()
        if mode=='rank':
            expect(d.locator(".quiz-prefs .question:first-of-type .chip")).to_have_count(3)
            d.locator(".quiz-prefs .question:first-of-type .chip").nth(1).click()
            scope = d.locator('.scope-label select')
            scope.select_option('shampoo')
            d.locator('.skip-notes button').first.click()
            snap('preferences')
            d.locator('.quiz-strength summary').click()
            d.locator('.quiz-strength button').first.click()
            page.go_back()
            expect(d.locator('.rank-option.ranked')).to_have_count(3)
            forward()
            expect(scope).to_have_value('shampoo')
            expect(d.locator('.skip-notes button').first).to_have_attribute('aria-pressed','true')
        forward()
    expect(page.locator('.profile-banner')).to_be_visible()
    state=page.request.get(url.rstrip('/')+'/api/profile').json()
    assert len(state['matches'])==5
    if mode!='classic':
        assert state['preferences']['mode']==mode
        if mode=='rank':
            assert state['preferences']['avoid']=={'shampoo':['vanilla']}
            assert state['preferences']['strength']=='subtle'
            assert not set(state['excludedIds']).intersection(p['id'] for p in state['matches'])
    assert not errors,errors
    print(width,mode,'passed',flush=True)
    page.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test-url',required=True)
    parser.add_argument('--screenshots',type=Path)
    parser.add_argument('--chromium')
    args=parser.parse_args()
    if urlsplit(args.test_url).hostname not in ('127.0.0.1','localhost','::1'):
        parser.error('Use a local server with disposable data.')
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium)
        for width,height in [(390,844),(320,568),(1280,840)]:
            for mode in ['rank','pairs','classic']:
                quiz(browser,args.test_url,mode,width,height,args.screenshots)
        browser.close()
