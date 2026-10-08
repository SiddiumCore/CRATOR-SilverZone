"""Offline panel walkthrough against the separately started TEST-only Wrangler server."""
import argparse
import base64
import csv
import io
from urllib.parse import urlparse
import json
from pathlib import Path
import time
import uuid

from playwright.sync_api import sync_playwright, expect

BASE = "http://localhost:18792"
NOW = 1_800_000_000
HEADERS = {"X-Dev-Admin": "owner@dev.invalid", "X-Test-Now": str(NOW)}


def main(output, base):
    global BASE
    BASE = base.rstrip("/")
    output.mkdir(parents=True, exist_ok=True)
    checks, screenshots, errors = [], [], []

    def check(condition, name):
        if not condition:
            raise AssertionError(name)
        checks.append(name)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        run_headers = {**HEADERS, "CF-Connecting-IP": "192.0.2." + str(1 + uuid.uuid4().int % 254)}
        context = browser.new_context(viewport={"width": 1440, "height": 900}, extra_http_headers=run_headers)
        context.grant_permissions(["clipboard-read", "clipboard-write"])
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        expected_api_error = [False]
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" and not (expected_api_error[0] and message.text.startswith("Failed to load resource")) else None)
        tag = "Synthetic " + str(int(time.time()))
        fp_seed = uuid.uuid4().int & ((1 << 96) - 1)

        def post(path, body):
            response = context.request.post(BASE + path, data=body)
            check(response.ok, "API setup: " + path)
            return response.json()

        def go(route, heading):
            target = BASE + "/#" + route
            if page.url == target:
                page.reload()
            else:
                page.goto(target)
            expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
            expect(page.locator("#page")).not_to_have_attribute("aria-busy", "true")

        def confirm_click(button, sentence):
            button.click()
            expect(page.locator("#confirmation")).to_be_visible()
            expect(page.locator("#confirm-text")).to_contain_text(sentence)
            check(page.locator("#confirm-cancel").evaluate("el => el === document.activeElement"), "Confirmation starts on safe button: " + sentence)
            page.locator("#confirm-ok").click()
            expect(page.locator("#confirmation")).not_to_be_visible()

        def create(kind, count):
            go("create", "Create keys")
            form = page.locator("#create-form")
            form.locator("[name=type]").select_option(kind)
            form.locator("[name=count]").fill(str(count))
            form.locator("[name=name]").fill(tag + " " + kind + " " + str(count))
            form.locator("[name=school]").fill(tag + " School")
            form.locator("[name=email]").fill("school@example.in")
            form.locator("[name=phone]").fill("+91 12345")
            form.locator("[name=notes]").fill("Synthetic browser check only")
            batches = []
            def observe(request):
                if request.method == "POST" and urlparse(request.url).path == "/admin/api/keys":
                    batches.append(request.post_data_json["count"])
            page.on("request", observe)
            form.get_by_role("button", name="Create keys", exact=True).click()
            expect(page.locator("#new-keys")).to_be_visible(timeout=60000)
            page.remove_listener("request", observe)
            if count == 1000:
                check(batches == [100] * 10, "1,000-key panel batch uses ten requests of 100")
                expect(page.locator("#create-progress")).to_have_text("Created 1,000 of 1,000.")
                check(True, "1,000-key progress finishes with the exact total")
            key = page.locator(".secret-key").first.inner_text()
            key_id = page.locator("#secret-rows a").first.inner_text()
            page.get_by_role("button", name="Copy message", exact=True).first.click()
            expect(page.get_by_role("button", name="Copied", exact=True)).to_be_visible()
            text = page.evaluate("navigator.clipboard.readText()")
            check(key in text and "http://localhost:18788/download/" in text, "Copy-ready message: " + kind + " " + str(count))
            with page.expect_download() as download:
                page.get_by_role("button", name="Download CSV", exact=True).click()
            # Read the browser temporary file; do not save synthetic full keys to the report folder.
            csv = Path(download.value.path()).read_text(encoding="utf-8")
            check(len(csv.splitlines()) == count + 1, "Bulk CSV rows: " + kind + " " + str(count))
            if count > 25:
                page.get_by_role("button", name="Next keys").click()
                expect(page.locator(".pager")).to_contain_text("26–50")
                check(True, "Bulk key paging: " + kind)
            return {"id": key_id, "key": key, "type": kind}

        demo = create("demo", 1)
        paid = create("paid", 1)
        create("demo", 500)
        create("paid", 500)
        create("paid", 1000)
        go("keys", "Keys")
        page.locator("#search [name=q]").fill(tag)
        page.locator("#search").get_by_role("button", name="Search", exact=True).click()
        expect(page.locator("#results tbody tr")).to_have_count(50)
        page.get_by_role("button", name="Next", exact=True).click()
        expect(page.locator("#pager")).to_contain_text("51–100")
        check(True, "Search, filters and paging")
        page.locator("#search [name=type]").select_option("demo")
        page.locator("#search [name=status]").select_option("active")
        page.locator("#search").get_by_role("button", name="Search", exact=True).click()
        expect(page.locator("#results")).not_to_contain_text("Full licence")

        def activate(key, seed):
            seed += fp_seed
            install = str(uuid.uuid4())
            fp = {name: format(seed + i, "032x") for i, name in enumerate(["uuid", "disk", "guid", "board"])}
            body = {"key": key["key"], "install": install, "fp": fp, "vm": {"is": False, "vendor": ""}, "app": {"version": "1.2.3", "build": "synthetic", "platform": "win-x64"}, "os": {"name": "windows", "version": "11", "build": "26100"}}
            data = post("/v1/activate", body)
            encoded = data["lease"]["payload"]
            payload = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
            return body, payload["pcId"]

        demo_body, demo_pc = activate(demo, 1000)
        paid_body, paid_pc = activate(paid, 2000)
        run_id = str(uuid.uuid4())
        ticket = post("/v1/demo/ticket", {**demo_body, "runId": run_id, "count": 10})["ticket"]
        encoded = ticket["payload"]
        ticket_id = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))["ticketId"]
        post("/v1/demo/seal", {**demo_body, "runId": run_id, "ticketId": ticket_id, "used": 7, "digest": "a" * 64})
        # Populate the SVG and usage page using only synthetic, allow-listed counters.
        report = {'day': '2027-01-15',
         'app': {'version': '1.2.3', 'build': 'synthetic', 'channel': 'stable'},
         'computer': {'os': 'windows',
                      'osVersion': '11 Pro',
                      'osBuild': '26100',
                      'cpu': 'Synthetic CPU',
                      'cores': 4,
                      'ramGb': 8,
                      'gpu': 'Synthetic GPU',
                      'screens': [{'width': 1440, 'height': 900}],
                      'language': 'en-IN',
                      'timeZone': 'Asia/Kolkata',
                      'vm': False,
                      'vmVendor': ''},
         'use': {'appStarts': 1,
                 'minutesOpen': 30,
                 'batches': {'started': 1, 'finished': 1, 'failed': 0, 'cancelled': 0},
                 'sheetsRead': 7,
                 'sheetsPerMinuteMedian': 42,
                 'reviewCorrections': 1,
                 'evaluations': 1,
                 'templates': {'created': 1, 'edited': 0},
                 'fieldKinds': {'bubbleGroups': 1, 'codes': 0, 'boxedDigits': 0, 'handwritingBoxes': 0},
                 'handwritingOfflineBoxes': 0,
                 'readWithAiBoxes': 1,
                 'exports': {'xlsx': 1, 'csv': 0, 'pdf': 0, 'images': 0},
                 'sheetsDesigned': 1,
                 'sheetsPrinted': 1,
                 'guideChapters': ['getting-started']},
         'health': {'errors': [{'code': 'READ_FAILED',
                                'type': 'ValueError',
                                'module': 'agent.jobs',
                                'function': 'run',
                                'count': 1}],
                    'crashes': [],
                    'startupMs': 100,
                    'peakMemoryMb': 128,
                    'updateChecks': {'ok': 1, 'failed': 0},
                    'updateInstalls': {'ok': 0, 'failed': 0},
                    'daysOffline': 0,
                    'licenceStateChanges': {'unlicensed': 0,
                                            'demo': 1,
                                            'licensed': 0,
                                            'readonly': 0,
                                            'tampered': 0}}}
        post("/v1/telemetry", {"install": demo_body["install"], "reports": [report]})
        go("key/" + demo["id"], tag + " School")
        expect(page.get_by_text("7", exact=True).first).to_be_visible()
        page.locator("#extend summary").click()
        page.locator("#extend-form [name=extraDays]").fill("3")
        page.locator("#extend-form [name=extraScans]").fill("50")
        confirm_click(page.locator("#extend-form button"), "Add the days")
        expect(page.locator("#notice")).to_have_text("Demo limits extended.")
        confirm_click(page.get_by_role("button", name="Pause", exact=True), "Pause this licence")
        expect(page.get_by_role("button", name="Resume", exact=True)).to_be_visible()
        confirm_click(page.get_by_role("button", name="Resume", exact=True), "Resume this licence")
        expect(page.get_by_role("button", name="Pause", exact=True)).to_be_visible()
        # Escape cancels reveal, and returns focus to its trigger.
        reveal = page.get_by_role("button", name="Reveal key", exact=True)
        reveal.click()
        page.keyboard.press("Escape")
        expect(page.locator("#revealed")).not_to_be_visible()
        check(reveal.evaluate("el => el === document.activeElement"), "Escape cancels reveal and restores keyboard focus")
        page.clock.install()
        confirm_click(reveal, "Show the full key")
        expect(page.locator("#revealed .secret-key")).to_have_text(demo["key"])
        check(not page.evaluate("Object.keys(localStorage).length || Object.keys(sessionStorage).length"), "Plain keys never enter browser storage")
        page.clock.fast_forward(600001)
        expect(page.locator("#revealed")).not_to_be_visible()
        check(demo["key"] not in page.locator("body").inner_text(), "Revealed key clears at ten minutes")
        page.clock.resume()
        page.get_by_role("button", name="Allow another demo", exact=True).click()
        expect(page.locator("#confirm-text")).to_contain_text("Allow another demo")
        page.locator("#confirm-ok").click()
        expect(page.locator("#notice")).to_have_text("This PC can activate another demo key.")
        page.locator("#convert summary").click()
        page.locator("#convert-form [name=seats]").fill("2")
        confirm_click(page.locator("#convert-form button"), "Convert this demo")
        expect(page.locator("#notice")).to_contain_text("Demo converted")
        confirm_click(page.get_by_role("button", name="Reset moves", exact=True), "Reset the move allowance")
        expect(page.locator("#notice")).to_contain_text("Move allowance reset")
        confirm_click(page.get_by_role("button", name="Deactivate PC", exact=True), "Deactivate this PC")
        expect(page.locator("#notice")).to_contain_text("PC deactivated")
        page.get_by_text("Edit details and settings", exact=True).click()
        page.locator("#edit-form [name=phone]").fill("54321")
        confirm_click(page.locator("#edit-form button"), "Save these customer details")
        expect(page.locator("#notice")).to_contain_text("Customer details")
        confirm_click(page.get_by_role("button", name="Replace key", exact=True), "Replace this key")
        expect(page.locator("#revealed .secret-key")).to_be_visible()
        replacement_id = page.locator("#revealed #secret-rows a").inner_text()
        check(replacement_id != demo["id"], "Replace key creates a different key")
        go("key/" + paid["id"], tag + " School")
        confirm_click(page.get_by_role("button", name="Cancel licence", exact=True), "Cancel this licence")
        expect(page.locator("#page .badge").first).to_have_text("Cancelled")

        for name in ["Approve", "Decline"]:
            post("/v1/demo-request", {"name": tag + " " + name, "school": tag + " " + name + " School", "email": "request@example.in", "phone": "12345", "students": 100, "message": "Synthetic request", "website": ""})
        go("requests", "Demo requests")
        row = page.locator("tbody tr").filter(has_text=tag + " Approve School")
        confirm_click(row.get_by_role("button", name="Approve", exact=True), "Approve this request")
        expect(page.locator("#request-key .secret-key")).to_be_visible()
        row = page.locator("tbody tr").filter(has_text=tag + " Decline School")
        confirm_click(row.get_by_role("button", name="Decline", exact=True), "Decline this demo request")
        expect(page.locator("#notice")).to_have_text("Demo request declined.")
        go("releases", "Releases")
        page.locator("#release-form [name=version]").fill("9.8.7")
        confirm_click(page.get_by_role("button", name="Save policy", exact=True), "Block this version")
        expect(page.locator("#release-list")).to_contain_text("Blocked")
        confirm_click(page.locator("#release-list").get_by_role("button", name="Allow", exact=True), "Allow this version")
        expect(page.locator("#release-list")).to_contain_text("Allowed")
        go("export", "Export")
        for table_name in ["keys", "pcs", "seats", "usage", "demo_requests"]:
            expected_rows = []
            offset = 0
            while offset is not None:
                response = context.request.get(BASE + f"/admin/api/export?table={table_name}&limit=1000&offset={offset}")
                data = response.json()
                expected_rows.extend(data["rows"])
                offset = data["next"]
            for format_name in ["csv", "json"]:
                page.locator("#export-form [name=table]").select_option(table_name)
                page.locator("#export-form [name=format]").select_option(format_name)
                with page.expect_download() as download:
                    page.get_by_role("button", name="Download export", exact=True).click()
                text = Path(download.value.path()).read_text(encoding="utf-8")
                if format_name == "json":
                    check(json.loads(text)["rows"] == expected_rows, "Panel joins all JSON export pages: " + table_name)
                else:
                    rows = list(csv.reader(io.StringIO(text)))
                    check(len(rows) - 1 == len(expected_rows), "Panel joins all CSV pages with one header: " + table_name)
                check("CRTR-" not in text and "template_key" not in text, "Safe export: " + table_name + " " + format_name)

        # An API rejection retains the owner's input and maps codes to sentences.
        go("create", "Create keys")
        page.locator("#create-form [name=school]").fill("Keep this school name")
        def reject(route):
            route.fulfill(status=400, content_type="application/json", body=json.dumps({"error": "bad_request", "field": "customer.school"}))
        page.route("**/admin/api/keys", reject)
        expected_api_error[0] = True
        page.locator("#create-form button").click()
        expect(page.locator("#notice")).to_contain_text("Some details are not valid.")
        expect(page.locator("#create-form [name=school]")).to_have_value("Keep this school name")
        check(page.locator("#create-form [name=school]").evaluate("el => el === document.activeElement"), "API error focuses invalid field and keeps entries")
        page.screenshot(path=str(output / "error-keeps-input.png"), full_page=True)
        screenshots.append("error-keeps-input.png")
        page.unroute("**/admin/api/keys", reject)
        page.route("**/admin/api/keys", lambda route: route.abort())
        page.locator("#create-form button").click()
        expect(page.locator("#notice")).to_contain_text("Could not reach")
        expect(page.locator("#create-form [name=school]")).to_have_value("Keep this school name")
        page.unroute("**/admin/api/keys")
        expected_api_error[0] = False
        check(True, "Network failure keeps input and shows a sentence")

        # Three batches succeed; the fourth fails. Nothing further is submitted.
        page.locator('#create-form [name=count]').fill('1000')
        batches = []
        progress_at_error = []
        def fail_fourth(route):
            batches.append(route.request.post_data_json['count'])
            if len(batches) == 4:
                progress_at_error.append(page.locator('#create-progress').inner_text())
                route.fulfill(status=500, content_type='application/json', body=json.dumps({'error': 'server_error'}))
            else:
                route.continue_()
        expected_api_error[0] = True
        page.route('**/admin/api/keys', fail_fourth)
        page.locator('#create-form button').click()
        expect(page.locator('#notice')).to_contain_text('could not finish')
        expect(page.locator('#create-progress')).to_have_text('Created 300 of 1,000. Stopped.')
        expect(page.locator('#new-keys h2')).to_have_text('300 keys ready')
        check(batches == [100] * 4, 'Batch stops on its first error')
        check(progress_at_error == ['Created 300 of 1,000\u2026'], 'Batch reports intermediate progress before an error')
        with page.expect_download() as download:
            page.get_by_role('button', name='Download CSV', exact=True).click()
        text = Path(download.value.path()).read_text(encoding='utf-8')
        check(len(list(csv.reader(io.StringIO(text)))) == 301, 'All 300 successful keys are downloadable together')
        page.screenshot(path=str(output / 'batch-partial-error.png'), full_page=True)
        screenshots.append('batch-partial-error.png')
        page.unroute('**/admin/api/keys', fail_fourth)
        expected_api_error[0] = False

        views = [
            ('overview', 'Overview'),
            ('keys', 'Keys'),
            ('create', 'Create keys'),
            ('key/' + replacement_id, tag + ' School'),
            ('requests', 'Demo requests'),
            ('usage', 'Usage'),
            ('releases', 'Releases'),
            ('audit', 'Audit log'),
            ('export', 'Export'),
        ]
        for width, height in [(1440, 900), (1280, 720), (390, 844)]:
            page.set_viewport_size({"width": width, "height": height})
            for theme in ["light", "dark"]:
                page.emulate_media(color_scheme=theme)
                for route, heading in views:
                    go(route, heading)
                    check(page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"No horizontal scroll: {route.split('/')[0]} {width} {theme}")
                    # Check visible controls against one another within each shared flex/grid row.
                    overlap = page.evaluate("""() => [...document.querySelectorAll('.actions,.filters,.form-grid,nav')].some(group => {
                        const controls=[...group.querySelectorAll('button,input,select,textarea,nav a')].filter(el=>el.getClientRects().length&&!el.closest('[hidden]'));
                        return controls.some((a,i)=>controls.slice(i+1).some(b=>{ const x=a.getBoundingClientRect(),y=b.getBoundingClientRect();return Math.min(x.right,y.right)-Math.max(x.left,y.left)>2 && Math.min(x.bottom,y.bottom)-Math.max(x.top,y.top)>2; }));
                    })""")
                    check(not overlap, f"No control overlap: {route.split('/')[0]} {width} {theme}")
                    if route == 'overview':
                        overlaps = page.locator('svg.chart').evaluate("""svg => {
                            const text=[...svg.querySelectorAll('text')];
                            return text.some((a,i)=>text.slice(i+1).some(b=>{const x=a.getBoundingClientRect(),y=b.getBoundingClientRect();return Math.min(x.right,y.right)>Math.max(x.left,y.left)&&Math.min(x.bottom,y.bottom)>Math.max(x.top,y.top);}));
                        }""")
                        check(not overlaps, f"No SVG label overlap: {width} {theme}")
                    name = f"{route.split('/')[0]}-{width}x{height}-{theme}.png"
                    page.screenshot(path=str(output / name), full_page=True)
                    screenshots.append(name)
                go("key/" + replacement_id, tag + " School")
                page.get_by_role("button", name="Reveal key", exact=True).click()
                page.keyboard.press("Tab")
                check(page.locator("#confirmation").evaluate("el => el.contains(document.activeElement)"), f"Dialog traps focus: {width} {theme}")
                page.keyboard.press("Tab")
                page.keyboard.press("Tab")
                check(page.locator("#confirmation").evaluate("el => el.contains(document.activeElement)"), f"Dialog focus wraps: {width} {theme}")
                name = f"confirmation-{width}x{height}-{theme}.png"
                page.screenshot(path=str(output / name))
                screenshots.append(name)
                page.keyboard.press("Escape")

        # Assets are denied on the public host, even in dev with the bypass header.
        for path in ["/", "/index.html", "/app.js", "/panel.css"]:
            response = context.request.get(BASE.replace("localhost", "127.0.0.1") + path)
            check(response.status == 404 and "<!doctype" not in response.text(), "Public host refuses panel: " + path)
        anonymous = browser.new_context()
        response = anonymous.request.get(BASE + "/")
        check(response.status == 401 and "<!doctype" not in response.text(), "No JWT or bypass means 401 without HTML")
        anonymous.close()
        if errors:
            print(json.dumps({"console_errors": errors}))
        check(not errors, "No JavaScript, console or CSP errors")
        context.close()
        browser.close()
    result = {"checks": len(checks), "check_names": checks, "screenshots": screenshots, "console_errors": errors}
    (output / "browser-results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"checks": len(checks), "screenshots": len(screenshots), "console_errors": len(errors)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base", default=BASE)
    args = parser.parse_args()
    main(args.output, args.base)
