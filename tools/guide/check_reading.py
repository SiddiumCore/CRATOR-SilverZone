"""Headless Edge checks against the synthetic Guide demo and the running dev agent/Vite.

Uses the same CRATOR_GUIDE_* folders and ports as the screenshot tools.
Run with conda omr Python; it never opens a desktop window or reads real sheets.
"""
import re

from playwright.sync_api import expect

from common import SCANS_EXAM, DEMO, goto, prefs, session, wait_images


def check_words(section):
    text = section.inner_text()
    descriptions = section.locator("[alt], [data-tip], [data-tip-desc], [aria-label]").evaluate_all(
        "nodes => nodes.flatMap(node => ['alt', 'data-tip', 'data-tip-desc', 'aria-label'].map(name => node.getAttribute(name) || '')).join(' ')"
    )
    assert not re.search(r"\b[A-D]\b", text + descriptions), text
    assert not re.search(r"\b(ring|column|print|threshold|spills)\b", text + descriptions, re.I), text
    assert section.locator(".mark-outcome").count() == 19
    assert set(section.locator(".mark-outcome").all_inner_texts()) <= {"Counted", "Left out", "Shown to you"}
    expect(section.locator(".light-marks figcaption")).to_have_text("Counts 7 of these 13 example marks.")
    expect(section.locator(".second-mark figcaption")).to_have_text("Shows you 3 of these 6 examples.")


def process_and_test():
    storage = {"crator-prefs-v2": prefs(inputDir=SCANS_EXAM, handwriting="off")}
    with session(channel="msedge", height=1180, storage=storage) as page:
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        goto(page, "#/process")
        section = page.locator(".process-template .reading-settings")
        toggle = section.get_by_role("button", name="How marks are read", exact=True)
        expect(toggle).to_have_attribute("aria-expanded", "false")
        expect(section.locator(".reading-body")).to_be_hidden()
        expect(section.locator(".reading-summary")).to_have_text("Light marks: Standard · Second mark: Flag if strong")
        toggle.focus()
        page.keyboard.press("Enter")
        expect(toggle).to_have_attribute("aria-expanded", "true")
        expect(section.locator(".reading-body")).to_be_visible()
        wait_images(page)
        check_words(section)
        page.reload()
        expect(toggle).to_have_attribute("aria-expanded", "true")
        toggle.click()
        page.reload()
        expect(toggle).to_have_attribute("aria-expanded", "false")
        page.get_by_role("button", name="Test on samples", exact=True).click()
        page.get_by_role("button", name="Run test", exact=True).click()
        dialog = page.locator(".dialog")
        expect(dialog.locator(".test-item").first).to_be_visible(timeout=60000)
        reading = dialog.locator(".reading-settings")
        expect(reading.locator(".reading-toggle")).to_have_attribute("aria-expanded", "false")
        reading.locator(".reading-toggle").click()
        expect(toggle).to_have_attribute("aria-expanded", "true")
        check_words(reading)
        with page.expect_response(lambda response: "/api/templates/test" in response.url and response.request.method == "POST") as tested:
            reading.get_by_role("button", name="Always flag", exact=True).click()
        assert tested.value.request.post_data_json["calibration"]["secondMark"] == "always"
        expect(reading.locator(".second-mark figcaption")).to_have_text("Shows you 6 of these 6 examples.")
        expect(dialog.get_by_role("button", name="Save calibration", exact=True)).to_be_visible()
        dialog.get_by_role("button", name="Save calibration", exact=True).click()
        expect(dialog.get_by_role("button", name="Save calibration", exact=True)).to_have_count(0)
        reading.locator(".reading-toggle").click()
        expect(reading.locator(".reading-summary")).to_have_text("Light marks: Standard · Second mark: Always flag")
        expect(section.locator(".reading-summary")).to_have_text("Light marks: Standard · Second mark: Always flag")
        # Calibration defaults include Second mark and can be undone/discarded.
        dialog.get_by_role("button", name="Use defaults", exact=True).click()
        expect(reading.locator(".reading-summary")).to_have_text("Light marks: Standard · Second mark: Flag if strong")
        dialog.get_by_role("button", name="Save calibration", exact=True).click()
        expect(dialog.get_by_role("button", name="Save calibration", exact=True)).to_have_count(0)
        dialog.get_by_role("button", name="Close", exact=True).first.click()
        toggle.click()
        section.get_by_role("button", name="Sensitive", exact=True).click()
        expect(section.locator("[role=status]")).to_have_text("Saved")
        expect(section.locator(".light-marks figcaption")).to_have_text("Counts 9 of these 13 example marks.")
        toggle.click()
        expect(section.locator(".reading-summary")).to_have_text("Light marks: Sensitive · Second mark: Flag if strong")
        section.get_by_role("button", name="Use defaults", exact=True).click()
        expect(section.locator(".reading-summary")).to_have_text("Light marks: Standard · Second mark: Flag if strong")

        # The same profile carries the preference into the drawer, using a synthetic scan.
        goto(page, "#/templates/draw")
        page.set_input_files("input[type=file]", str(DEMO / "scans" / "Final Exam 2026 - Class 10" / "EXAM_002.jpg"))
        expect(page.locator("img[alt='Aligned sheet']")).to_be_visible(timeout=60000)
        page.get_by_role("button", name="Start drawing", exact=True).click()
        expect(page.locator(".ed-stage")).to_be_visible(timeout=30000)
        drawer = page.locator(".inspector-section .reading-settings")
        expect(drawer.locator(".reading-toggle")).to_have_attribute("aria-expanded", "false")
        expect(drawer.locator(".reading-summary")).to_have_text("Light marks: Standard · Second mark: Flag if strong")
        drawer.locator(".reading-toggle").click()
        check_words(drawer)
        drawer.get_by_role("button", name="Ignore it", exact=True).click()
        expect(drawer.locator(".second-mark figcaption")).to_have_text("Shows you 2 of these 6 examples.")
        drawer.locator(".reading-toggle").click()
        expect(drawer.locator(".reading-summary")).to_have_text("Light marks: Standard · Second mark: Ignore it")
        assert not errors, errors
    print("PASS: Process, test dialog and drawer; keyboard toggle, reload, shared state, summary, words, live counts and calibration save/defaults")


def blocked_storage():
    with session(channel="msedge", storage={"crator-prefs-v2": prefs()}) as page:
        page.context.add_init_script("""
            Object.defineProperty(window, 'localStorage', { get() { throw new Error('Storage blocked'); } });
        """)
        goto(page, "#/process")
        toggle = page.locator(".reading-toggle")
        expect(toggle).to_have_attribute("aria-expanded", "false")
        toggle.click()
        expect(toggle).to_have_attribute("aria-expanded", "true")
        toggle.click()
        expect(toggle).to_have_attribute("aria-expanded", "false")
    print("PASS: disclosure opens and closes with localStorage unavailable")


if __name__ == "__main__":
    process_and_test()
    blocked_storage()
