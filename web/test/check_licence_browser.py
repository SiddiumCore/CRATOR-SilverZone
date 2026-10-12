"""Headless smoke check of the built UI against local API responses only."""
import json
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
from licence_helpers import key

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

server = ThreadingHTTPServer(('127.0.0.1', 18156), partial(QuietHandler, directory=str(ROOT / 'web/dist')))
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
status = dict(state='unlicensed', reason=None, enforced=True, type=None, licensee=None, keyHint=None,
    seats=None, pcsUsed=None, movesLeft=None, offline=False, leaseExpires=None, renewDue=None,
    validUntil=None, updatesUntil=None, demo=None, features={}, installId='TEST-install',
    checkedAt=1800000000, siteBase=None, termsRequired=False, institution='')
calls = []
refusal = ['demo_busy']
activation_refusal = [None]

def respond(route):
    path = route.request.url.split('18157', 1)[1].split('?', 1)[0]
    if path == '/api/licence':
        route.fulfill(json=status)
    elif path == '/api/licence/demo/start':
        calls.append(route.request.post_data_json)
        if refusal[0]:
            route.fulfill(status=503, json={'code': refusal[0], 'message': 'TEST server wording'})
        else:
            status.update(state='demo', type='demo', demo=dict(endsAt=1800604800, scansLeft=10000, vm=False))
            route.fulfill(json=status)
    elif path == '/health':
        route.fulfill(json={'ok': True})
    elif path == '/api/licence/activate':
        body = route.request.post_data_json
        calls.append(body)
        if activation_refusal[0]:
            route.fulfill(status=429, json={'code': activation_refusal[0], 'message': 'TEST key rate-limit wording'})
        else:
            status.update(state='licensed', type='paid', demo=None)
            route.fulfill(json=status)
    else:
        route.fulfill(status=404, json={'detail': 'TEST unavailable'})

def local_only(route):
    url = route.request.url
    if url.startswith('http://127.0.0.1:18157/'):
        respond(route)
    elif url.startswith('http://127.0.0.1:18156/'):
        route.continue_()
    else:
        route.abort()
        raise AssertionError('Unexpected non-local request: ' + url)


def check_order(locators):
    positions = [node.evaluate('el => [...document.querySelectorAll("*")].indexOf(el)') for node in locators]
    assert positions == sorted(set(positions)), positions


def check_fit(page, dialog):
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert dialog.evaluate('el => el.scrollWidth <= el.clientWidth')
    assert dialog.locator('.dialog-body').evaluate('el => el.scrollWidth <= el.clientWidth')
    for node in dialog.locator('input, button, .field-error').all():
        rect = node.bounding_box()
        assert rect and rect['x'] >= 0 and rect['x'] + rect['width'] <= page.viewport_size['width'], rect


try:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for width, height in [(1280, 900), (390, 844)]:
            status.update(state='unlicensed', type=None, demo=None, validUntil=None, offline=False, renewDue=None)
            refusal[0] = 'demo_busy'
            activation_refusal[0] = None
            context = browser.new_context(viewport={'width': width, 'height': height})
            context.route('**/*', local_only)
            page = context.new_page()
            page.goto('http://127.0.0.1:18156/?agent=18157#settings')
            dialog = page.get_by_role('dialog', name='Start using CRATOR')
            expect(dialog).to_be_visible()
            school = dialog.get_by_label('School or institution name')
            expect(school).to_be_focused()
            checkbox = dialog.locator('input[type=checkbox]')
            demo = dialog.get_by_role('button', name='Start free demo', exact=True)
            demo_group = demo.locator('xpath=..')
            demo_error = demo_group.locator('.field-error[role=alert]')
            caption = demo_group.locator('p').first
            stats = demo_group.locator('p').last
            key_input = dialog.get_by_label('Licence or demo key')
            key_field = key_input.locator('xpath=..')
            key_error = key_field.locator('.field-error')
            activate = dialog.get_by_role('button', name='Activate', exact=True)
            offline = dialog.get_by_role('button', name='No internet on this PC?')
            look = dialog.get_by_role('button', name='Look around first')
            hint = dialog.get_by_text('Enter your school name and agree to the Terms and Privacy policy to continue.')
            divider = dialog.get_by_role('separator')
            heading = dialog.get_by_role('heading', name='Have a licence key?')
            privacy = dialog.get_by_text('Your scanned sheets and results never leave this PC.', exact=True)
            check_order([school, checkbox, hint, demo, caption, stats, divider, heading, key_input, activate, offline, look, privacy])
            assert divider.evaluate('el => el.offsetHeight > 0 && getComputedStyle(el).backgroundColor !== "rgba(0, 0, 0, 0)"')
            assert demo.evaluate('el => Math.abs(el.getBoundingClientRect().width - el.parentElement.getBoundingClientRect().width) < 1')
            check_fit(page, dialog)
            expect(demo).to_be_disabled()
            expect(activate).to_be_disabled()
            school.fill('TEST School')
            expect(demo).to_be_disabled()
            checkbox.check()
            expect(hint).to_have_count(0)
            expect(demo).to_be_enabled()
            expect(activate).to_be_disabled()
            for code, wording in [
                ('demo_busy', 'Free demos are busy right now.'),
                ('demo_used_on_pc', 'This PC has already used its free demo.'),
                ('rate_limited', 'Too many demos were started from this network today.'),
                ('not_connected', 'This copy of CRATOR is not connected to a licence server yet.'),
                ('offline', 'No internet'),
            ]:
                refusal[0] = code
                demo.click()
                expect(demo_error).to_contain_text(wording)
                expect(key_error).to_have_count(0)
                expect(demo).to_be_enabled()
                check_order([demo, caption, demo_error, stats, divider, heading, key_input, activate])
                check_fit(page, dialog)
            assert set(calls[-1]) == {'terms'}
            assert calls[-1]['terms']['institution'] == 'TEST School'
            assert calls[-1]['terms']['version'] and calls[-1]['terms']['privacyVersion']
            key_input.fill('CRTR-0')
            activate.click()
            expect(key_error).to_contain_text('This key has a typo')
            expect(demo_error).to_contain_text('No internet')
            assert key_error.evaluate('el => getComputedStyle(el).color') == demo_error.evaluate('el => getComputedStyle(el).color')
            key_input.fill('CRTR-' + key())
            expect(key_error).to_have_count(0)
            activation_refusal[0] = 'rate_limited'
            activate.click()
            expect(key_error).to_have_text('TEST key rate-limit wording')
            expect(demo_error).not_to_contain_text('TEST key rate-limit wording')
            expect(key_error).not_to_contain_text('Too many demos')
            expect(activate).to_be_enabled()
            refusal[0] = 'rate_limited'
            demo.click()
            expect(demo_error).to_contain_text('Too many demos were started from this network today.')
            expect(key_error).to_have_text('TEST key rate-limit wording')
            expect(demo).to_be_enabled()
            check_fit(page, dialog)
            school.focus()
            for control in [checkbox, dialog.get_by_role('button', name='Terms of use', exact=True),
                dialog.get_by_role('button', name='Privacy policy', exact=True), demo,
                dialog.get_by_role('button', name='Prefer a trial without them? Contact us'), key_input,
                activate, offline, look]:
                page.keyboard.press('Tab')
                expect(control).to_be_focused()
            refusal[0] = None
            demo.click()
            expect(dialog).not_to_be_visible()
            expect(page.get_by_text('Your free demo has started', exact=True)).to_be_visible()
            status.update(state='unlicensed', type=None, demo=None, validUntil=None, offline=False, renewDue=None)
            activation_refusal[0] = None
            page.reload()
            expect(dialog).to_be_visible()
            expect(school).to_be_focused()
            school.fill('TEST School')
            checkbox.check()
            key_input.fill('CRTR-' + key())
            expect(dialog.get_by_role('button', name='Move here', exact=True)).to_have_count(0)
            for code in ['no_seats', 'release_first']:
                activation_refusal[0] = code
                activate.click()
                expect(key_error).to_have_text('This licence is active on another PC. On that PC, open Settings \u2192 Licence \u2192 Move this licence to another PC, then activate here. If that PC no longer works, contact us.')
                expect(demo_error).to_have_count(0)
                expect(dialog.get_by_role('button', name='Move here', exact=True)).to_have_count(0)
                check_order([heading, key_input, key_error, activate, offline, look, privacy])
                check_fit(page, dialog)
            activation_refusal[0] = None
            activate.click()
            expect(dialog).not_to_be_visible()
            assert 'move' not in calls[-1] and calls[-1]['terms']['institution'] == 'TEST School'
            expect(page.get_by_text('CRATOR is activated', exact=True)).to_be_visible()
            far = 1800000000 + 36500 * 86400
            for offline_file in [False, True]:
                status.update(state='licensed', type='paid', offline=offline_file, leaseExpires=far,
                    validUntil=None, renewDue=1, checkedAt=1800000000, keyHint=key()[-5:])
                page.reload()
                label = page.locator('#licence-settings dt', has_text='Works without internet')
                value = label.locator('xpath=following-sibling::dd[1]')
                expect(value).to_have_text('Always')
                expect(page.get_by_text('Connect to the internet for a minute so CRATOR can renew its licence')).to_have_count(0)
                status['validUntil'] = far
                page.reload()
                expected = page.evaluate('(seconds) => new Intl.DateTimeFormat(undefined, {dateStyle: "medium", timeStyle: "short"}).format(new Date(seconds * 1000))', far)
                expect(value).to_have_text(expected)
                year = page.evaluate('(seconds) => new Date(seconds * 1000).getUTCFullYear()', far)
                assert year > 2106 and str(year) in value.inner_text()
            context.close()
        browser.close()
    print('Built licence UI: 2 viewports passed (1280x900, 390x844); grouping, focus order, separate styled demo/key errors, demo-only rate-limit wording, width fit, terms, success, release guidance, no remote move, lifetime settings and dates beyond 2^32 seconds.')
finally:
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)
