"""Local browser checks of both scent-first quizzes and the legacy control."""
import argparse
from check_signup import sign_up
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
            if d.count():
                assert d.evaluate('el=>el.scrollWidth<=el.clientWidth+1')
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            page.screenshot(path=folder/f'{width}-{name}.png')
    def forward():
        d.locator('.actions .primary').click()
    def step(n):
        total = 4 if mode == 'classic' else 6
        expect(d.locator('.progress')).to_have_text(f"Step {n} of {total}")
        assert d.evaluate('el=>el.scrollWidth <= el.clientWidth + 1')
    step(1)
    if mode=='classic':
        for i in range(4):
            d.locator('.question').nth(i).locator('button').first.click()
        forward()
    # Three families tie on aggregate ranks.
    orders = [[0,1,2,3],[2,0,1,3],[1,2,0,3]]
    for k, order in enumerate(orders):
        step(k + (2 if mode == 'classic' else 1))
        if k == 0:
            snap(mode)
        if k == 2 and mode == 'rank':
            snap('notes')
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
        step(4)
        expect(d.locator('.quiz-prefs')).to_be_visible()
        expect(d.get_by_role('radio', name='All styles')).to_be_checked()
        unisex = d.get_by_role('checkbox', name='Include unisex perfumes')
        expect(unisex).to_have_count(0)
        if mode=='rank':
            d.get_by_role('radio', name='Masculine').check()
            expect(unisex).to_be_checked()
            unisex.uncheck()
            expect(d.locator('.skip-notes,.quiz-strength')).to_have_count(0)
            families = d.locator('.family-tie button')
            expect(families).to_have_count(3)
            families.nth(1).click()
            snap('style')
            page.go_back()
            step(3)
            expect(d.locator('.rank-option.ranked')).to_have_count(3)
            forward()
            step(4)
            expect(unisex).not_to_be_checked()
            expect(families.nth(1)).to_have_attribute('aria-pressed','true')
            forward()
            step(5)
            scope = d.locator('.scope-label select')
            scope.select_option('shampoo')
            d.locator('.skip-notes button').first.click()
            subtle = d.get_by_role('button', name='Subtle', exact=True)
            subtle.click()
            snap('preferences')
            forward()
            step(6)
            expect(d.get_by_role('button', name='Reveal my matches')).to_be_visible()
            expect(d.locator('.profile-options')).to_have_count(2)
            gender = d.get_by_role('button', name='Woman', exact=True)
            age = d.get_by_role('button', name='21-24')
            gender.click()
            age.click()
            snap('about')
            page.go_back()
            step(5)
            expect(scope).to_have_value('shampoo')
            expect(d.locator('.skip-notes button').first).to_have_attribute('aria-pressed','true')
            expect(subtle).to_have_attribute('aria-pressed','true')
            forward()
            step(6)
            expect(gender).to_have_attribute('aria-pressed', 'true')
            expect(age).to_have_attribute('aria-pressed', 'true')
            age.click()
            expect(age).to_have_attribute('aria-pressed', 'false')
            with page.expect_request("**/api/matches") as request:
                forward()
            assert request.value.post_data_json['answers']['demographics'] == {'gender': 'Woman'}
        else:
            forward()
            step(5)
            forward()
            step(6)
            with page.expect_request("**/api/matches") as request:
                forward()
            assert 'demographics' not in request.value.post_data_json['answers']
    expect(d.locator('.locked-preview img')).to_have_count(3)
    options = d.get_by_role('group', name='Suggested usernames').get_by_role('button')
    expect(options).to_have_count(3)
    email = d.locator('[name=email]')
    handle = d.locator('[name=username]')
    email.fill('avery.chen+test@example.invalid')
    expect(handle).to_have_value('')
    expect(options.first).to_have_text('@averychen')
    assert len(set(options.all_inner_texts())) == 3
    assert d.evaluate('el=>el.scrollWidth <= el.clientWidth + 1')
    for choice in options.all():
        name = choice.inner_text()[1:]
        choice.click()
        expect(handle).to_have_value(name)
        expect(choice).to_have_attribute('aria-pressed', 'true')
    handle.fill('picked_my_own')
    email.fill('new@example.invalid')
    expect(handle).to_have_value('picked_my_own')
    sign_up(page)
    state=page.request.get(url.rstrip('/')+'/api/profile').json()
    assert len(state['matches'])==5
    if mode!='classic':
        assert state['preferences']['mode']==mode
        if mode=='rank':
            assert state['preferences']['perfumeStyle']=='masculine-only'
            snap('matches')
            page.get_by_role('button', name='Perfumes · Masculine only').click()
            d.get_by_role('radio', name='Unisex only').check()
            expect(unisex).to_have_count(0)
            snap('edit-style')
            d.get_by_role('button', name='Save style').click()
            expect(d).to_have_count(0)
            page.reload()
            expect(page.get_by_role('button', name='Perfumes · Unisex only')).to_be_visible()
            state=page.request.get(url.rstrip('/')+'/api/profile').json()
            assert state['preferences']['perfumeStyle']=='unisex'
            assert state['preferences']['avoid']=={'shampoo':['vanilla']}
            assert state['preferences']['strength']=='subtle'
            assert state['preferences']['lean']=='floral'
            assert not set(state['excludedIds']).intersection(p['id'] for p in state['matches'])
            page.locator('header .account').click()
            d.get_by_role('button', name='Retake scent quiz').click()
            for _ in range(3):
                for index in [0,1,2]:
                    d.locator('.rank-option').nth(index).click()
                forward()
            expect(d.get_by_role('radio', name='Unisex only')).to_be_checked()
            step(4)
            expect(d.locator('.family-tie')).to_have_count(0)
            forward()
            step(5)
            expect(d.locator('.skip-notes')).to_be_visible()
            forward()
            step(6)
            expect(d.locator('.profile-options [aria-pressed=true]')).to_have_count(0)
            age.click()
            d.get_by_role('button', name='Back').click()
            step(5)
            with page.expect_request("**/api/matches") as request:
                d.get_by_role('button', name='Finish now').click()
            assert 'demographics' not in request.value.post_data_json['answers']
            expect(d).to_have_count(0)
            expect(page.get_by_role('button', name='Perfumes · Unisex only')).to_be_visible()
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
