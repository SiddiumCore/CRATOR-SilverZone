"""Capture every Phase 2 licence state against the real enforced review agent."""

import argparse
import hashlib
import json
import urllib.request
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright, expect

API = "http://127.0.0.1:18798"
UI = "http://127.0.0.1:18799/?agent=18798"
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
BODY = "0101010101010101010"
KEY = BODY + ALPHABET[hashlib.sha256(BODY.encode()).digest()[0] & 31]
ERRORS = ["bad_request", "key_format", "key_not_found", "key_paused", "key_revoked", "key_expired", "no_seats", "no_moves_left", "not_activated", "not_allowed", "demo_used_on_pc", "demo_ended", "no_scans_left", "count_too_large", "ticket_not_found", "ticket_mismatch", "seal_mismatch", "rate_limited", "payload_too_large", "server_error", "offline"]
REASONS = ["expired", "paused", "revoked", "wrong_pc", "clock_behind", "demo_ended", "demo_used_up", "bad_lease"]


def scene(state="paid", **kwargs):
    request = urllib.request.Request(API + "/_review_TEST/scene", data=json.dumps({"state": state, **kwargs}).encode(), headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(request, timeout=15))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    manifest, failures, page_errors = [], [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            for width, height in [(1440, 900), (1280, 720)]:
                for theme in ["light", "dark"]:
                    context = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1)
                    context.add_init_script("""(args) => {
                        localStorage.setItem('crator-theme', args.theme);
                        localStorage.setItem('crator-prefs-v2', JSON.stringify({inputDir:'D:\\\\Scans', outputDir:'D:\\\\Results', outputMode:'dated', handwriting:'off', handwritingRules:5}));
                    }""".replace("(args) =>", "const args = " + json.dumps({"theme": theme}) + "; (() =>") + ")();")
                    page = context.new_page()
                    page.set_default_timeout(12000)
                    page.on("pageerror", lambda error: page_errors.append(str(error)))

                    def protect_network(route):
                        url = route.request.url
                        if not url.startswith("http://127.0.0.1:"):
                            route.abort()
                        elif "/gemini/settings" in url:
                            route.fulfill(json={"configured": False, "source": "none", "model": "TEST", "configPath": "TEST"})
                        elif "/updater/" in url:
                            route.fulfill(json={"supported": False, "state": "idle"})
                        else:
                            route.continue_()
                    context.route("**/*", protect_network)
                    index = [0]

                    def load(state="paid", route="settings?section=licence", **kwargs):
                        result = scene(state, **kwargs)
                        index[0] += 1
                        page.goto(UI + f"&case={index[0]}#/" + route)
                        page.locator(".licence-banner, #licence-settings, .page-title").first.wait_for()
                        page.wait_for_timeout(500)
                        if route.startswith("settings"):
                            page.evaluate("document.querySelector('#licence-settings')?.scrollIntoView()")
                        page.wait_for_timeout(350)
                        return result

                    def capture(name):
                        page.mouse.move(2, height - 2)
                        page.wait_for_timeout(400)
                        issues = page.evaluate("""() => {
                            const issues=[];
                            if(document.documentElement.scrollWidth > innerWidth+1) issues.push('page horizontal overflow');
                            for(const dialog of document.querySelectorAll('.dialog')) {
                                const r=dialog.getBoundingClientRect();
                                if(r.left<0 || r.top<0 || r.right>innerWidth+1 || r.bottom>innerHeight+1) issues.push('dialog outside viewport');
                                const body=dialog.querySelector('.dialog-body');
                                if(body && body.scrollWidth>body.clientWidth+1) issues.push('dialog horizontal overflow');
                            }
                            const banner=document.querySelector('.licence-banner'), page=document.querySelector('.main > .page');
                            if(banner && page && banner.getBoundingClientRect().bottom>page.getBoundingClientRect().top+1) issues.push('banner covers page');
                            for(const el of document.querySelectorAll('#licence-settings dd, .licence-banner span, .dialog .field-error')) {
                                if(el.scrollWidth>el.clientWidth+1) issues.push('licence text overflow');
                            }
                            return issues;
                        }""")
                        filename = f"{name}_{width}x{height}_{theme}.png"
                        page.screenshot(path=str(args.out / filename))
                        manifest.append({"file": filename, "issues": issues})
                        if issues:
                            failures.append({"file": filename, "issues": issues})

                    def keyboard_and_escape():
                        dialog = page.get_by_role("dialog")
                        expect(dialog).to_be_visible()
                        controls = dialog.locator("button:not([disabled]), input:not([hidden]), textarea, a[href]")
                        visible = [controls.nth(i) for i in range(controls.count()) if controls.nth(i).is_visible()]
                        visible[-1].focus()
                        page.keyboard.press("Tab")
                        assert page.evaluate("document.querySelector('.dialog').contains(document.activeElement)")
                        visible[0].focus()
                        page.keyboard.press("Shift+Tab")
                        assert page.evaluate("document.querySelector('.dialog').contains(document.activeElement)")
                        page.keyboard.press("Escape")
                        expect(dialog).to_have_count(0)

                    load("unlicensed")
                    expect(page.locator("#licence-key")).to_be_focused()
                    capture("activation_empty")
                    page.locator("#licence-key").fill("CRTR-00000-00000-00000-00000")
                    page.get_by_role("button", name="Activate", exact=True).click()
                    expect(page.get_by_text("This key has a typo — please check it.", exact=True)).to_be_visible()
                    capture("activation_typo")
                    keyboard_and_escape()

                    for error in ERRORS:
                        load("unlicensed", error=error)
                        page.locator("#licence-key").fill(KEY)
                        with page.expect_response("**/api/licence/activate"):
                            page.get_by_role("button", name="Activate", exact=True).click()
                        page.locator(".dialog .field-error").wait_for()
                        capture("activation_error_" + error)
                    load("not_connected")
                    capture("activation_not_connected")

                    load("unlicensed")
                    page.get_by_role("button", name="Look around first", exact=True).click()
                    expect(page.locator(".licence-banner")).to_contain_text("Not activated")
                    capture("look_around_readonly")
                    load("demo")
                    capture("settings_demo")
                    page.goto(UI + "#/process")
                    page.locator(".licence-banner").wait_for()
                    capture("banner_demo")
                    load("renewal", route="process")
                    capture("banner_renewal")
                    for reason in REASONS:
                        load(reason, route="process")
                        expect(page.locator(".licence-banner")).to_have_count(1)
                        capture("readonly_" + reason)

                    load("paid")
                    expect(page.locator("#licence-settings")).to_contain_text("1 / 1")
                    capture("settings_paid")
                    page.get_by_role("button", name="Move this licence to another PC", exact=True).click()
                    expect(page.get_by_role("dialog")).to_contain_text("Moves left this year: 2")
                    expect(page.get_by_role("dialog")).to_contain_text("PCs used / allowed: 1 / 1")
                    capture("move_dialog")
                    keyboard_and_escape()
                    load("old")
                    expect(page.locator("#licence-settings")).to_contain_text("— / 1")
                    capture("settings_old_lease")
                    page.get_by_role("button", name="Move this licence to another PC", exact=True).click()
                    capture("move_dialog_old_lease")
                    keyboard_and_escape()

                    load("paid")
                    page.get_by_role("button", name="This PC has no internet", exact=True).click()
                    assert "•••••" in page.locator("#offline-licence-key").input_value()
                    capture("offline_key_stored")
                    page.get_by_role("button", name="Create activation link", exact=True).click()
                    expect(page.get_by_role("img", name="Offline activation link")).to_be_visible()
                    expect(page.get_by_role("dialog")).to_contain_text("Scan this code with a phone that has internet.")
                    capture("offline_qr")
                    page.get_by_role("button", name="Load a licence file", exact=True).last.scroll_into_view_if_needed()
                    capture("offline_qr_file_button")
                    keyboard_and_escape()

                    load("unlicensed")
                    page.get_by_role("button", name="No internet on this PC?", exact=True).click()
                    expect(page.locator("#offline-licence-key")).to_have_value("")
                    capture("offline_key_empty")
                    page.locator("#offline-licence-key").fill("CRTR-00000-00000-00000-00000")
                    page.get_by_role("button", name="Create activation link", exact=True).click()
                    expect(page.get_by_text("This key has a typo — please check it.", exact=True)).to_be_visible()
                    capture("offline_key_typo")
                    page.locator("#offline-licence-key").fill(KEY)
                    page.get_by_role("button", name="Create activation link", exact=True).click()
                    expect(page.get_by_role("img", name="Offline activation link")).to_be_visible()
                    capture("offline_qr_new_key")
                    page.keyboard.press("Escape")

                    load("offline_unavailable")
                    page.get_by_role("button", name="This PC has no internet", exact=True).click()
                    page.get_by_role("button", name="Create activation link", exact=True).click()
                    expect(page.get_by_text("Offline activation is not available yet.", exact=True)).to_be_visible()
                    capture("offline_unavailable")
                    keyboard_and_escape()

                    load("paid")
                    page.locator("#licence-settings input[type=file]").set_input_files({"name": "CRATOR.licence", "mimeType": "application/json", "buffer": urllib.request.urlopen(API + "/_review_TEST/file").read()})
                    expect(page.get_by_text("Licence file loaded", exact=True)).to_be_visible()
                    capture("licence_file_loaded_ok")
                    page.locator("#licence-settings input[type=file]").set_input_files({"name": "bad_TEST.licence", "mimeType": "application/json", "buffer": b"garbage"})
                    expect(page.get_by_text("Licence file could not be loaded", exact=True)).to_be_visible()
                    capture("licence_file_error")
                    load("offline")
                    capture("settings_offline_file")

                    result = load("unlicensed", route="process")
                    page.get_by_role("button", name="Look around first", exact=True).click()
                    button = page.get_by_role("button", name="Start processing", exact=True)
                    if button.count() == 0:
                        button = page.get_by_role("button", name="Start", exact=True)
                    expect(button).to_be_enabled()
                    with page.expect_response("**/session/*/run"):
                        button.click()
                    expect(page.get_by_role("dialog")).to_contain_text("Enter your licence")
                    capture("blocked_batch_start")
                    page.get_by_role("dialog").get_by_role("button", name="Open licence settings", exact=True).click()
                    expect(page.locator("#licence-settings")).to_be_visible()

                    result = load("paused", route="evaluate?dir=" + quote(result["batch"], safe=""))
                    button = page.get_by_role("button", name="Grade", exact=True).first
                    expect(button).to_be_enabled()
                    with page.expect_response("**/api/eval/run"):
                        button.click()
                    expect(page.get_by_role("dialog")).to_contain_text("paused")
                    capture("blocked_evaluation")
                    keyboard_and_escape()
                    context.close()
                    print(f"Captured {width}x{height} {theme}: {len(manifest)} screenshots total", flush=True)
        finally:
            browser.close()
    result = {"screenshots": manifest, "layoutFailures": failures, "pageErrors": page_errors}
    (args.out / "browser_results_TEST.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"{len(manifest)} screenshots; {len(failures)} layout failures; {len(page_errors)} page errors")
    assert not failures and not page_errors, result


if __name__ == "__main__":
    main()
