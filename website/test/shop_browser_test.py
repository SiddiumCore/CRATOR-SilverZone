"""Offline checkout integration checks. Build --test-site first; all API/SDK requests are intercepted."""
import argparse
from datetime import datetime, timezone, timedelta
import importlib.util
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time
import unittest
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
SITE = "http://127.0.0.1:18917"
SDK = "https://sdk.cashfree.com/js/v3/cashfree.js"
SPINNER_STYLES = ["position: absolute;\ntop: 50%;\nleft: 50%;\ntransform: translate(-50%, -50%);", "margin:0 auto"]
SPINNER_STYLE_SRC = ("'self' 'unsafe-hashes' 'sha256-kI7jaRvy3kOvpUcxDR/djGDkBplp6idRzD8izDS11zI=' "
                     "'sha256-Sly70kCUF5Zb9x/ubu+8ZXzL4/+R8n+8OvJqa0QKG7Y='")
ORDER = "CRT_SYNTHETIC_ORDER"
TOKEN = "synthetic_private_token_12345678"
KEY = "CRTR-ABCDE-FGHJK-MNPQR-STUVW"
STUB = """window.Cashfree = options => {
  window.cashfreeOptions = options;
  return {checkout: async options => {window.checkoutCalls = (window.checkoutCalls || []).concat([options]); return {};}};
};
"""
OUT = None
MODE = None


def synthetic_gstin(state="07"):
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    body = state + "ABCDE1234F1Z"
    products = [chars.index(char) * (2 if i % 2 else 1) for i, char in enumerate(body)]
    checksum = chars[(36 - sum(product // 36 + product % 36 for product in products) % 36) % 36]
    return body + checksum


class ShopBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log = (OUT / "preview.log").open("w", encoding="utf-8")
        cls.server = subprocess.Popen([sys.executable, "-B", str(ROOT / "preview.py"), "--port", "18917"],
                                      stdout=cls.log, stderr=cls.log,
                                      creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        for _ in range(100):
            try:
                with urlopen(SITE + "/buy/") as response:
                    assert response.status == 200
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Preview did not start")
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.terminate()
        cls.server.wait(timeout=10)
        cls.log.close()

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width": 1280, "height": 1000}, color_scheme="light")
        # A fail-closed network guard: only the local preview may pass through.
        self.context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(SITE + "/")
                           else route.abort())
        self.context.add_init_script("localStorage.setItem('crator-site-theme', 'light')")
        self.page = self.context.new_page()
        self.js_errors = []
        self.page.on("pageerror", lambda error: self.js_errors.append(str(error)))
        self.orders = []
        self.statuses = []
        self.sdk_requests = []
        self.order_error = None
        self.status_data = {"status": "pending"}
        self.status_error = None
        self.sdk_fails = False
        self.page.route("**/v1/shop/orders", self.order_route)
        self.page.route("**/v1/shop/status", self.status_route)
        self.page.route(SDK, self.sdk_route)

    def tearDown(self):
        errors = self.js_errors[:]
        self.context.close()
        self.assertEqual(errors, [], "Unexpected JavaScript exceptions")

    def fulfill(self, route, data, status=200):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(data),
                      headers={"Access-Control-Allow-Origin": SITE})

    def order_route(self, route):
        self.orders.append(route.request.post_data_json)
        if self.order_error:
            return self.fulfill(route, self.order_error, 503)
        self.fulfill(route, {"order": ORDER, "token": TOKEN, "sessionId": "synthetic_session", "mode": MODE,
                             "amount": "38000.00", "currency": "INR"})

    def status_route(self, route):
        self.statuses.append(route.request.post_data_json)
        if self.status_error:
            return self.fulfill(route, self.status_error, 404 if self.status_error["error"] == "order_not_found" else 503)
        self.fulfill(route, self.status_data)

    def sdk_route(self, route):
        self.sdk_requests.append(route.request.url)
        if self.sdk_fails:
            route.abort()
        else:
            route.fulfill(content_type="text/javascript", body=STUB)

    def wait_js(self, expression, timeout=10.0):
        # wait_for_function polls with eval inside the page, which the site's CSP (no unsafe-eval) can block;
        # page.evaluate runs through the DevTools protocol, which CSP does not apply to.
        # A navigation in progress can destroy the context or leave the element missing; retry until the deadline.
        deadline, last = time.monotonic() + timeout, None
        while True:
            try:
                if self.page.evaluate(expression):
                    return
            except Exception as error:  # noqa: BLE001 - Playwright raises its own Error during navigation
                last = error
            if time.monotonic() > deadline:
                raise AssertionError(f"timed out waiting for {expression}: {last}")
            time.sleep(0.05)

    def buy(self):
        self.page.goto(SITE + "/buy/")
        self.wait_js("document.querySelector('#shop-form').noValidate")

    def fill(self, international=False):
        if international:
            self.page.get_by_label("Outside India", exact=True).check()
        self.page.get_by_label("School or institution name", exact=True).fill("Synthetic School")
        self.page.get_by_label("Your name", exact=True).fill("Example Buyer")
        self.page.get_by_label("E-mail", exact=True).fill("buyer@example.com")
        self.page.get_by_label("Mobile number", exact=True).fill("+1 555 123 4567" if international else "+91 98765 43210")
        self.page.locator("#shop-country" if international else "#shop-state").select_option("US" if international else "Delhi")
        if international:
            self.page.locator("#shop-address1").fill("123 Synthetic Road")
            self.page.locator("#shop-city").fill("Example City")
        self.page.locator("#shop-accept").check()

    def fill_invoice(self):
        self.page.locator("#shop-hasGstin").check()
        for field, value in {"gstin": synthetic_gstin(), "legalName": "Synthetic Institution",
                             "tradeName": "Synthetic School", "address1": "123 Synthetic Road",
                             "address2": "Unit 2", "city": "Example City", "pin": "110001"}.items():
            self.page.locator(f"#shop-{field}").fill(value)

    def expected_order(self, international=False):
        versions = {}
        for policy in ["terms", "privacy", "refund"]:
            source = (ROOT.parent / "legal" / f"{policy}.md").read_text(encoding="utf-8")
            versions[policy] = next(line.split(": ", 1)[1] for line in source.splitlines() if line.startswith("version: "))
        body = {"school": "Synthetic School", "name": "Example Buyer", "email": "buyer@example.com",
                "phone": "+15551234567" if international else "+919876543210",
                "region": "international" if international else "india", "accept": versions}
        body.update({"country": "US", "address1": "123 Synthetic Road", "city": "Example City"}
                    if international else {"state": "Delhi"})
        return body

    def submit(self):
        self.page.locator("[data-pay]").click()

    def done(self, state="pending", email="sent", attempt=None):
        self.status_data = {"status": state, "school": "Synthetic School", "amount": "38000.00", "currency": "INR",
                            "email": email, "maskedEmail": "b••••@example.com", "paidAt": "2026-10-17T00:00:00Z"}
        if state == "paid":
            self.status_data["key"] = KEY
        if state == "unpaid":
            self.status_data.update({"attempt": attempt, "paidAt": None})
        response = self.page.goto(SITE + f"/buy/done/?order={ORDER}&t={TOKEN}")
        self.wait_js("document.querySelector('[data-shop-result]').textContent.includes('Order reference:')")
        return response

    def screenshot(self, name):
        self.page.screenshot(path=str(OUT / f"{name}.png"), full_page=True, animations="disabled")

    def storage(self):
        return self.page.evaluate("({session: {...sessionStorage}, local: {...localStorage}})")

    def assert_private_storage(self):
        saved = json.dumps(self.storage())
        self.assertNotIn(TOKEN, saved)
        self.assertNotIn(KEY, saved)
        self.assertNotIn("synthetic_session", saved)
        self.assertNotIn('"token"', saved)

    def test_01_india_order_and_hosted_checkout(self):
        self.buy()
        self.assertEqual(self.sdk_requests, [])
        self.fill()
        self.fill_invoice()
        self.page.locator("#shop-gstin").fill(synthetic_gstin().lower())
        expect(self.page.locator("#shop-gstin")).to_have_value(synthetic_gstin())
        for field in ["legalName", "tradeName", "address1", "address2", "city", "pin"]:
            value = self.page.locator(f"#shop-{field}").input_value()
            self.page.locator(f"#shop-{field}").evaluate("(el, value) => {el.value = ' ' + value + ' ';}", value)
        self.submit()
        self.wait_js("() => window.checkoutCalls?.length === 1")
        body = self.expected_order()
        body.update({"gstin": synthetic_gstin(), "legalName": "Synthetic Institution", "tradeName": "Synthetic School",
                     "address1": "123 Synthetic Road", "address2": "Unit 2", "city": "Example City", "pin": "110001"})
        self.assertEqual(self.orders, [body])
        self.assertEqual(self.page.evaluate("window.cashfreeOptions"), {"mode": MODE})
        self.assertEqual(self.page.evaluate("window.checkoutCalls"),
                         [{"paymentSessionId": "synthetic_session", "redirectTarget": "_self"}])
        self.assert_private_storage()

    def test_02_international_order_switch_and_country_list(self):
        self.buy()
        expect(self.page.locator("[data-pay]")).to_have_text("Pay ₹38,000 with Cashfree")
        self.fill(international=True)
        expect(self.page.locator("[data-shop-price]")).to_have_text("$499")
        expect(self.page.locator("[data-price-note]")).to_have_text("US dollars")
        expect(self.page.locator("[data-pay]")).to_have_text("Pay $499 with Cashfree")
        expect(self.page.locator("#shop-state")).to_be_disabled()
        expect(self.page.locator("#shop-gstin")).to_be_disabled()
        self.assertEqual(self.page.locator("#shop-country option").count(), 240)
        for country in ["IN", "AF", "BY", "CU", "IR", "SD", "SY", "RU", "IQ", "PK"]:
            self.assertEqual(self.page.locator(f'#shop-country option[value="{country}"]').count(), 0)
        self.page.locator("#shop-address2").fill(" Unit 2 ")
        self.page.locator("#shop-postalCode").fill(" AB12 3-CD ")
        self.submit()
        self.wait_js("() => window.checkoutCalls?.length === 1")
        body = self.expected_order(international=True)
        body.update({"address2": "Unit 2", "postalCode": "AB12 3-CD"})
        self.assertEqual(self.orders, [body])

    def test_03_required_fields_inline_errors_and_focus(self):
        self.buy()
        self.submit()
        expect(self.page.locator("#shop-school")).to_be_focused()
        for field in ["school", "name", "email", "phone", "state", "accept"]:
            expect(self.page.locator(f"#{field}-error")).to_be_visible()
        self.assertEqual(self.orders, [])
        self.screenshot("form-validation")

    def test_04_india_phone_email_name_school_limits(self):
        self.buy()
        self.fill()
        for selector, value in [("school", "X"), ("name", "Y"), ("email", "test@localhost"),
                                ("phone", "5876543210"), ("phone", "+1 5551234567"), ("phone", "987654321")]:
            with self.subTest(field=selector, value=value):
                self.page.locator(f"#shop-{selector}").fill(value)
                self.submit()
                expect(self.page.locator(f"#{selector}-error")).to_be_visible()
                self.assertEqual(self.orders, [])
                self.fill()
        for field, limit in [("school", 80), ("name", 80), ("email", 100), ("legalName", 100), ("tradeName", 100),
                             ("address1", 100), ("address2", 100), ("city", 60), ("pin", 6), ("postalCode", 12)]:
            self.assertEqual(self.page.locator(f"#shop-{field}").get_attribute("maxlength"), str(limit))
        self.assertEqual(self.page.locator("#shop-state option").count(), 37)

    def test_05_international_phone_and_country_validation(self):
        self.buy()
        self.fill(international=True)
        for phone in ["15551234567", "+919876543210", "+1234567", "+1234567890123456", "+012345678"]:
            self.page.locator("#shop-phone").fill(phone)
            self.submit()
            expect(self.page.locator("#phone-error")).to_be_visible()
            self.assertEqual(self.orders, [])
        self.page.locator("#shop-phone").fill("+15551234567")
        self.page.locator("#shop-country").select_option("")
        self.submit()
        expect(self.page.locator("#country-error")).to_be_visible()
        self.assertEqual(self.orders, [])

    def test_06_gstin_format_checksum_and_state_live_validation(self):
        self.buy()
        self.fill()
        self.fill_invoice()
        for gstin in ["bad", synthetic_gstin()[:-1] + "0", ""]:
            self.page.locator("#shop-gstin").fill(gstin)
            expect(self.page.locator("#gstin-error")).to_have_text(
                "This GSTIN doesn't look right. Check each character.")
            self.submit()
            self.assertEqual(self.orders, [])
        self.page.locator("#shop-gstin").fill(synthetic_gstin("27").lower())
        expect(self.page.locator("#shop-gstin")).to_have_value(synthetic_gstin("27"))
        expect(self.page.locator("#gstin-error")).to_have_text(
            "The first two GSTIN digits must match your chosen state or union territory.")
        self.submit()
        self.assertEqual(self.orders, [])
        self.page.locator("#shop-state").select_option("Maharashtra")
        expect(self.page.locator("#gstin-error")).to_be_hidden()
        self.page.locator("#shop-state").select_option("Delhi")
        expect(self.page.locator("#gstin-error")).to_be_visible()
        self.page.locator("#shop-gstin").fill(synthetic_gstin())
        expect(self.page.locator("#gstin-error")).to_be_hidden()

    def test_07_double_submission_is_one_order(self):
        self.buy()
        self.fill()
        self.page.locator("[data-pay]").dblclick(force=True)
        self.page.locator("#shop-form").evaluate("form => form.requestSubmit()")
        self.wait_js("() => window.checkoutCalls?.length === 1")
        self.assertEqual(len(self.orders), 1)
        expect(self.page.locator("[data-pay]")).to_be_disabled()

    def test_08_all_api_errors_are_friendly(self):
        for code in ["shop_closed", "unavailable", "payment_unavailable", "order_not_found", "bad_request",
                     "rate_limited", "server_error", "unknown_internal_code"]:
            with self.subTest(code=code):
                self.order_error = {"error": code, "retryAfter": 65, "detail": "SECRET SQL exception"}
                self.buy()
                self.fill()
                self.submit()
                expect(self.page.locator("#shop-status")).to_be_visible()
                message = self.page.locator("#shop-status").inner_text()
                self.assertNotIn("SECRET", message)
                self.assertNotIn("SQL", message)
                self.assertNotIn("error:", message)
                self.assertNotIn("unknown_internal_code", message)
                expect(self.page.locator("[data-pay]")).to_be_enabled()
                if code == "rate_limited":
                    self.assertIn("2 minute", message)
        self.screenshot("form-api-error")

    def test_09_sdk_failure_retry_reuses_order_and_session(self):
        self.sdk_fails = True
        self.buy()
        self.fill()
        self.submit()
        expect(self.page.locator("#shop-status")).to_contain_text("Cashfree could not load")
        self.assertEqual(len(self.orders), 1)
        self.screenshot("form-sdk-error")
        self.sdk_fails = False
        self.page.get_by_role("button", name="Try opening Cashfree again").click()
        self.wait_js("() => window.checkoutCalls?.length === 1")
        self.assertEqual(len(self.orders), 1)
        self.assertEqual(len(self.sdk_requests), 2)

    def test_10_session_refill_try_again_and_private_storage(self):
        self.buy()
        self.fill()
        self.submit()
        self.wait_js("() => window.checkoutCalls?.length === 1")
        self.done("failed")
        self.page.get_by_role("link", name="Try again", exact=True).click()
        expect(self.page.locator("#shop-school")).to_have_value("Synthetic School")
        expect(self.page.locator("#shop-email")).to_have_value("buyer@example.com")
        expect(self.page.locator("#shop-state")).to_have_value("Delhi")
        expect(self.page.locator("#shop-accept")).not_to_be_checked()
        self.assert_private_storage()

    def test_11_done_pending_and_exact_post(self):
        self.done()
        expect(self.page.get_by_role("heading", name="Confirming your payment…")).to_be_visible()
        self.assertEqual(self.statuses, [{"order": ORDER, "token": TOKEN}])
        self.assertEqual(self.sdk_requests, [])
        self.screenshot("done-confirming")

    def test_12_done_paid_email_variants_and_html_escaping(self):
        for email in ["sent", "pending", "off", "failed"]:
            with self.subTest(email=email):
                self.done("paid", email)
                expect(self.page.get_by_role("heading", name="Payment confirmed", exact=True)).to_be_visible()
                expect(self.page.locator(".shop-key")).to_have_text(KEY)
                expect(self.page.locator(".shop-licensed")).to_have_text("Licensed to Synthetic School")
                expect(self.page.locator(".shop-result")).to_contain_text("38,000")
                expect(self.page.locator(".shop-result")).to_contain_text("Keep this page’s address private")
                expected = {"sent": "We have e-mailed it to b••••@example.com", "pending": "Your e-mail is on its way",
                            "off": "Copy and keep this key; contact us if you need it again",
                            "failed": "Copy and keep this key; contact us if you need it again"}[email]
                expect(self.page.locator(".shop-result")).to_contain_text(expected)
                self.assert_private_storage()
                self.screenshot(f"done-paid-email-{email}")
        self.status_data["school"] = '<img src=x onerror="window.injected=true">'
        self.page.reload()
        expect(self.page.locator(".shop-licensed")).to_contain_text("<img src=x")
        self.assertEqual(self.page.locator(".shop-result img").count(), 0)

    def test_13_done_failed_expired_refunded(self):
        for state in ["failed", "expired", "refunded"]:
            with self.subTest(state=state):
                self.done(state)
                expect(self.page.get_by_role("heading", name="This order was refunded" if state == "refunded"
                                             else "Payment not completed", exact=True)).to_be_visible()
                expect(self.page.locator(".shop-result").get_by_role("link", name="Contact us", exact=True)).to_be_visible()
                self.screenshot(f"done-{state}")

    def test_14_done_invalid_missing_duplicate_and_not_found(self):
        for query in ["", "?order=bad&t=no", f"?order={ORDER}", f"?order={ORDER}&order={ORDER}&t={TOKEN}"]:
            self.page.goto(SITE + "/buy/done/" + query)
            expect(self.page.get_by_role("heading", name="We could not find your order", exact=True)).to_be_visible()
        self.assertEqual(self.statuses, [])
        self.status_error = {"error": "order_not_found"}
        self.page.goto(SITE + f"/buy/done/?order={ORDER}&t={TOKEN}")
        expect(self.page.get_by_role("heading", name="We could not find your order", exact=True)).to_be_visible()
        self.assertEqual(len(self.statuses), 1)
        self.screenshot("done-bad-link")
        for width in [360, 390, 768, 1280]:
            self.page.set_viewport_size({"width": width, "height": 900})
            for theme in ["light", "dark"]:
                self.page.evaluate("theme=>document.documentElement.dataset.theme=theme", theme)
                self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
                self.screenshot(f"bad-link-{theme}-{width}")

    def test_15_copy_api_and_selection_fallback(self):
        self.context.grant_permissions(["clipboard-read", "clipboard-write"])
        self.done("paid")
        self.page.get_by_role("button", name="Copy", exact=True).click()
        expect(self.page.locator("[data-copy-status]")).to_have_text("Key copied.")
        self.assertEqual(self.page.evaluate("navigator.clipboard.readText()"), KEY)
        self.page.evaluate("() => {navigator.clipboard.writeText = async () => {throw Error('denied')}}")
        self.page.get_by_role("button", name="Copy", exact=True).click()
        expect(self.page.locator("[data-copy-status]")).to_contain_text("Key selected")
        self.assertEqual(self.page.evaluate("getSelection().toString()"), KEY)

    def test_16_poll_cadence_and_five_minute_stop(self):
        clock_start = datetime(2026, 10, 17, tzinfo=timezone.utc)
        self.page.clock.install(time=clock_start)
        self.page.clock.pause_at(clock_start + timedelta(seconds=1))
        self.page.add_init_script("""window.pollTimes = []; const originalFetch = window.fetch;
          window.fetch = (...args) => {if (String(args[0]).endsWith('/v1/shop/status')) window.pollTimes.push(Date.now());
          return originalFetch(...args);};""")
        self.done()
        self.page.wait_for_timeout(30)
        for index in range(15):
            self.page.clock.run_for(2000)
            self.page.wait_for_timeout(15)
            self.assertEqual(self.page.evaluate("window.pollTimes.length"), index + 2)
        times = self.page.evaluate("window.pollTimes")
        self.assertEqual([b - a for a, b in zip(times, times[1:])], [2000] * 15)
        self.page.clock.run_for(4999)
        self.assertEqual(len(self.statuses), 16)
        self.page.clock.run_for(1)
        self.page.wait_for_timeout(20)
        self.assertEqual(self.page.evaluate("window.pollTimes.length"), 17)
        for _ in range(52):
            self.page.wait_for_timeout(15)
            self.page.clock.run_for(5000)
        self.page.clock.run_for(5000)
        expect(self.page.get_by_role("heading", name="Still confirming", exact=True)).to_be_visible()
        count = len(self.statuses)
        self.page.clock.run_for(60000)
        self.assertEqual(len(self.statuses), count)
        times = self.page.evaluate("window.pollTimes")
        self.assertTrue(all(b - a == 5000 for a, b in zip(times[15:], times[16:])))
        (OUT / "poll-cadence.json").write_text(json.dumps({"requests": len(times),
            "offsetsMs": [value - times[0] for value in times], "timeoutMs": 300000}, indent=2), encoding="utf-8")
        self.screenshot("done-still-confirming")
        for width in [360, 390, 768, 1280]:
            self.page.set_viewport_size({"width": width, "height": 900})
            for theme in ["light", "dark"]:
                self.page.evaluate("theme=>document.documentElement.dataset.theme=theme", theme)
                self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
                self.screenshot(f"still-confirming-{theme}-{width}")

    def test_17_polling_pauses_hidden_resumes_and_stops_paid(self):
        clock_start = datetime(2026, 10, 17, tzinfo=timezone.utc)
        self.page.clock.install(time=clock_start)
        self.page.clock.pause_at(clock_start + timedelta(seconds=1))
        self.done()
        self.page.evaluate("""window.testHidden = true;
          Object.defineProperty(document, 'hidden', {configurable:true, get:()=>window.testHidden});
          document.dispatchEvent(new Event('visibilitychange'));""")
        self.page.clock.run_for(10000)
        self.assertEqual(len(self.statuses), 1)
        self.status_data.update({"status": "paid", "key": KEY, "email": "off"})
        self.page.evaluate("window.testHidden = false; document.dispatchEvent(new Event('visibilitychange'))")
        expect(self.page.get_by_role("heading", name="Payment confirmed", exact=True)).to_be_visible()
        self.page.clock.run_for(300000)
        self.assertEqual(len(self.statuses), 2)
        expect(self.page.get_by_role("heading", name="Payment confirmed", exact=True)).to_be_visible()

    def test_18_status_transient_error_keeps_polling_and_honours_rate_limit(self):
        clock_start = datetime(2026, 10, 17, tzinfo=timezone.utc)
        self.page.clock.install(time=clock_start)
        self.page.clock.pause_at(clock_start + timedelta(seconds=1))
        self.status_error = {"error": "rate_limited", "retryAfter": 8}
        self.done()
        expect(self.page.locator(".shop-result")).to_contain_text("Please wait")
        self.page.clock.run_for(7999)
        self.assertEqual(len(self.statuses), 1)
        self.status_error = None
        self.page.clock.run_for(1)
        expect(self.page.locator(".shop-result")).not_to_contain_text("Please wait")
        self.assertEqual(len(self.statuses), 2)

    def test_19_csp_sdk_scoping_and_exact_header_merging(self):
        response = self.page.goto(SITE + "/buy/?check=1")
        headers = response.all_headers()
        self.assertNotIn(",", headers["content-security-policy"])
        self.assertIn("https://sdk.cashfree.com", headers["content-security-policy"])
        self.assertEqual(headers["referrer-policy"], "strict-origin-when-cross-origin")
        self.assertEqual(headers.get("x-robots-tag"), "noindex" if MODE == "sandbox" else None)
        self.assertEqual(self.sdk_requests, [])
        self.page.evaluate("""async url => {await new Promise((resolve,reject) => {const s=document.createElement('script');
          s.src=url; s.onload=resolve; s.onerror=reject; document.head.append(s);});}""", SDK)
        self.assertEqual(self.page.evaluate("typeof window.Cashfree"), "function")
        index_headers = self.page.request.get(SITE + "/buy/index.html").headers
        self.assertEqual(index_headers["content-security-policy"], headers["content-security-policy"])
        response = self.done("paid")
        self.assertEqual(response.all_headers()["referrer-policy"], "no-referrer")
        self.assertNotIn("cashfree", response.all_headers()["content-security-policy"])
        self.page.evaluate("""url => {window.cspBlocked=false; document.addEventListener('securitypolicyviolation',
          e=>{if(e.blockedURI===url)window.cspBlocked=true}); const s=document.createElement('script');s.src=url;document.head.append(s)}""", SDK)
        self.wait_js("() => window.cspBlocked")
        self.assertEqual(len(self.sdk_requests), 1)
        for uri in ["/", "/missing-path", "/robots.txt"]:
            self.assertEqual(self.page.request.get(SITE + uri).headers.get("x-robots-tag"),
                             "noindex" if MODE == "sandbox" else None)

    def test_22_hidden_form_origin_and_referrer_are_preserved(self):
        host = "sandbox" if MODE == "sandbox" else "api"
        target = f"https://{host}.cashfree.com/pg/view/sessions/checkout"
        requests = []

        def capture(route):
            requests.append(route.request.all_headers())
            route.fulfill(content_type="text/html", body="<p>Synthetic hosted checkout</p>")

        self.page.route(target, capture)
        self.buy()
        self.page.evaluate("""url => {const f=document.createElement('form'); f.action=url; f.method='POST';
          document.body.append(f); f.submit();}""", target)
        self.page.wait_for_url(target)
        self.assertEqual(requests[0]["origin"], SITE)
        self.assertEqual(requests[0]["referer"], SITE + "/")

        def no_referrer(route):
            response = route.fetch()
            headers = {**response.headers, "referrer-policy": "no-referrer"}
            route.fulfill(response=response, headers=headers)

        self.page.route(SITE + "/buy/?policy=none", no_referrer)
        self.page.goto(SITE + "/buy/?policy=none")
        self.page.evaluate("""url => {const f=document.createElement('form'); f.action=url; f.method='POST';
          document.body.append(f); f.submit();}""", target)
        self.page.wait_for_url(target)
        self.assertEqual(requests[1]["origin"], "null")
        self.assertNotIn("referer", requests[1])

    def test_23_network_unreadable_reply_and_sdk_checkout_errors(self):
        self.buy()
        self.fill()
        self.page.route("**/v1/shop/orders", lambda route: route.abort())
        self.submit()
        expect(self.page.locator("#shop-status")).to_contain_text("Check your internet connection")
        self.page.unroute("**/v1/shop/orders")
        self.page.route("**/v1/shop/orders", lambda route: route.fulfill(content_type="text/plain", body="unexpected"))
        self.submit()
        expect(self.page.locator("#shop-status")).to_contain_text("could not read the reply")
        self.page.unroute("**/v1/shop/orders")
        self.page.route("**/v1/shop/orders", self.order_route)
        self.page.unroute(SDK)
        self.page.route(SDK, lambda route: route.fulfill(content_type="text/javascript", body=
            "window.Cashfree=()=>({checkout:async()=>({error:{message:'SECRET internals'}})})"))
        self.submit()
        expect(self.page.locator("#shop-status")).to_contain_text("Cashfree could not open")
        expect(self.page.locator("#shop-status")).not_to_contain_text("SECRET")
        expect(self.page.locator("[data-checkout-retry]")).to_be_visible()
        expect(self.page.locator("#shop-school")).to_be_disabled()

    def test_24_terminal_states_stop_polling(self):
        clock_start = datetime(2026, 10, 17, tzinfo=timezone.utc)
        self.page.clock.install(time=clock_start)
        self.page.clock.pause_at(clock_start + timedelta(seconds=1))
        for state in ["paid", "failed", "expired", "refunded"]:
            self.done(state)
            expect(self.page.locator(".shop-result h2")).not_to_have_text("Confirming your payment…")
            count = len(self.statuses)
            self.page.clock.run_for(300000)
            self.assertEqual(len(self.statuses), count)

    def test_25_form_works_without_storage(self):
        self.page.add_init_script("""Storage.prototype.setItem = () => {throw Error('blocked')};
          Storage.prototype.getItem = () => {throw Error('blocked')};""")
        self.buy()
        self.fill()
        self.submit()
        self.wait_js("() => window.checkoutCalls?.length === 1")
        self.assertEqual(len(self.orders), 1)

    def test_26_order_mode_mismatch_never_loads_cashfree(self):
        self.page.unroute("**/v1/shop/orders")
        self.page.route("**/v1/shop/orders", lambda route: self.fulfill(route, {
            "sessionId": "synthetic_session", "mode": "production" if MODE == "sandbox" else "sandbox"}))
        self.buy()
        self.fill()
        self.submit()
        expect(self.page.locator("#shop-status")).to_contain_text("could not open checkout")
        self.assertEqual(self.sdk_requests, [])

    def test_20_keyboard_only_completion_and_accessible_names(self):
        self.buy()
        self.page.locator("#shop-form input[name=region][value=india]").focus()
        for value in ["Synthetic School", "Example Buyer", "buyer@example.com", "9876543210"]:
            self.page.keyboard.press("Tab")
            self.page.keyboard.type(value)
        self.page.keyboard.press("Tab")
        self.page.keyboard.press("d")
        self.page.keyboard.press("Enter")
        self.page.keyboard.press("Tab")  # GSTIN checkbox.
        self.page.keyboard.press("Tab")  # Agreement checkbox.
        self.assertEqual(self.page.evaluate("document.activeElement.id"), "shop-accept")
        self.page.keyboard.press("Space")
        for _ in range(4):  # The three policy links, then Pay.
            self.page.keyboard.press("Tab")
        self.assertTrue(self.page.locator("[data-pay]").evaluate("el=>el===document.activeElement"))
        self.page.keyboard.press("Enter")
        self.wait_js("() => window.checkoutCalls?.length === 1")
        self.assertEqual(len(self.orders), 1)
        self.buy()
        problems = self.page.locator("#shop-form").evaluate("""form => [...form.querySelectorAll('input,select,textarea')]
          .filter(el=>!el.labels?.length).map(el=>el.name)""")
        self.assertEqual(problems, [])
        for field in ["school", "name", "email", "phone", "state", "country", "hasGstin", "gstin", "legalName",
                      "tradeName", "address1", "address2", "city", "pin", "postalCode", "accept"]:
            self.assertIn(field + "-error", self.page.locator(f"#shop-{field}").get_attribute("aria-describedby"))
        self.assertEqual(self.page.locator("#shop-status").get_attribute("aria-live"), "polite")
        for link in self.page.locator(".checkbox a").all():
            self.assertEqual(link.get_attribute("target"), "_blank")
            self.assertIn("noopener", link.get_attribute("rel"))

    def test_21_responsive_light_dark_and_all_result_states(self):
        for width in [360, 390, 768, 1280]:
            self.page.set_viewport_size({"width": width, "height": 900})
            for theme in ["light", "dark"]:
                self.context.add_init_script(f"localStorage.setItem('crator-site-theme', '{theme}')")
                for state in ["india", "international", "pending", "paid", "failed", "expired", "refunded"]:
                    with self.subTest(width=width, theme=theme, state=state):
                        if state in ["india", "international"]:
                            self.buy()
                            if state == "international":
                                self.page.get_by_label("Outside India", exact=True).check()
                            else:
                                self.page.get_by_label("India", exact=True).check()
                            expect(self.page.locator(".shop-inclusions")).to_have_attribute("open", "") if width > 860 else None
                        else:
                            self.done(state)
                        self.page.evaluate("theme=>document.documentElement.dataset.theme=theme", theme)
                        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
                        self.screenshot(f"{state}-{theme}-{width}")

    def test_27_summary_is_static_above_860_and_collapsed_on_mobile(self):
        for width in [861, 1280]:
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 900})
                self.buy()
                inclusions = self.page.locator(".shop-inclusions")
                summary = inclusions.locator("summary")
                title = inclusions.locator(".shop-inclusions-title")
                expect(inclusions).to_have_attribute("open", "")
                expect(summary).to_be_hidden()
                expect(summary.locator(".icon")).to_be_hidden()
                expect(title).to_be_visible()
                title.click()
                expect(inclusions).to_have_attribute("open", "")
                summary.evaluate("el => el.focus()")
                self.assertFalse(summary.evaluate("el => el === document.activeElement"))
        for width in [860, 390]:
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 900})
                self.buy()
                inclusions = self.page.locator(".shop-inclusions")
                summary = inclusions.locator("summary")
                self.assertFalse(inclusions.evaluate("el => el.open"))
                expect(summary).to_be_visible()
                expect(inclusions.locator(".shop-inclusions-title")).to_be_hidden()
                summary.focus()
                self.page.keyboard.press("Enter")
                expect(inclusions).to_have_attribute("open", "")
                self.page.keyboard.press("Space")
                self.assertFalse(inclusions.evaluate("el => el.open"))
        self.page.set_viewport_size({"width": 1280, "height": 900})
        expect(inclusions).to_have_attribute("open", "")
        expect(summary).to_be_hidden()

    def test_28_phone_examples_and_normalised_submission(self):
        for international, phones in [
            (False, ["98765 43210", "98765-43210", "98765.43210", "(98765)43210", "+91 (98765)-432.10"]),
            (True, ["+1 555 123 4567", "+1-555-123-4567", "+1.555.123.4567", "+1(555)1234567",
                    "+1 (555)-123.4567"]),
        ]:
            for phone in phones:
                with self.subTest(international=international, phone=phone):
                    self.buy()
                    self.fill(international=international)
                    example = "+1 555 123 4567" if international else "98765 43210"
                    expect(self.page.locator("#shop-phone")).to_have_attribute("placeholder", example)
                    expect(self.page.locator("#phone-help")).to_have_text(
                        "With country code, for example +1 555 123 4567" if international else "10-digit mobile number")
                    self.page.locator("#shop-phone").fill(phone)
                    expect(self.page.locator("#phone-error")).to_be_hidden()
                    self.submit()
                    self.wait_js("() => window.checkoutCalls?.length === 1")
                    expected = "+15551234567" if international else (
                        "+919876543210" if phone.startswith("+91") else "9876543210")
                    self.assertEqual(self.orders[-1]["phone"], expected)

    def test_29_email_limit_and_two_character_names(self):
        self.buy()
        self.fill()
        email = "x" * 64 + "@" + "y" * 31 + ".com"
        self.assertEqual(len(email), 100)
        self.page.locator("#shop-email").evaluate("""(el, value) => {
            el.value = value; el.dispatchEvent(new Event('input', {bubbles: true}));
        }""", "x" * 64 + "@" + "y" * 32 + ".com")
        expect(self.page.locator("#email-error")).to_have_text("Use an e-mail address with 100 characters or fewer.")
        self.submit()
        expect(self.page.locator("#shop-email")).to_be_focused()
        self.assertEqual(self.orders, [])
        self.page.locator("#shop-email").fill(email)
        expect(self.page.locator("#email-error")).to_be_hidden()
        for field in ["school", "name"]:
            for length in [80, 2]:
                self.page.locator(f"#shop-{field}").fill("x" * length)
                expect(self.page.locator(f"#{field}-error")).to_be_hidden()
        self.submit()
        self.wait_js("() => window.checkoutCalls?.length === 1")
        self.assertEqual(self.orders[0]["email"], email)
        self.assertEqual(self.orders[0]["name"], "xx")
        self.assertEqual(self.orders[0]["school"], "xx")

    def test_30_reference_font_and_paid_currency_labels(self):
        for state in ["pending", "paid", "failed", "expired", "refunded"]:
            with self.subTest(state=state):
                self.done(state)
                reference = self.page.locator(".shop-reference")
                expect(reference).to_have_text(ORDER)
                expect(reference.locator("..")).to_have_text("Order reference: " + ORDER)
                self.assertEqual(reference.evaluate("el => el.tagName"), "SPAN")
                self.assertEqual(reference.evaluate("el => getComputedStyle(el).fontFamily"),
                                 '"Geist Mono", ui-monospace, monospace')
                self.assertEqual(reference.locator("..").evaluate("el => getComputedStyle(el).fontFamily"),
                                 self.page.locator("body").evaluate("el => getComputedStyle(el).fontFamily"))
                if state == "paid":
                    expect(self.page.get_by_text("Paid ₹38,000.00", exact=True)).to_be_visible()
                    self.assertEqual(reference.evaluate("el => getComputedStyle(el).fontFamily"),
                                     self.page.locator(".shop-key").evaluate("el => getComputedStyle(el).fontFamily"))
        self.done("paid")
        self.status_data.update({"amount": "499.00", "currency": "USD"})
        self.page.reload()
        expect(self.page.get_by_text("Paid $499.00", exact=True)).to_be_visible()

    def check_unpaid_return(self, attempt, international=False):
        host = "sandbox" if MODE == "sandbox" else "api"
        target = f"https://{host}.cashfree.com/synthetic-bank"
        self.page.route(target, lambda route: route.fulfill(content_type="text/html", body="<p>Synthetic bank</p>"))
        self.page.unroute(SDK)
        redirect_stub = STUB.replace("return {};", f"window.location.assign('{target}'); return {{}};")
        self.page.route(SDK, lambda route: route.fulfill(content_type="text/javascript", body=redirect_stub))
        self.buy()
        self.fill(international=international)
        if not international:
            self.fill_invoice()
        saved = self.storage()["session"]["crator-shop-details"]
        self.submit()
        self.page.wait_for_url(target)
        clock_start = datetime(2026, 10, 17, tzinfo=timezone.utc)
        self.page.clock.install(time=clock_start)
        self.page.clock.pause_at(clock_start + timedelta(seconds=1))
        self.done("unpaid", attempt=attempt)
        result = self.page.locator(".shop-result")
        expect(result.locator("h2")).to_have_text("Payment not completed")
        message = ("The payment was cancelled before it finished, so no licence was issued." if attempt == "cancelled"
                   else "The payment didn't go through, so no licence was issued.")
        expect(result.get_by_text(message, exact=True)).to_be_visible()
        expect(result.get_by_text("If money was deducted, it is normally returned to you automatically. "
                                 "If you have any doubt, contact us with your order reference.", exact=True)).to_be_visible()
        self.assertEqual(result.locator(".shop-state-icon").inner_html(),
                         self.page.locator("#shop-icon-Info").inner_html())
        expect(result.locator(".shop-state-icon")).to_have_attribute("aria-hidden", "true")
        expect(result.locator(".shop-progress")).to_have_count(0)
        expect(result.locator(".shop-key")).to_have_count(0)
        reference = result.locator(".shop-reference")
        expect(reference.locator("..")).to_have_text("Order reference: " + ORDER)
        self.assertEqual(reference.evaluate("el => getComputedStyle(el).fontFamily"),
                         '"Geist Mono", ui-monospace, monospace')
        self.assertEqual(reference.locator("..").evaluate("el => getComputedStyle(el).fontFamily"),
                         self.page.locator("body").evaluate("el => getComputedStyle(el).fontFamily"))
        retry = result.get_by_role("link", name="Try again", exact=True)
        expect(retry).to_have_attribute("href", "/buy/")
        expect(retry).to_have_class("button")
        contact = result.get_by_role("link", name="Contact us", exact=True)
        expect(contact).to_have_attribute("href", "/contact/")
        expect(contact).to_have_class("button secondary")
        self.page.clock.run_for(360000)
        self.page.evaluate("""window.testHidden = true;
          Object.defineProperty(document, 'hidden', {configurable:true, get:()=>window.testHidden});
          document.dispatchEvent(new Event('visibilitychange'));
          window.testHidden = false; document.dispatchEvent(new Event('visibilitychange'));""")
        self.page.clock.run_for(10000)
        self.assertEqual(self.statuses, [{"order": ORDER, "token": TOKEN}])
        expect(result.locator("h2")).to_have_text("Payment not completed")
        self.assertEqual(self.storage()["session"]["crator-shop-details"], saved)
        self.assert_private_storage()
        retry.click()
        self.assertEqual(self.page.url, SITE + "/buy/")
        self.wait_js("document.querySelector('#shop-form').noValidate")
        for field, value in json.loads(saved).items():
            if field == "region":
                expect(self.page.locator(f'input[name=region][value="{value}"]')).to_be_checked()
            elif field == "hasGstin":
                self.assertEqual(self.page.locator("#shop-hasGstin").is_checked(), value)
            else:
                expect(self.page.locator(f"#shop-{field}")).to_have_value(value)
        expect(self.page.locator("#shop-accept")).not_to_be_checked()
        expect(self.page.locator("[data-pay]")).to_be_enabled()
        self.assertEqual(len(self.orders), 1)
        self.done("unpaid", attempt=attempt)
        expect(result.locator("h2")).to_have_text("Payment not completed")
        self.assertEqual(len(self.statuses), 2)
        if attempt == "unknown":
            self.status_data["status"] = "pending"
            self.page.reload()
            expect(result.locator("h2")).to_have_text("Confirming your payment…")
            self.assertEqual(len(self.statuses), 3)
        count = len(self.statuses)
        self.status_data.update({"status": "paid", "key": KEY, "paidAt": "2026-10-17T00:00:00Z"})
        self.page.reload()
        expect(result.locator("h2")).to_have_text("Payment confirmed")
        expect(result.locator(".shop-key")).to_have_text(KEY)
        self.assertEqual(len(self.statuses), count + 1)
        self.assertEqual(reference.evaluate("el => getComputedStyle(el).fontFamily"),
                         result.locator(".shop-key").evaluate("el => getComputedStyle(el).fontFamily"))
        self.assert_private_storage()

    def test_31_unpaid_cancelled_return_retry_and_reload_paid(self):
        self.check_unpaid_return("cancelled")

    def test_32_unpaid_failed_return_retry_and_reload_paid(self):
        self.check_unpaid_return("failed", international=True)

    def test_33_unpaid_unknown_attempt_and_reload_pending_or_paid(self):
        self.check_unpaid_return("unknown")

    def test_34_spinner_styles_are_allowed_only_on_buy(self):
        for uri in ["/buy/", "/buy/index.html", "/buy/done/", "/pricing/"]:
            with self.subTest(uri=uri):
                self.page.goto(SITE + uri)
                actual = self.page.evaluate("""values => {
                  const probe = document.createElement('div');
                  probe.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" style="' + values[0]
                    + '"><g style="' + values[1] + '"></g></svg><div style="position:fixed"></div>';
                  document.body.append(probe);
                  const position = getComputedStyle(probe.querySelector('svg')).position;
                  const margin = getComputedStyle(probe.querySelector('g')).marginLeft;
                  const rejected = getComputedStyle(probe.querySelector('div')).position;
                  probe.remove();
                  return {position, margin, rejected};
                }""", SPINNER_STYLES)
                allowed = uri in ["/buy/", "/buy/index.html"]
                self.assertEqual(actual, {"position": "absolute" if allowed else "static",
                                          "margin": "auto" if allowed else "0px", "rejected": "static"})

    def test_35_unpaid_screenshots_in_both_themes(self):
        for attempt in ["cancelled", "failed"]:
            for width in [1280, 390]:
                self.page.set_viewport_size({"width": width, "height": 900})
                for theme in ["light", "dark"]:
                    with self.subTest(attempt=attempt, width=width, theme=theme):
                        self.done("unpaid", attempt=attempt)
                        expect(self.page.locator(".shop-result h2")).to_have_text("Payment not completed")
                        self.page.evaluate("theme=>document.documentElement.dataset.theme=theme", theme)
                        self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
                        self.screenshot(f"done-unpaid-{attempt}-{theme}-{width}")


    def test_36_gstin_checkbox_required_fields_and_exact_b2c_body(self):
        self.buy()
        self.fill()
        invoice_fields = ["gstin", "legalName", "tradeName", "address1", "address2", "city", "pin"]
        required_fields = ["gstin", "legalName", "address1", "city", "pin"]
        for field in invoice_fields:
            expect(self.page.locator(f"#shop-{field}")).to_be_hidden()
            expect(self.page.locator(f"#shop-{field}")).to_be_disabled()
            self.assertFalse(self.page.locator(f"#shop-{field}").evaluate("el => el.required"))
        expect(self.page.locator("#shop-state")).to_be_visible()
        self.assertTrue(self.page.locator("#shop-state").evaluate("el => el.required"))
        self.page.get_by_label("My school or institution has a GSTIN", exact=True).check()
        for field in invoice_fields:
            expect(self.page.locator(f"#shop-{field}")).to_be_visible()
            expect(self.page.locator(f"#shop-{field}")).to_be_enabled()
            self.assertEqual(self.page.locator(f"#shop-{field}").evaluate("el => el.required"), field in required_fields)
        self.submit()
        expect(self.page.locator("#shop-gstin")).to_be_focused()
        for field in required_fields:
            expect(self.page.locator(f"#{field}-error")).to_be_visible()
        self.assertEqual(self.orders, [])
        self.fill_invoice()
        self.page.locator("#shop-gstin").fill("bad")
        self.page.locator("#shop-hasGstin").uncheck()
        for field in invoice_fields:
            expect(self.page.locator(f"#shop-{field}")).to_be_hidden()
            expect(self.page.locator(f"#shop-{field}")).to_be_disabled()
            expect(self.page.locator(f"#{field}-error")).to_be_hidden()
            self.assertFalse(self.page.locator(f"#shop-{field}").evaluate("el => el.required"))
        self.submit()
        self.wait_js("() => window.checkoutCalls?.length === 1")
        self.assertEqual(self.orders, [self.expected_order()])

    def test_37_international_address_required_and_exact_minimal_export_body(self):
        self.buy()
        self.fill()
        self.fill_invoice()
        self.page.get_by_label("Outside India", exact=True).check()
        self.fill(international=True)
        for field in ["gstin", "legalName", "tradeName", "pin"]:
            expect(self.page.locator(f"#shop-{field}")).to_be_hidden()
            expect(self.page.locator(f"#shop-{field}")).to_be_disabled()
        expect(self.page.get_by_role("group", name="Billing address", exact=True)).to_be_visible()
        expect(self.page.locator("#billing-help")).to_have_text("Shown on your invoice.")
        for field in ["address1", "city"]:
            self.page.locator(f"#shop-{field}").fill("")
            self.assertTrue(self.page.locator(f"#shop-{field}").evaluate("el => el.required"))
        self.submit()
        expect(self.page.locator("#shop-address1")).to_be_focused()
        expect(self.page.locator("#address1-error")).to_have_text("Enter your address line 1 using 3 to 100 characters.")
        expect(self.page.locator("#city-error")).to_have_text("Enter your city using 2 to 60 characters.")
        self.assertEqual(self.orders, [])
        self.page.locator("#shop-address1").fill("123 Synthetic Road")
        self.page.locator("#shop-city").fill("Example City")
        self.page.locator("#shop-address2").fill("   ")
        self.page.locator("#shop-postalCode").fill("   ")
        self.submit()
        self.wait_js("() => window.checkoutCalls?.length === 1")
        self.assertEqual(self.orders, [self.expected_order(international=True)])

    def test_38_invoice_length_control_pin_and_postal_messages(self):
        self.buy()
        self.fill()
        self.fill_invoice()
        for field, min_length, max_length, message in [
            ("legalName", 2, 100, "Enter your legal name using 2 to 100 characters."),
            ("tradeName", 0, 100, "Use up to 100 characters for the trade name, with no control characters."),
            ("address1", 3, 100, "Enter your address line 1 using 3 to 100 characters."),
            ("address2", 0, 100, "Use up to 100 characters for the address line 2, with no control characters."),
            ("city", 2, 60, "Enter your city using 2 to 60 characters."),
        ]:
            for value in (["x" * (min_length - 1)] if min_length else []) + ["x" * (max_length + 1), "abc\x00def"]:
                with self.subTest(field=field, length=len(value)):
                    self.page.locator(f"#shop-{field}").evaluate("""(el, value) => {
                        el.value = value; el.dispatchEvent(new Event('input', {bubbles: true}));
                    }""", value)
                    expect(self.page.locator(f"#{field}-error")).to_have_text(message)
                    expect(self.page.locator(f"#shop-{field}")).to_have_attribute("aria-invalid", "true")
                    self.submit()
                    self.assertEqual(self.orders, [])
            self.fill_invoice()
        for pin in ["", "012345", "12345", "12345X"]:
            self.page.locator("#shop-pin").fill(pin)
            expect(self.page.locator("#pin-error")).to_have_text("Enter the 6-digit PIN code.")
            self.submit()
            self.assertEqual(self.orders, [])
        self.page.locator("#shop-pin").fill("110001")
        expect(self.page.locator("#pin-error")).to_be_hidden()
        self.fill(international=True)
        for value in ["A", "A_B", "AB/12", "-AB", "A" * 13, "AB\x00CD"]:
            self.page.locator("#shop-postalCode").evaluate("""(el, value) => {
                el.value = value; el.dispatchEvent(new Event('input', {bubbles: true}));
            }""", value)
            expect(self.page.locator("#postalCode-error")).to_have_text(
                "Use 2 to 12 letters, numbers, spaces or hyphens for the postal code, starting with a letter or number.")
            self.submit()
            self.assertEqual(self.orders, [])
        self.page.locator("#shop-postalCode").fill("AB12 3-CD")
        expect(self.page.locator("#postalCode-error")).to_be_hidden()

    def test_39_invoice_checkbox_fields_and_export_restore_after_reload(self):
        self.buy()
        self.fill()
        self.fill_invoice()
        for region in ["india", "international", "india"]:
            self.page.get_by_label("India" if region == "india" else "Outside India", exact=True).check()
            if region == "international":
                self.fill(international=True)
                self.page.locator("#shop-postalCode").fill("AB12 3-CD")
            saved = json.loads(self.storage()["session"]["crator-shop-details"])
            self.page.reload()
            self.wait_js("document.querySelector('#shop-form').noValidate")
            self.assertTrue(saved["hasGstin"])
            expect(self.page.locator("#shop-hasGstin")).to_be_checked()
            for field, value in saved.items():
                if field not in ["hasGstin", "region"]:
                    expect(self.page.locator(f"#shop-{field}")).to_have_value(value)
            expect(self.page.locator(f'input[name=region][value="{region}"]')).to_be_checked()
            expect(self.page.locator("#shop-accept")).not_to_be_checked()
            self.assertNotIn("accepted", saved)
            self.assertNotIn("accept", saved)
            self.assert_private_storage()
            expect(self.page.locator("#shop-address1")).to_be_visible()
            expect(self.page.locator("#shop-gstin")).to_be_visible() if region == "india" else None
        self.page.locator("#shop-hasGstin").uncheck()
        self.page.reload()
        self.wait_js("document.querySelector('#shop-form').noValidate")
        expect(self.page.locator("#shop-hasGstin")).not_to_be_checked()
        expect(self.page.locator("#shop-address1")).to_be_hidden()
        self.page.locator("#shop-hasGstin").check()
        expect(self.page.locator("#shop-gstin")).to_have_value(synthetic_gstin())
        expect(self.page.locator("#shop-address1")).to_have_value("123 Synthetic Road")

    def test_40_invoice_screenshots(self):
        for international in [False, True]:
            for theme, width in [("dark", 1280), ("light", 390)]:
                with self.subTest(international=international, theme=theme, width=width):
                    self.page.set_viewport_size({"width": width, "height": 900})
                    self.buy()
                    self.page.get_by_label("India", exact=True).check()
                    self.fill()
                    self.fill_invoice()
                    if international:
                        self.fill(international=True)
                        self.page.locator("#shop-postalCode").fill("AB12 3-CD")
                    self.page.evaluate("theme=>document.documentElement.dataset.theme=theme", theme)
                    expect(self.page.locator("#shop-address1")).to_be_visible()
                    self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
                    self.page.evaluate("document.fonts.ready")
                    self.page.evaluate("window.scrollTo(0, 0)")
                    self.screenshot(f"{'international-address' if international else 'india-gstin'}-{theme}-{width}")


class PreviewHeaders(unittest.TestCase):
    def test_merge_detach_query_and_precise_paths(self):
        spec = importlib.util.spec_from_file_location("shop_preview", ROOT / "preview.py")
        preview = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(preview)
        source = (ROOT / "dist/_headers").read_text(encoding="utf-8")
        general = preview.asset_headers(source, "/")
        checkout = preview.asset_headers(source, "/buy/")
        self.assertEqual(checkout, preview.asset_headers(source, "/buy/index.html"))
        self.assertEqual(re.search(r"(?:^|; )style-src ([^;]+)", checkout["Content-Security-Policy"])[1],
                         SPINNER_STYLE_SRC)
        self.assertEqual(re.search(r"(?:^|; )style-src ([^;]+)", general["Content-Security-Policy"])[1], "'self'")
        self.assertNotIn("unsafe-inline", checkout["Content-Security-Policy"])
        for uri in ["/buy/done/", "/buy/done/index.html", "/buy/anything", "/pricing/", "/buy"]:
            self.assertEqual(preview.asset_headers(source, uri), general)
        self.assertNotIn(",", checkout["Content-Security-Policy"])
        merged = preview.asset_headers("/*\n  Test: first\n/special\n  Test: second\n  ! Test\n  Test: third\n", "/special")
        self.assertEqual(merged, {"Test": "third"})
        self.assertEqual(preview.asset_headers("/*\n  Test: first\n/a\n  Test: second\n", "/a"),
                         {"Test": "first, second"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    OUT = args.out.resolve()
    OUT.mkdir(parents=True, exist_ok=True)
    MODE = re.search(r'data-cashfree-mode="(sandbox|production)"',
                     (ROOT / "dist/buy/index.html").read_text(encoding="utf-8"))[1]
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(PreviewHeaders),
                                unittest.defaultTestLoader.loadTestsFromTestCase(ShopBrowser)])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    (OUT / "browser-results.json").write_text(json.dumps({"tests": result.testsRun,
        "failures": len(result.failures), "errors": len(result.errors), "screenshots": len(list(OUT.glob('*.png')))}, indent=2),
        encoding="utf-8")
    sys.exit(not result.wasSuccessful())
