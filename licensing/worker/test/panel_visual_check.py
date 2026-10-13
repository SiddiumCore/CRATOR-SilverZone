"""Headless screenshot matrix and accessibility checks using synthetic TEST fixtures only.

Run against the isolated local server used by browser_check.py. No production requests.
The existing browser_check.py separately verifies real Worker APIs and confirmations.
"""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image, ImageDraw
from playwright.sync_api import expect, sync_playwright

NOW = 1_800_000_000
PAID_ID, DEMO_ID = 'k_000000000001', 'k_000000000002'
SETTINGS = dict(downloadUrl='http://localhost:18788/download/', demoScans=10000,
                demoVmScans=1000, demoDays=7, movesPerYear=2)
OVERVIEW = dict(activePaidPcs=128, activeDemos=18,
                demosStarted=dict(day=24, days7=42, days30=156), demoStartsPerDay=300,
                scans=dict(today=2430, days7=14680, days30=64200), activations=dict(days7=17, days30=64))


def key(key_id, school, kind='paid', status='active', origin='admin'):
    return dict(id=key_id, customer_school=school, customer_name='TEST · Asha Rao',
                customer_email='school@example.invalid', customer_phone='+91 90000 00000',
                notes='Synthetic TEST school. Follow up about a second computer.', type=kind,
                status=status, origin=origin, seats=3 if kind == 'paid' else 1, moves_per_year=2,
                moves_reset_at=None, updates_until=NOW + 365 * 86400, valid_until=None,
                allow_offline=1, created_at=NOW - 14 * 86400, demo_started_at=NOW - 2 * 86400,
                demo_days=7, demo_scans_total=10000, demo_scans_used=2740)


KEYS = [key(PAID_ID, 'TEST · Riverdale School'),
        key(DEMO_ID, 'TEST · Green Valley Academy', 'demo', origin='app'),
        key('k_000000000003', 'TEST · Sunrise Public School', status='paused'),
        key('k_000000000004', 'TEST · Hillview School', 'demo', status='revoked')]
AUDIT = [dict(at=NOW - 3600, actor='owner@dev.invalid', action='key.create', target_id=PAID_ID,
              changes_json=json.dumps(dict(type='paid', seats=3, customer=dict(school=KEYS[0]['customer_school'])))),
         dict(at=NOW - 7200, actor='owner@dev.invalid', action='key.patch', target_id=DEMO_ID,
              changes_json=json.dumps(dict(demoDays=7)))]
USAGE = dict(serverTime=NOW, usage=[dict(
    day=(datetime.fromtimestamp(NOW, timezone.utc) - timedelta(days=29-i)).strftime('%Y-%m-%d'),
    sheetsRead=700 + ((i * 347) % 2200), versions={'1.2.3': 8, '1.2.2': 2},
    osVersions={'Windows 11': 9, 'Windows 10': 1},
    features={'evaluations': 7, 'reviewCorrections': 12, 'export.xlsx': 5, 'templatesCreated': 2},
    errors={'READ_FAILED': 1} if i % 9 == 0 else {}) for i in range(30)])


def detail(item):
    seats = [dict(pc_id=f'p_00000000000{i+1}', active=1, last_seen=NOW - 900 * (i+1),
                  last_app_version='1.2.3', last_os_name='Windows', last_os_version='11 Pro',
                  last_os_build='26100', is_vm=0, vm_vendor='', institution=item['customer_school'],
                  terms_version='2026-10-2', privacy_version='2026-10-2', accepted_at=NOW - 3 * 86400)
             for i in range(2 if item['type'] == 'paid' else 1)]
    return dict(key=item, movesLeft=2, seats=seats, acceptances=[], acceptancesNext=None,
                tickets=[dict(id='t_TEST_batch_001', run_id='TEST-run-001', pc_id=seats[0]['pc_id'],
                              created_at=NOW-3600, granted=100, used=94, sealed=True,
                              sealed_at=NOW-3500, digest='TEST-receipt', expires_at=NOW)]
                if item['type'] == 'demo' else [],
                events=[dict(at=NOW-3*86400, pc_id=seat['pc_id'], event='activation') for seat in seats],
                audit=AUDIT)


# Read actual rendered colours, including inherited backgrounds, without an external library.
CONTRAST = """() => {
  const rgb = c => (c.match(/[\\d.]+/g) || []).map(Number);
  const lum = c => c.slice(0,3).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;})
    .reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0);
  const failures=[];
  const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  while(walker.nextNode()) {
    const node=walker.currentNode, el=node.parentElement;
    if(!node.textContent.trim() || !el || el.closest('script,style,[hidden],[inert],button:disabled,option,svg')
       || !el.getClientRects().length) continue;
    const style=getComputedStyle(el);
    if(style.visibility==='hidden') continue;
    let bg=[255,255,255], parent=el;
    while(parent) { const c=rgb(getComputedStyle(parent).backgroundColor);if(c.length===3||c[3]===1){bg=c;break;}parent=parent.parentElement; }
    const a=lum(rgb(style.color)), b=lum(bg), ratio=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
    const size=parseFloat(style.fontSize), bold=parseInt(style.fontWeight)>=700;
    const minimum=size>=24||(size>=18.66&&bold)?3:4.5;
    if(ratio+.01<minimum) failures.push({text:node.textContent.trim().slice(0,80),ratio,minimum});
  }
  return failures;
}"""
OVERLAP = """() => [...document.querySelectorAll('.actions,.filters,.form-grid,.filter-chips,nav,.topbar')].some(group=>{
  const controls=[...group.querySelectorAll('button,input,select,textarea,nav a')]
    .filter(el=>el.getClientRects().length&&!el.closest('[hidden],[inert]'));
  return controls.some((a,i)=>controls.slice(i+1).some(b=>{const x=a.getBoundingClientRect(),y=b.getBoundingClientRect();
    return Math.min(x.right,y.right)-Math.max(x.left,y.left)>2&&Math.min(x.bottom,y.bottom)-Math.max(x.top,y.top)>2;}));
})"""


def main(base, output):
    if urlparse(base).hostname != 'localhost' or urlparse(base).port in (18900, 5757):
        raise ValueError('Use the isolated local TEST server on an allowed port.')
    output.mkdir(parents=True, exist_ok=True)
    checks, shots, errors = [], [], []

    def check(condition, name):
        if not condition:
            raise AssertionError(name)
        checks.append(name)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        context = browser.new_context(extra_http_headers={'X-Dev-Admin': 'owner@dev.invalid', 'X-Test-Now': str(NOW)})
        context.grant_permissions(['clipboard-read', 'clipboard-write'])
        page = context.new_page()
        page.on('pageerror', lambda err: errors.append(str(err)))
        page.on('console', lambda msg: errors.append(msg.text) if msg.type == 'error' else None)
        state = {'view': 'overview'}
        requests = []

        def fixture(route):
            request = route.request
            url = urlparse(request.url)
            area = url.path.removeprefix('/admin/api/')
            query = parse_qs(url.query)
            requests.append((area, query, request.method))
            if area == 'settings':
                data = SETTINGS
            elif area == 'overview':
                data = json.loads(json.dumps(OVERVIEW))
                if state['view'] == 'overview-empty':
                    data.update(activePaidPcs=0, activeDemos=0, demosStarted=dict(day=0, days7=0, days30=0),
                                scans=dict(today=0, days7=0, days30=0), activations=dict(days7=0, days30=0))
                if state['view'] in ('overview-near-limit', 'overview-limit'):
                    data['demosStarted']['day'] = 245 if state['view'] == 'overview-near-limit' else 300
            elif area == 'usage':
                data = USAGE if state['view'] != 'overview-empty' else dict(serverTime=NOW, usage=[])
            elif area == 'keys' and request.method == 'POST':
                options = request.post_data_json
                data = dict(keys=[dict(id=PAID_ID, type=options['type'], key='CRTR-TEST-0000-1111-2222-3333-4444')])
            elif area == 'keys':
                rows = KEYS if state['view'] != 'keys-empty' else []
                for name in ('type', 'status', 'origin'):
                    if name in query:
                        rows = [row for row in rows if row[name] == query[name][0]]
                if query.get('q'):
                    rows = [row for row in rows if query['q'][0].lower() in json.dumps(row).lower()]
                data = dict(keys=rows)
            elif area.startswith('keys/'):
                data = detail(KEYS[1] if DEMO_ID in area else KEYS[0])
            elif area == 'releases':
                data = dict(releases=[dict(version='1.2.3', state='allowed', updated_at=NOW-86400),
                                      dict(version='1.2.1', state='blocked', updated_at=NOW-3*86400)])
            elif area == 'audit':
                data = dict(audit=AUDIT)
            else:
                raise AssertionError('Unexpected fixture API: ' + area)
            route.fulfill(status=201 if request.method == 'POST' else 200,
                          content_type='application/json', body=json.dumps(data))

        page.route('**/admin/api/**', fixture)

        def go(view, route, heading):
            state['view'] = view
            target = base + '/#' + route
            if page.url == target:
                page.reload()
            else:
                page.goto(target)
            expect(page.get_by_role('heading', name=heading, exact=True)).to_be_visible()
            expect(page.locator('#page')).not_to_have_attribute('aria-busy', 'true')
            expect(page.locator('#owner-name')).to_have_text('owner@dev.invalid')
            if view == 'overview-empty':
                expect(page.locator('.metric strong')).to_have_text(['0'] * 3)
                expect(page.locator('.period-table td.num')).to_have_text(['0'] * 6)
                expect(page.locator('svg.chart > text').first).to_have_text('0 scans')
            if view == 'overview-limit':
                expect(page.locator('.warning[role=alert]')).to_contain_text('Free demo limit reached')

        def capture(name, width, theme):
            page.evaluate('window.scrollTo(0,0)')
            # Allow the panel's short colour transitions to settle before reading contrast.
            page.wait_for_timeout(200)
            check(page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'No overflow: {name} {width} {theme}')
            check(not page.evaluate(OVERLAP), f'No overlapping controls: {name} {width} {theme}')
            contrast = page.evaluate(CONTRAST)
            check(not contrast, f'WCAG AA text contrast: {name} {width} {theme}: {contrast}')
            filename = f'{name}-{width}-{theme}.png'
            page.screenshot(path=str(output / filename), full_page=True)
            shots.append(filename)

        views = [('overview', 'overview', 'Overview'), ('overview-empty', 'overview', 'Overview'),
                 ('keys', 'keys', 'Keys'), ('key-paid', 'key/'+PAID_ID, KEYS[0]['customer_school']),
                 ('key-demo', 'key/'+DEMO_ID, KEYS[1]['customer_school']), ('create-form', 'create', 'Create keys'),
                 ('create-result', 'create', 'Create keys'), ('usage', 'usage', 'Usage'),
                 ('releases', 'releases', 'Releases'), ('audit', 'audit', 'Audit log'), ('export', 'export', 'Export'),
                 ('keys-empty', 'keys', 'Keys'), ('overview-near-limit', 'overview', 'Overview'),
                 ('overview-limit', 'overview', 'Overview')]
        for width in (1440, 390):
            page.set_viewport_size(dict(width=width, height=900 if width == 1440 else 844))
            for theme in ('light', 'dark'):
                page.emulate_media(color_scheme=theme)
                for view, route, heading in views:
                    go(view, route, heading)
                    expect(page.locator('html')).to_have_attribute('data-theme', theme)
                    current = 'keys' if route.startswith(('key/', 'create')) else route
                    expect(page.locator(f'nav a[href="#{current}"]')).to_have_attribute('aria-current', 'page')
                    if view == 'create-result':
                        page.locator('#create-form [name=type]').select_option('paid')
                        page.locator('#create-form [name=school]').fill(KEYS[0]['customer_school'])
                        page.locator('#create-form button').click()
                        expect(page.locator('#new-keys')).to_be_visible()
                        expect(page.locator('#new-keys details')).to_have_attribute('open', '')
                    capture(view, width, theme)
                    if view == 'create-form':
                        page.locator('#create-form [name=type]').select_option('paid')
                        capture('create-form-paid', width, theme)
                    if view == 'key-paid':
                        check(page.locator('.danger-actions [data-action]').count() == 3, 'Paid dangerous actions grouped')
                        expect(page.locator('[data-seat=deactivate]').first).to_have_class('danger')
                if width == 390:
                    go('overview', 'overview', 'Overview')
                    expect(page.locator('#sidebar')).to_have_attribute('inert', '')
                    page.locator('#menu-toggle').focus()
                    page.keyboard.press('Enter')
                    expect(page.locator('#menu-toggle')).to_have_attribute('aria-expanded', 'true')
                    check(page.locator('nav a[aria-current=page]').evaluate('el=>el===document.activeElement'), 'Menu opens with keyboard focus')
                    capture('mobile-menu', width, theme)
                    page.keyboard.press('Escape')
                    expect(page.locator('#menu-toggle')).to_be_focused()
                    check(True, 'Escape closes menu and returns focus')

        go('keys', 'keys', 'Keys')
        for label, value in [('Full licences', 'paid'), ('Demos', 'demo')]:
            page.get_by_role('button', name=label, exact=True).click()
            expect(page.locator('#search [name=type]')).to_have_value(value)
            expect(page.locator('[data-filter="'+value+'"]').first).to_have_attribute('aria-pressed', 'true')
            expect(page.locator('#results tbody tr')).to_have_count(2)
            check(True, 'Filter chip uses existing API: '+value)
        page.get_by_role('button', name='App demos', exact=True).click()
        expect(page.locator('#results tbody tr')).to_have_count(1)
        page.locator('#search [name=q]').fill('no matching TEST school')
        page.locator('#search button').click()
        expect(page.locator('.empty-state')).to_be_visible()
        check(True, 'Search and chip filters combine')

        go('overview', 'overview', 'Overview')
        route_before_skip = page.url
        page.locator('.skip').focus()
        page.keyboard.press('Enter')
        expect(page.locator('main')).to_be_focused()
        check(page.url == route_before_skip, 'Skip link moves keyboard focus without changing the route')
        request_count = len(requests)
        page.set_viewport_size(dict(width=1440, height=900))
        page.wait_for_function("() => document.querySelector('svg.chart').viewBox.baseVal.width > 500")
        page.set_viewport_size(dict(width=390, height=844))
        page.wait_for_function("() => document.querySelector('svg.chart').viewBox.baseVal.width < 500")
        check(len(requests) == request_count, 'Chart adapts on resize without API requests')
        page.emulate_media(color_scheme='light')
        expect(page.locator('html')).to_have_attribute('data-theme', 'light')
        page.locator('#theme-toggle').click()
        expect(page.locator('html')).to_have_attribute('data-theme', 'dark')
        page.reload()
        expect(page.locator('html')).to_have_attribute('data-theme', 'dark')
        check(page.evaluate("localStorage.getItem('crator-panel-theme')") == 'dark', 'Theme preference survives reload')
        page.emulate_media(color_scheme='light')
        expect(page.locator('html')).to_have_attribute('data-theme', 'dark')
        check(True, 'Remembered theme overrides system')
        page.locator('#theme-toggle').focus()
        check(page.locator('#theme-toggle').evaluate("el=>getComputedStyle(el).outlineStyle==='solid'"), 'Visible keyboard focus')

        original_school = KEYS[0]['customer_school']
        KEYS[0]['customer_school'] = 'TEST School ' + 'A' * 68
        go('key-paid-long', 'key/'+PAID_ID, KEYS[0]['customer_school'])
        check(page.locator('.topbar').evaluate('el=>el.getBoundingClientRect().height') == 60,
              'Long school name keeps the phone menu aligned')
        capture('key-paid-long', 390, 'dark')
        KEYS[0]['customer_school'] = original_school

        blocked = browser.new_context(extra_http_headers={'X-Dev-Admin': 'owner@dev.invalid'}, color_scheme='dark')
        blocked.add_init_script("Storage.prototype.getItem=Storage.prototype.setItem=()=>{throw new Error('TEST blocked storage')}")
        blocked_page = blocked.new_page()
        blocked_page.on('pageerror', lambda err: errors.append(str(err)))
        blocked_page.goto(base + '/#overview')
        expect(blocked_page.get_by_role('heading', name='Overview', exact=True)).to_be_visible()
        blocked_page.locator('#theme-toggle').click()
        expect(blocked_page.locator('html')).to_have_attribute('data-theme', 'light')
        check(True, 'Blocked storage still allows theme switching')
        blocked.close()
        check(not errors, 'No console, JavaScript or CSP errors: '+str(errors))
        context.close()
        browser.close()

    # Small labelled previews let reviewers inspect every screenshot. Originals retain full resolution.
    for width in (1440, 390):
        for theme in ('light', 'dark'):
            names = [name for name in shots if f'-{width}-{theme}.png' in name]
            cell_w, cell_h = (480, 620) if width == 1440 else (240, 720)
            cols = 3 if width == 1440 else 4
            for start in range(0, len(names), cols*2):
                batch = names[start:start+cols*2]
                sheet = Image.new('RGB', (cell_w*cols, cell_h*((len(batch)+cols-1)//cols)), '#d8e1dc')
                draw = ImageDraw.Draw(sheet)
                for i, name in enumerate(batch):
                    shot = Image.open(output/name).convert('RGB')
                    shot.thumbnail((cell_w-12, cell_h-36))
                    x, y = (i % cols)*cell_w+6, (i//cols)*cell_h
                    draw.text((x,y+6), name, fill='#203b36')
                    sheet.paste(shot, (x,y+28))
                sheet.save(output/f'review-{width}-{theme}-{start//(cols*2)+1}.jpg')
    result = dict(checks=len(checks), check_names=checks, screenshots=shots, console_errors=errors)
    previews = sorted(output.glob('review-*.jpg'))
    gallery = '<!doctype html><html lang="en"><meta charset="utf-8"><title>Admin panel TEST screenshot review</title><h1>Admin panel TEST screenshot review</h1>'
    gallery += '<p>Synthetic TEST data only. All requested pages at 1440 and 390 wide, in light and dark themes.</p>'
    gallery += ''.join(f'<p><a href="{preview.name}">{preview.name}</a></p><img src="{preview.name}" width="960" alt="{preview.stem}">' for preview in previews)
    gallery += '<h2>Full resolution screenshots</h2><ul>' + ''.join(f'<li><a href="{name}">{name}</a></li>' for name in shots) + '</ul></html>'
    (output/'index.html').write_text(gallery, encoding='utf-8')
    (output/'visual-results.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(dict(checks=len(checks), screenshots=len(shots), console_errors=len(errors))))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', default='http://localhost:18792')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    main(args.base.rstrip('/'), args.output)
