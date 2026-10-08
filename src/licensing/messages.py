"""Safe wording shared by local API errors and runner refusals."""

MESSAGES = {
    "unlicensed": "Enter your licence or demo key to start scanning.",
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
    "no_seats": "This key is already used on another PC. Move it here?",
    "no_moves_left": "No moves are left this year. Contact CRATOR support.",
    "not_activated": "Activate this key on this PC first.",
    "not_allowed": "This action needs a full licence. Use a full licence key.",
    "demo_used_on_pc": "This PC already used a demo. Use a full licence key.",
    "no_scans_left": "This demo has no scans left. Use a full licence key.",
    "offline": "No internet — connect for a minute (a phone hotspot works) or use a licence file.",
    "rate_limited": "Please wait a little before trying again.",
    "payload_too_large": "The licence file is too large. Choose the downloaded licence file.",
    "bad_request": "That request could not be read. Check the details and try again.",
    "server_error": "CRATOR could not complete this request. Try again in a minute.",
    "disabled": "Development build",
}


def message(code: str) -> str:
    return MESSAGES.get(code, MESSAGES["server_error"])
