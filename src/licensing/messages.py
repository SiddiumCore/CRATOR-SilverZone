"""Safe wording shared by local API errors and runner refusals."""

MESSAGES = {
    "tampered": "This copy of CRATOR has been changed or damaged. Download it again.",
    "integrity_checking": "CRATOR is still checking this copy. Try starting the batch again in a moment.",
    "terms_required": "Please agree to the current Terms of use and Privacy policy before scanning. Your results stay usable.",
    "statistics_required": "Usage statistics are required during the demo. Contact us for a trial without them.",
    "template_activation": "Activate CRATOR or a demo to save templates.",
    "template_export_demo": "Exporting templates needs a full licence.",
    "demo_offline": "The demo needs the internet to start a batch. Connect for a minute (a phone hotspot works) and try again.",
    "demo_ticket_required": "Start this demo batch from CRATOR so it can prepare the scans.",
    "demo_ticket_invalid": "This batch could not be checked. Start the batch again in CRATOR.",
    "demo_clock_ahead": (
        "The date or time on this PC is ahead of the real time. Correct it, then start the batch again. "
        "The scans reserved for this batch go back to your demo."
    ),
    "demo_ticket_reused": "This batch has already been read. Start a new batch in CRATOR.",
    "demo_folder_changed": "The folder changed after the batch was prepared. Start the batch again.",
    "demo_seal_pending": "This batch is waiting to be confirmed with the CRATOR server. Connect to the internet and try again.",
    "demo_seal_failed": (
        "This batch could not be confirmed. Contact CRATOR support, or use a full licence to evaluate it."
    ),
    "demo_batch_invalid": "This batch was not read by CRATOR on this PC, so the demo cannot evaluate it.",
    "demo_not_enough": "Choose a smaller folder for the scans left in your demo.",
    "update_not_covered": (
        "This version of CRATOR needs an updates renewal. Your licence covers versions released "
        "until {date}. Install a covered version or renew your updates."
    ),
    "unlicensed": "Start a free demo or enter your licence key to start scanning.",
    "checking": "CRATOR is checking your licence. Try again in a moment.",
    "expired": "Connect to the internet and refresh your licence, or load a new licence file.",
    "paused": "This licence is paused. Contact CRATOR support to start scanning again.",
    "revoked": "This licence has been cancelled. Contact CRATOR support or use a different key.",
    "wrong_pc": "This licence file belongs to another PC. Activate your key on this PC.",
    "clock_behind": "Your PC's date looks wrong. Correct it, or connect to the internet once.",
    "demo_ended": "This demo has ended. Buy CRATOR or enter a full licence key.",
    "demo_used_up": "This demo has no scans left. Buy CRATOR or enter a full licence key.",
    "not_connected": "This copy of CRATOR is not connected to a licence server yet.",
    "bad_lease": "The licence file could not be checked. Load it again or activate your key.",
    "key_format": "This key has a typo — please check it.",
    "key_not_found": "This key was not found. Check it or contact CRATOR support.",
    "key_paused": "This licence is paused. Contact CRATOR support.",
    "key_revoked": "This licence has been cancelled. Contact CRATOR support.",
    "key_expired": "This licence has ended. Contact CRATOR support or use a different key.",
    "release_first": (
        "This licence is active on another PC. On that PC, open Settings → Licence → Move this licence to "
        "another PC, then activate here. If that PC no longer works, contact us."
    ),
    "no_seats": "This key is already used on another PC. Move it here?",
    "no_moves_left": "No moves are left this year. Contact CRATOR support.",
    "not_activated": "Activate this key on this PC first.",
    "not_allowed": "This action needs a full licence. Use a full licence key.",
    "demo_used_on_pc": "This PC has already used its free demo. Buy CRATOR or contact us if you need more time.",
    "demo_busy": "Free demos are busy right now. Please try again later, or contact us.",
    "no_scans_left": "This demo has no scans left. Use a full licence key.",
    "offline": "No internet — connect for a minute (a phone hotspot works) or use a licence file.",
    "rate_limited": "Please wait a little before trying again.",
    "payload_too_large": "The licence file is too large. Choose the downloaded licence file.",
    "bad_request": "That request could not be read. Check the details and try again.",
    "server_error": "CRATOR could not complete this request. Try again in a minute.",
    "disabled": "Development build",
}


def message(code: str, updates_until: int | None = None) -> str:
    text = MESSAGES.get(code, MESSAGES["server_error"])
    if code == "tampered":
        from .config import site_base

        site = site_base()
        if site:
            return "This copy of CRATOR has been changed or damaged. Download it again from " + site + "."
    if code == "update_not_covered":
        from .update_entitlement import covered_until_text

        date = covered_until_text(updates_until)
        if date is None:
            return ("This version of CRATOR needs an updates plan. Your licence does not include paid updates. "
                    "Install a covered version or contact CRATOR.")
        return text.format(date=date)
    return text
