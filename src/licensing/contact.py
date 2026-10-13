"""The free demo's contact form, checked before it is sent; the licence server applies the same rules (contact.ts).

Name, e-mail and mobile number are required; GST and billing details are optional.
"""

import re

from .client import LicenceError

LIMITS = {"name": 80, "email": 254, "phone": 40, "gstin": 15, "billingName": 80, "billingAddress": 300}
REQUIRED = {"name", "email", "phone"}
EMAIL = re.compile(r'[^\s@<>()",;:]+@[^\s@<>()",;:]+\.[^\s@<>()",;:]{2,}')
PHONE = re.compile(r"\+?[0-9][0-9 ()-]*[0-9]")
GSTIN = re.compile(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]")
CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\ud800-\udfff]")
CONTROL_EXCEPT_NEWLINE = re.compile("[\x00-\x09\x0b-\x1f\x7f-\x9f\ud800-\udfff]")


def checked_contact(value):
    if not isinstance(value, dict) or not REQUIRED <= set(value) <= set(LIMITS):
        raise LicenceError("bad_request")
    contact = {}
    for field, limit in LIMITS.items():
        text = value.get(field, "")
        unsafe = CONTROL_EXCEPT_NEWLINE if field == "billingAddress" else CONTROL
        # Lengths are counted as the server counts them (UTF-16 units).
        if (not isinstance(text, str) or len(text.encode("utf-16-le", errors="surrogatepass")) // 2 > limit
                or text != text.strip() or unsafe.search(text)):
            raise LicenceError("bad_request")
        contact[field] = text
    digits = sum(char.isdigit() for char in contact["phone"])
    if (len(contact["name"]) < 2 or not EMAIL.fullmatch(contact["email"]) or not PHONE.fullmatch(contact["phone"])
            or not 7 <= digits <= 15 or (contact["gstin"] and not GSTIN.fullmatch(contact["gstin"]))):
        raise LicenceError("bad_request")
    return contact
