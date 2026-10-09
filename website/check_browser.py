"""Offline Playwright checks against the local preview and local licence Worker."""
import argparse
import base64
import json
from pathlib import Path
import subprocess
import uuid
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
SITE = "http://localhost:18788"
API = "http://localhost:18790"
PAGES = ["", "features/", "how-it-works/", "download/", "demo/", "activate/",
         "privacy/", "terms/", "refund/", "contact/", "about/", "pricing/", "open-source/", "missing-page"]


def encode(value):
    return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")


def contrast(first, second):
    def luminance(rgb):
        channels = [n / 255 for n in rgb]
        linear = [n / 12.92 if n <= 0.04045 else ((n + 0.055) / 1.055) ** 2.4 for n in channels]
        return sum(n * weight for n, weight in zip(linear, (0.2126, 0.7152, 0.0722)))
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def main():
    global SITE, API
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--site", default=SITE)
    parser.add_argument("--api", default=API)
    args = parser.parse_args()
    SITE, API = args.site, args.api
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    results = {"screenshots": [], "layouts": [], "forms": [], "contrast": [], "security": [],
               "javascriptErrors": [], "consoleErrors": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for width, height in [(390, 844), (768, 1024), (1440, 900)]:
            for theme in ["light", "dark"]:
                context = browser.new_context(viewport={"width": width, "height": height}, color_scheme=theme, device_scale_factor=1)
                context.route("**/*", lambda route: route.continue_() if route.request.url.startswith((SITE, API)) else route.abort())
                page = context.new_page()
                page.on("pageerror", lambda error: results["javascriptErrors"].append(str(error)))
                page.on("console", lambda message: results["consoleErrors"].append(message.text) if message.type == "error" else None)
                for route in PAGES:
                    response = page.goto(SITE + "/" + route, wait_until="networkidle")
                    expect(page.locator("h1")).to_have_count(1)
                    levels = page.locator('h1,h2,h3,h4,h5,h6').evaluate_all('(els) => els.map(el => Number(el.tagName[1]))')
                    assert levels[0] == 1 and all(b <= a + 1 for a, b in zip(levels, levels[1:])), (route, levels)
                    assert page.locator('img:not([alt]), input:not([id]), textarea:not([id])').count() == 0
                    assert page.locator('input:not([type="hidden"]),textarea').evaluate_all(
                        '(els) => els.every(el => document.querySelector(`label[for="${el.id}"]`))')
                    page.evaluate("""async () => { for (const img of document.images) {
                      img.loading = 'eager'; await img.decode().catch(() => {});
                    }}""")
                    name = route.strip("/") or "home"
                    name = "404" if name == "missing-page" else name
                    checks = page.evaluate("""() => {
                      const links = [...document.querySelectorAll('header nav a')];
                      const rects = links.map(el => el.getBoundingClientRect());
                      const overlap = rects.some((a,i) => rects.some((b,j) => j>i &&
                        Math.min(a.right,b.right)>Math.max(a.left,b.left)+1 &&
                        Math.min(a.bottom,b.bottom)>Math.max(a.top,b.top)+1));
                      const failedImages = [...document.images].filter(i=>!i.complete||!i.naturalWidth).length;
                      return {width:innerWidth, scrollWidth:document.documentElement.scrollWidth,
                        overlap, failedImages, cookies:document.cookie, localStorage:localStorage.length,
                        sessionStorage:sessionStorage.length};
                    }""")
                    assert checks["scrollWidth"] <= width, (name, theme, checks)
                    assert not checks["overlap"] and checks["failedImages"] == 0, (name,checks)
                    assert checks["cookies"] == "" and checks["localStorage"] == checks["sessionStorage"] == 0
                    if name == 'demo' and width == 390:
                        pairs = page.evaluate("""() => {
                          const rgb = color => color.match(/[\d.]+/g).slice(0,3).map(Number);
                          const vars = getComputedStyle(document.documentElement);
                          const color = name => {const el=document.createElement('span');el.style.color=vars.getPropertyValue(name);
                            document.body.append(el); const value=rgb(getComputedStyle(el).color); el.remove(); return value;};
                          return [['body','--ink','--bg',4.5],['muted','--muted','--bg',4.5],
                            ['link','--accent-text','--surface',4.5],['button','--on-accent','--accent',4.5],
                            ['placeholder','--warning','--warning-bg',4.5],['input border','--control-border','--surface',3],
                            ['focus','--focus','--bg',3],['paper ink','--ink','--bg',4.5],
                            ['card ink','--ink','--surface',4.5],['soft copy','--muted','--soft',4.5],
                            ['correct','--correct','--soft',4.5],['wrong','--wrong','--surface',4.5],
                            ['doubtful','--amber','--warning-bg',4.5],['highlighter','--ink','--yellow',4.5],
                            ['white-card link','--accent-text','--surface',4.5]]
                            .map(([label,fg,bg,min])=>({label,fg:color(fg),bg:color(bg),min}));
                        }""")
                        for pair in pairs:
                            ratio = contrast(pair['fg'], pair['bg'])
                            assert ratio >= pair['min'], (theme, pair, ratio)
                            results['contrast'].append({'theme':theme,**pair,'ratio':round(ratio,3)})
                    page.keyboard.press("Tab")
                    focus = page.evaluate("""() => ({label:document.activeElement.textContent,
                      outline:getComputedStyle(document.activeElement).outlineStyle,
                      width:getComputedStyle(document.activeElement).outlineWidth})""")
                    assert "Skip to content" in focus["label"] and focus["outline"] == "solid" and focus["width"] == "3px", focus
                    page.keyboard.press("Enter")
                    assert page.evaluate("document.activeElement.id") == "main"
                    page.evaluate("document.activeElement.blur(); window.scrollTo(0,0)")
                    filename = f"{name}-{width}-{theme}.png"
                    page.screenshot(path=str(out / filename), full_page=True)
                    # Readable contact sheets use the first viewport, while full pages are preserved.
                    page.screenshot(path=str(out / f"viewport-{filename}"), full_page=False)
                    results["screenshots"].append(filename)
                    results["layouts"].append({"page":name,"theme":theme,**checks})
                context.close()
        context = browser.new_context(viewport={"width":360,"height":844})
        page = context.new_page()
        for route in PAGES:
            page.goto(SITE + "/" + route)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), route
        context.close()
        context = browser.new_context(viewport={"width":390,"height":844})
        page = context.new_page()
        page.goto(SITE + '/', wait_until='networkidle')
        menu = page.get_by_role('button', name='Menu', exact=True)
        menu.click()
        expect(menu).to_have_attribute('aria-expanded', 'true')
        page.keyboard.press('Tab')
        assert page.evaluate('document.activeElement.textContent.trim()') == 'Features'
        page.keyboard.press('Escape')
        expect(menu).to_have_attribute('aria-expanded', 'false')
        assert menu.evaluate('(el) => el === document.activeElement')
        menu.click()
        page.get_by_role('navigation', name='Main', exact=True).get_by_role('link', name='Features').click()
        expect(page.locator('h1')).to_contain_text('Everything')
        page.goto(SITE + '/', wait_until='networkidle')
        faq = page.locator('.faq-item').first
        faq.locator('summary').focus()
        page.keyboard.press('Enter')
        expect(faq.locator('summary')).to_have_attribute('aria-expanded', 'true')
        expect(faq.locator('p')).to_be_visible()
        page.keyboard.press('Enter')
        expect(faq.locator('summary')).to_have_attribute('aria-expanded', 'false')
        page.goto(SITE + '/open-source/', wait_until='networkidle')
        licence_requests = []
        licence_urls = page.locator('[data-licence]').evaluate_all(
            '(elements) => elements.map(el => new URL(el.dataset.licence, location.href).href)')
        page.on('request', lambda req: licence_requests.append(req.url) if req.url in licence_urls else None)
        assert not licence_requests
        licence = page.locator('[data-licence]').first
        licence.locator('summary').click()
        expect(licence.locator('[data-licence-text]')).not_to_be_empty()
        assert len(licence_requests) == 1
        licence.locator('summary').click()
        licence.locator('summary').click()
        assert len(licence_requests) == 1
        results['forms'].append('mobile menu keyboard/Escape/link, native FAQ keyboard, one lazy licence fetch with cached reopen')
        context.close()
        context = browser.new_context(java_script_enabled=False, viewport={"width":390,"height":844})
        page = context.new_page()
        for route in PAGES:
            page.goto(SITE + "/" + route)
            expect(page.locator("h1")).to_be_visible()
            assert page.locator('nav[aria-label="Main"] a').count() == 5
            expect(page.get_by_role('navigation', name='Main', exact=True).get_by_role('link', name='Features')).to_be_visible()
        context.close()
        context = browser.new_context(accept_downloads=True)
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith((SITE, API)) else route.abort())
        page = context.new_page()
        def fill_demo(honeypot=""):
            page.goto(SITE + "/demo/")
            for name, value in {"name":"TEST Staff", "school":"TEST School", "email":"test@example.invalid",
                                "phone":"+91 00000 00000", "students":"300", "message":"Synthetic browser check"}.items():
                page.locator(f'[name="{name}"]').fill(value)
            page.locator('[name="website"]').evaluate("(el,value) => el.value=value",honeypot)
        admin_headers = {"X-Dev-Admin":"owner@dev.invalid"}
        def enquiries():
            response = context.request.get(API+"/admin/api/demo-requests",headers=admin_headers)
            assert response.ok, response.text()
            return response.json()
        before = enquiries()
        fill_demo()
        assert page.locator('#demo-form').get_attribute('autocomplete') == 'off'
        assert page.locator('[data-status]').evaluate('(el) => getComputedStyle(el).display') != 'none'
        assert 'status' in page.locator('[data-status]').aria_snapshot()
        page.locator('[name="name"]').focus()
        for expected in ['school','email','phone','students','message']:
            page.keyboard.press('Tab')
            assert page.evaluate('document.activeElement.id') == expected
        page.keyboard.press('Tab')
        assert page.get_by_role('link',name='Read the privacy policy.').evaluate('(el) => el === document.activeElement')
        page.keyboard.press('Tab')
        assert page.get_by_role('button',name='Send demo request').evaluate('(el) => el === document.activeElement')
        with page.expect_response(API+"/v1/demo-request") as response:
            page.get_by_role("button",name="Send demo request").click()
        assert response.value.status == 200
        expect(page.locator('[data-status]')).to_contain_text('has been received')
        after = enquiries()
        assert len(after["requests"]) == len(before["requests"])+1, after
        results["forms"].append("demo: success persisted in local D1")
        fill_demo("spam.example.invalid")
        with page.expect_response(API+"/v1/demo-request") as response:
            page.get_by_role("button",name="Send demo request").click()
        assert response.value.status == 200
        assert len(enquiries()["requests"]) == len(after["requests"])
        results["forms"].append("demo: honeypot got success without creating an enquiry")
        for i in range(4):
            fill_demo()
            with page.expect_response(API+"/v1/demo-request") as response:
                page.get_by_role("button",name="Send demo request").click()
            assert response.value.status == (200 if i<3 else 429), response.value.text()
        expect(page.locator('[data-status]')).to_contain_text('Too many requests')
        assert 'Too many requests' in page.locator('[data-status]').aria_snapshot()
        expect(page.locator('[data-status]')).to_contain_text('minutes')
        results["forms"].append("demo: sixth request rate-limited with friendly retry time")
        page.screenshot(path=str(out/"demo-rate-limit.png"),full_page=True)
        key_reply = context.request.post(API+"/admin/api/keys",headers=admin_headers,data={
            "type":"paid","count":1,"customer":{"name":"TEST Owner","school":"TEST School"},"allowOffline":True})
        assert key_reply.status == 201, key_reply.text()
        key = key_reply.json()["keys"][0]["key"]
        body = {"key":key,"install":str(uuid.uuid4()),"fp":{"uuid":"1"*32,"disk":"2"*32,"guid":"3"*32,"board":"4"*32},
                "nonce":"TEST_nonce_2026","app":{"version":"1.2.3","build":"test","platform":"win-x64"}}
        page.goto(SITE+"/activate/#"+encode(body),wait_until="networkidle")
        assert page.evaluate("location.hash") == ""
        assert page.locator('#activation-form').get_attribute('autocomplete') == 'off'
        assert page.evaluate('history.state') is None
        expect(page.locator('[data-key-ending]')).to_have_text(key[-5:])
        assert key not in page.locator('body').inner_text()
        assert page.locator('[data-status]').inner_text() == ''
        with page.expect_download() as event:
            page.get_by_role("button",name="Create my licence file").click()
        download = event.value
        assert download.suggested_filename == 'CRATOR.licence'
        download.save_as(str(out/'CRATOR_TEST.licence'))
        expect(page.locator('[data-load-steps]')).to_be_visible()
        assert page.evaluate("localStorage.length + sessionStorage.length") == 0
        assert context.cookies() == []
        page.screenshot(path=str(out/"activate-success.png"),full_page=True)
        verify = subprocess.run(["C:/Users/Siddh/.conda/envs/omr/python.exe",str(ROOT/'website/verify_test_licence.py'),
                                 str(out/'CRATOR_TEST.licence'),body['install']],capture_output=True,text=True,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        assert verify.returncode == 0,verify.stderr
        results["forms"].append(verify.stdout.strip())
        # Neither page load nor reading a fresh fragment submits the activation.
        posted = []
        page.on('request', lambda request: posted.append(request.url) if request.method == 'POST' else None)
        page.goto(SITE+'/contact/')
        page.goto(SITE+'/activate/#'+encode(body), wait_until='networkidle')
        page.goto(SITE+'/pricing/')
        page.go_back(wait_until='networkidle')
        assert page.evaluate('location.hash') == '' and page.evaluate('history.state') is None
        assert not posted
        page.go_back(wait_until='networkidle')
        assert page.url.endswith('/contact/')
        page.go_forward(wait_until='networkidle')
        assert page.evaluate('location.hash') == ''
        page.evaluate('(fragment) => location.hash=fragment', encode(body))
        expect(page.locator('#activation-form')).to_be_visible()
        assert page.evaluate('location.hash') == ''
        page.go_back(wait_until='networkidle')
        assert page.evaluate('location.hash') == ''
        page.go_forward(wait_until='networkidle')
        assert page.evaluate('location.hash') == '' and not posted
        results['forms'].append('offline: initial and same-tab fragments cleared; '
                                'back/forward entries contain no fragment; no automatic POST')
        # Actual Worker key-format/seat failure, then all other documented error renderings.
        page.goto(SITE+"/activate/#"+encode(body),wait_until="networkidle")
        invalid_body = {**body,"key":"CRTR-AAAAA-AAAAA-AAAAA-AAAAA"}
        page.goto(SITE+"/activate/#"+encode(invalid_body),wait_until="networkidle")
        page.get_by_role("button",name="Create my licence file").click()
        expect(page.locator('[data-status]')).to_contain_text('key')
        for code in ["bad_request","key_format","key_not_found","key_paused","key_revoked","key_expired","no_seats", "no_moves_left",
                     "not_activated","not_allowed","demo_used_on_pc","demo_ended","no_scans_left","count_too_large","ticket_not_found",
                     "ticket_mismatch","seal_mismatch","rate_limited","payload_too_large","server_error"]:
            page.route(API+"/v1/offline/activate",lambda route,_request,c=code:route.fulfill(status=429 if c=="rate_limited" else 400,
                content_type="application/json",headers={"Access-Control-Allow-Origin":SITE},body=json.dumps({"error":c,"retryAfter":60})))
            page.goto(SITE+"/activate/#"+encode(body),wait_until="networkidle")
            page.get_by_role("button",name="Create my licence file").click()
            expect(page.locator('[data-status]')).not_to_contain_text('Preparing')
            assert page.locator('[data-status]').inner_text() and not page.get_by_role('button').is_disabled()
            assert page.locator('[data-status]').get_attribute('aria-live') == 'polite'
            assert 'status' in page.locator('[data-status]').aria_snapshot()
            page.unroute(API+"/v1/offline/activate")
        results["forms"].append("offline: all 20 contract error codes rendered; unknown/malformed mapping covered in Node tests")
        # Explicit attacks are local browser checks; no external request is permitted to leave.
        security_page = context.new_page()
        security_page.goto(SITE+'/')
        response = context.request.get(SITE+'/')
        policy = response.headers['content-security-policy']
        assert policy.count(API) == 1 and f"connect-src 'self' {API};" in policy
        violations = security_page.evaluate("""async (api) => {
          const violations=[];
          document.addEventListener('securitypolicyviolation',event=>violations.push({
            directive:event.effectiveDirective,uri:event.blockedURI}));
          const inline=document.createElement('script'); inline.textContent='window.inlineRan=true';document.head.append(inline);
          const style=document.createElement('style');style.textContent='body { --inline-style-ran: yes; }';document.head.append(style);
          const external=document.createElement('script');external.src='https://thirdparty.invalid/a.js';document.head.append(external);
          const apiScript=document.createElement('script');apiScript.src=api+'/a.js';document.head.append(apiScript);
          const img=document.createElement('img');img.src=api+'/a.png';document.body.append(img);
          try {await fetch('https://thirdparty.invalid/collect');} catch {}
          await new Promise(resolve=>setTimeout(resolve,100));
          return {violations,inlineRan:!!window.inlineRan,styleRan:getComputedStyle(document.body).getPropertyValue('--inline-style-ran')};
        }""",API)
        assert not violations['inlineRan'] and not violations['styleRan']
        blocked = {(v['directive'],v['uri']) for v in violations['violations']}
        assert ('script-src-elem','inline') in blocked and ('style-src-elem','inline') in blocked, blocked
        assert any(d=='connect-src' and 'thirdparty.invalid' in uri for d,uri in blocked), blocked
        assert any(d=='script-src-elem' and uri.startswith(API) for d,uri in blocked), blocked
        assert any(d=='script-src-elem' and 'thirdparty.invalid' in uri for d,uri in blocked), blocked
        assert any(d=='img-src' and uri.startswith(API) for d,uri in blocked), blocked
        results['security'].append(violations)
        security_page.close()
        assert page.evaluate('localStorage.length + sessionStorage.length') == 0 and context.cookies() == []
        results['forms'].append('both forms: autocomplete disabled, no script storage/cookies; '
                               'errors exposed in polite live status regions; keyboard order checked')
        context.close()
        browser.close()
    # A 404 is an expected resource-console error. Other console errors fail the check.
    unexpected = [e for e in results["consoleErrors"] if '404' not in e]
    (out/'browser-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    assert not results["javascriptErrors"] and not unexpected, unexpected
    print(json.dumps({"screenshots":len(results["screenshots"]),"layoutChecks":len(results["layouts"]),
                      "at360px":len(PAGES),"withoutJavaScript":len(PAGES),"forms":results["forms"],
                      "contrast":results['contrast'],"cspAttackChecks":len(results['security']),
                      "unexpectedConsoleErrors":unexpected},indent=2))


if __name__ == "__main__":
    main()
