"""An e-mail address as AI gave it, tidied (src/generic/value_checks.py, ADR-062).

Owner, 14 November 2026: "Yes remove spaces, you can also clean the data. yes write gmail.com", limited to what was
measured on 1,507 real AI answers to make no address wrong: spaces taken out when one address in form with one @
remains; dots and dashes cut from the ends; a misspelt gmail domain written gmail.com. AI's own reading is kept in the
row beside it (``aiRead``) and shown on Results ("As read by the AI"); for the unsure pass, a Google batch, AI read at
once and the drawer's Test alike.

Invented names and addresses only (checked against the owner's readings with the scratchpad's names_check.py).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from src.generic.value_checks import GMAIL, PROVIDERS, gmail_domain, is_email, keep_ai_reading, tidy_email, tidy_emails


# ---------------------------------------------------------------- spaces


@pytest.mark.parametrize("value,expected", [
    ("velmora quist@gmail.com", "velmoraquist@gmail.com"),
    ("Velmora Quist 88 @ gmail . com", "VelmoraQuist88@gmail.com"),
    ("dorsk.unvel @yahoo.co.in", "dorsk.unvel@yahoo.co.in"),
    ("quintavel99@ gmail.com", "quintavel99@gmail.com"),
    ("velmoraquist@gmail.com", "velmoraquist@gmail.com"),       # nothing to do
])
def test_spaces_are_taken_out_when_one_address_remains(value, expected):
    assert tidy_email(value) == expected


@pytest.mark.parametrize("value", [
    "velmora@gmail.com OR quist@gmail.com",      # two addresses
    "velmora@gmail.com quist@yahoo.com",
    "dorsk@gmail.com (old one)",                  # an address and a note
    "Velmora Quist",                              # words, no address
    "velmora quist gmail.com",                    # no @
    "velmora @ quist @ gmail.com",                # two @
    "Velmora@j quist",                            # not in form once joined
])
def test_otherwise_the_value_stays_exactly_as_ai_gave_it(value):
    assert tidy_email(value) == value


@pytest.mark.parametrize("value", ["", "-", "—", "- -", "NA", "nil", "_velmora@gmail.com"])
def test_a_blank_a_dash_or_none_and_an_underscore_stay(value):
    assert tidy_email(value) == value


# ---------------------------------------------------------------- the ends


@pytest.mark.parametrize("value,expected", [
    ("velmora@gmail.com.", "velmora@gmail.com"),
    ("-velmora@gmail.com-", "velmora@gmail.com"),
    ("velmora@gmail..", "velmora@gmail"),          # still not an address: the check lists it, as before
    ("..velmora@gmail.com", "velmora@gmail.com"),
])
def test_dots_and_dashes_are_cut_from_the_ends(value, expected):
    assert tidy_email(value) == expected


# ---------------------------------------------------------------- gmail.com


@pytest.mark.parametrize("domain", [
    "gamil.com", "gmial.com", "gimal.com", "gmal.com", "g-mail.com", "g.mail.com", "gmail.comm", "gmai.com",
    "gimail.com", "gamail.com", "gmeil.com", "gomil.com", "gmail.con", "GAMIL.COM", "G.Mail.com",
])
def test_a_misspelt_gmail_is_written_gmail_com(domain):
    assert gmail_domain(domain)
    assert tidy_email(f"Velmora88@{domain}") == f"Velmora88@{GMAIL}"


@pytest.mark.parametrize("domain", [
    "gmail.com", "GMAIL.COM",                                  # already gmail.com (its capitals are left)
    "email.com", "mail.com", "ymail.com", "gmx.com",           # real providers one or two letters away
    "yahoo.co.uk", "yahoo.co.in", "yahoo.in", "yahoo.com", "hotmail.com", "hotmial.com", "outlook.con", "rediffmail.com",
    "80gmail.com", "gmail80.com", "g2mail.com",                # digits: they belong to the name, or it is not gmail
    "quintavel-school.edu.in", "dorsk.org", "gm.com",          # a school's own domain, other domains
    "gmail", "gmail.co.in",
])
def test_no_other_domain_is_ever_changed(domain):
    assert not gmail_domain(domain)
    assert tidy_email(f"velmora@{domain}") == f"velmora@{domain}"


def test_the_providers_are_the_offline_readers():
    hl = pytest.importorskip("src.generic.handwriting_local")
    assert PROVIDERS == hl.KNOWN_DOMAINS


def test_all_three_together():
    assert tidy_email("Velmora Quist 88 @ gamil.com.") == "VelmoraQuist88@gmail.com"
    assert tidy_email("velmora@80gmail.com.") == "velmora@80gmail.com"
    assert is_email(tidy_email("dorsk unvel@g-mail.com"))


# ---------------------------------------------------------------- AI's own reading is kept


def test_ai_reading_is_kept_beside_the_tidied_value_and_dropped_when_asked_again_unchanged():
    row = {}
    answer = {"Email_ID": "velmora quist@gamil.com", "Mobile_Number": "9123 450 987", "Parent_Name": "Velmora Quist"}
    values = tidy_emails(answer, ["Email_ID"])
    assert values == {**answer, "Email_ID": "velmoraquist@gmail.com"}  # only the e-mail value: never a mobile number
    keep_ai_reading(row, answer, values, list(answer))
    assert row["aiRead"] == {"Email_ID": "velmora quist@gamil.com"}
    keep_ai_reading(row, {"Parent_Name": "Velmora Quist"}, {"Parent_Name": "Velmora Quist"}, ["Parent_Name"])
    assert row["aiRead"] == {"Email_ID": "velmora quist@gamil.com"}  # not asked: kept
    keep_ai_reading(row, {"Email_ID": "velmora@gmail.com"}, {"Email_ID": "velmora@gmail.com"}, ["Email_ID"])
    assert "aiRead" not in row


def test_the_merge_tidies_only_asked_e_mail_values_and_twice_gives_the_same():
    from src.generic.handwriting import merge_ai_answer

    row = {"path": "S0.jpg", "values": {"Email_ID": "velnora", "Mobile_Number": "912345", "Parent_Name": "Velmora"},
           "uncertain": ["Email_ID"], "crossed": [], "error": ""}
    answer = {"Email_ID": "velmora quist@gamil.com", "Mobile_Number": "9123 450 987", "Parent_Name": "Velmora Quist"}
    merge_ai_answer(row, dict(answer), [], list(answer), {"Email_ID"}, (), ["Mobile_Number"], None, ["Email_ID"])
    first = json.loads(json.dumps(row))
    assert row["values"] == {"Email_ID": "velmoraquist@gmail.com", "Mobile_Number": "9123 450 987", "Parent_Name": "Velmora Quist"}
    assert row["aiRead"] == {"Email_ID": "velmora quist@gamil.com"}
    merge_ai_answer(row, dict(answer), [], list(answer), {"Email_ID"}, (), ["Mobile_Number"], None, ["Email_ID"])
    assert row == first
    # A template whose e-mail value has no kind of text E-mail address: AI's reading as it came.
    plain = {"path": "S0.jpg", "values": {}, "uncertain": [], "crossed": [], "error": ""}
    merge_ai_answer(plain, dict(answer), [], list(answer), set(), ())
    assert plain["values"]["Email_ID"] == answer["Email_ID"] and "aiRead" not in plain


def test_the_record_shows_ai_reading_on_the_sheet(tmp_path):
    from src.generic import overlay, runstore
    from test_name_hint import _seed

    out = _seed(tmp_path, [{"values": {"Parent_Name": "Velmora Quist", "Mobile_Number": "9123450987", "Email_ID": "velmoraquist@gmail.com"},
                            "aiRead": {"Email_ID": "velmora quist@gamil.com"}}])
    _summary, sheets = runstore.load_run(out)
    assert sheets[0]["aiRead"] == {"Email_ID": "velmora quist@gamil.com"} and sheets[0]["issues"] == [] and sheets[0]["status"] == "ok"
    assert list(overlay.iter_sheets(out))[0]["aiRead"] == sheets[0]["aiRead"]


# ---------------------------------------------------------------- AI read at once, and the drawer's Test, alike


class FakeAI:
    answer = {"Parent_Name": "Velmora Quist", "Mobile_No": "9123450987", "Email": "velmora quist 88 @ gamil.com.", "Whatsapp_Username": ""}

    def extract(self, crops):
        return dict(self.answer), []


def _olympiad(tmp_path):
    root = Path(__file__).resolve().parents[1]
    folder = tmp_path / "template"
    shutil.copytree(root / "templates" / "library" / "olympiad-50", folder)
    document = json.loads((folder / "template.json").read_text(encoding="utf-8"))
    document["crator"].pop("builtin", None)
    zone = next(z for z in document["crator"]["zones"] if z.get("id") == "hw_contact")
    next(o for o in zone["outputs"] if o["name"] == "Email")["charset"] = "email"
    (folder / "template.json").write_text(json.dumps(document), encoding="utf-8")
    sheets = tmp_path / "sheets"
    sheets.mkdir()
    shutil.copy(root / "inputs" / "Input_1.jpeg", sheets / "s01.jpeg")
    return folder / "template.json", sheets, document


def test_ai_read_at_once_and_the_drawers_test_tidy_alike(tmp_path):
    from src.generic import handwriting as hw, review
    from src.generic.fields import compile_template

    template, sheets, document = _olympiad(tmp_path)
    result = hw.run_handwriting_extraction(sheets, tmp_path / "out", template, info_threads=1, extractor=FakeAI(), local_processes=0)
    assert result["failed"] == 0
    row = json.loads((tmp_path / "out" / hw.FINAL_FILE).read_text(encoding="utf-8").splitlines()[0])
    assert row["values"]["Email"] == "velmoraquist88@gmail.com" and row["aiRead"] == {"Email": FakeAI.answer["Email"]}
    assert row["values"]["Mobile_No"] == "9123450987"

    meta = compile_template(document)["crator"]
    page = document["pageDimensions"]
    record = {"path": str(sheets / "s01.jpeg"), "M": [1, 0, 0, 0, 1, 0, 0, 0, 1], "values": {}, "issues": [], "status": "ok"}
    review.read_test_handwriting([record], meta, page, "template", extractor=FakeAI())
    assert record["values"]["Email"] == row["values"]["Email"] and record["aiRead"] == row["aiRead"]
