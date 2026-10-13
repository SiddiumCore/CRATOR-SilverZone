"""The demo's contact form: required name, e-mail and mobile; optional GST and billing details (same rules as the server)."""

import pytest

from src.licensing.client import LicenceError
from src.licensing.contact import checked_contact
from telemetry_helpers import contact

BILLING = {"gstin": "07ABCDE1234F1Z5", "billingName": "TEST Trust", "billingAddress": "1 TEST Road\nNew Delhi 110001"}


def test_contact_fills_optional_details_and_keeps_billing_lines():
    assert checked_contact(contact()) == {**contact(), "gstin": "", "billingName": "", "billingAddress": ""}
    assert checked_contact({**contact(), **BILLING}) == {**contact(), **BILLING}


@pytest.mark.parametrize("change", [
    None, [], {}, {"name": ""}, {"name": "A"}, {"name": " TEST"}, {"name": "TEST\tPerson"}, {"name": "N" * 81},
    {"email": "person@school"}, {"email": "person school@test.in"}, {"phone": "12345"}, {"phone": "+91 98765 43210 ext"},
    {"phone": "1" * 16}, {"gstin": "07ABCDE1234F1A5"}, {"gstin": "07abcde1234f1z5"}, {"billingName": "TEST\tCo"},
    {"billingAddress": "A" * 301}, {"billingAddress": "Road\tTEST"}, {"school": "extra"}, {"name": 5},
])
def test_contact_refuses_missing_or_malformed_details(change):
    value = change if change is None or isinstance(change, list) else {**contact(), **change}
    if change == {}:
        value = {"email": "person@school.test", "phone": "+91 98765 43210"}
    with pytest.raises(LicenceError) as caught:
        checked_contact(value)
    assert caught.value.code == "bad_request"


def test_contact_counts_length_like_the_server():
    # One emoji is two UTF-16 units, as the server's JavaScript counts it.
    assert checked_contact({**contact(), "name": "N" * 78 + "\U0001F600"})["name"].endswith("\U0001F600")
    with pytest.raises(LicenceError):
        checked_contact({**contact(), "name": "N" * 79 + "\U0001F600"})
