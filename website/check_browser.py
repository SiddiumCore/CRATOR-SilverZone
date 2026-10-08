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
         "privacy/", "terms/", "refund/", "contact/", "about/", "pricing/", "missing-page"]


def encode(value):
    return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    results = {"screenshots": [], "layouts": [], "forms": [], "javascriptErrors": [], "consoleErrors": []}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width, height in [(390, 844), (1440, 900)]:
            for theme in ["light", "dark"]:
                context = browser.new_context(viewport={"width": width, "height": height}, color_scheme=theme, device_scale_factor=1)
                context.route("**/*", lambda route: route.continue_() if route.request.url.startswith((SITE, API)) else route.abort())
                page = context.new_page()
                page.on("pageerror", lambda error: results["javascriptErrors"].append(str(error)))
                page.on("console", lambda message: results["consoleErrors"].append(message.text) if message.type == "error" else None)
                for route in PAGES:
                    response = page.goto(SITE + "/" + route, wait_until="networkidle")
                    expect(page.locator("h1")).to_have_count(1)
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
        context = browser.new_context(java_script_enabled=False, viewport={"width":390,"height":844})
        page = context.new_page()
        for route in PAGES:
            page.goto(SITE + "/" + route)
            expect(page.locator("h1")).to_be_visible()
            assert page.locator('nav[aria-label="Main"] a').count() == 5
        context.close()
        context = browser.new_context(accept_downloads=True)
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
                                 str(out/'CRATOR_TEST.licence'),body['install']],capture_output=True,text=True)
        assert verify.returncode == 0,verify.stderr
        results["forms"].append(verify.stdout.strip())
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
            page.unroute(API+"/v1/offline/activate")
        results["forms"].append("offline: all 20 contract error codes rendered; unknown/malformed mapping covered in Node tests")
        context.close()
        browser.close()
    # A 404 is an expected resource-console error. Other console errors fail the check.
    unexpected = [e for e in results["consoleErrors"] if '404' not in e]
    (out/'browser-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
    assert not results["javascriptErrors"] and not unexpected, unexpected
    print(json.dumps({"screenshots":len(results["screenshots"]),"layoutChecks":len(results["layouts"]),
                      "at360px":13,"withoutJavaScript":13,"forms":results["forms"],"unexpectedConsoleErrors":unexpected},indent=2))


if __name__ == "__main__":
    main()
