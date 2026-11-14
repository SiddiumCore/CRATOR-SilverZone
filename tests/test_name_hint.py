"""A doubtful letter of an e-mail address settled by the parent's name (src/generic/name_hint.py, ADR-062).

Owner, 14 November 2026: AI "can take reference from that, a little bit, but not sway by it". One letter of AI's
e-mail may take the parent's name's letter only when AI was sure of both readings, a word of the name fits the part
before the @ in one place with exactly one look-alike letter different, and the offline reader read AI's letter
there but also saw the name's. Never a letter added or dropped, never a digit or the part after @; every change in
Review Notes, none in Handwriting To Check; a template without ``hintFrom`` records and changes nothing.

Invented names and addresses only (checked against the owner's readings with the scratchpad's names_check.py).
"""

from __future__ import annotations

import csv
import json
import pickle
import random
import string
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

from src.generic import export, name_hint
from src.generic.fields import normalize_crator, normalize_zone
from src.generic.handwriting import merge_ai_answer

PAGE = [1240, 1620]
EMAIL, NAME, MOBILE = "Email_ID", "Parent_Name", "Mobile_Number"
BAND = {
    "id": "z_contact", "kind": "handwriting", "name": "Contact details", "engine": "gemini", "rect": [20, 1484, 1225, 136],
    "outputs": [
        {"name": NAME, "hint": "", "rect": [306, 1490, 488, 54]},
        {"name": MOBILE, "hint": "", "rect": [911, 1492, 329, 50], "charset": "mobile", "check": True},
        {"name": EMAIL, "hint": "", "rect": [121, 1546, 481, 65], "charset": "email", "check": True, "hintFrom": NAME},
    ],
}
CONTACT = [NAME, MOBILE, EMAIL]
HINTS = {EMAIL: NAME}


def doubts(raw: str, *at):
    """An offline row's doubtful letters: ``at`` = (index in raw, letter read, other letters)."""
    return {"raw": raw, "at": [list(item) for item in at]}


# The offline reader read "velnora.quist88@gmail.com" and hesitated on the n (index 3), seeing an m too.
OFFLINE = doubts("velnora.quist88@gmail.com", (3, "n", "m"))


# ---------------------------------------------------------------- the template


def _zone(**changes):
    zone = json.loads(json.dumps(BAND))
    for key, value in changes.items():
        zone[key] = value
    return zone


def test_hint_from_is_kept_only_where_it_can_work():
    assert normalize_zone(_zone())["outputs"][2]["hintFrom"] == NAME
    outputs = lambda zone: normalize_zone(zone)["outputs"]  # noqa: E731
    # A lender that is not a value of the zone, or the value itself: dropped, never refused.
    for lender in ("Somebody_Else", EMAIL, ""):
        zone = _zone()
        zone["outputs"][2]["hintFrom"] = lender
        assert "hintFrom" not in outputs(zone)[2]
    # Not an e-mail address; no box of its own (the offline reader does not read it); a zone read offline.
    zone = _zone()
    zone["outputs"][2]["charset"] = "text"
    assert "hintFrom" not in outputs(zone)[2]
    zone = _zone()
    del zone["outputs"][2]["rect"]
    zone["outputs"] = [zone["outputs"][2]]  # one value, no box of its own
    assert all("hintFrom" not in item for item in outputs(zone))
    assert all("hintFrom" not in item for item in outputs(_zone(engine="local")))
    # The zone's own kind counts when the value has none.
    zone = _zone(charset="email")
    del zone["outputs"][2]["charset"]
    zone["outputs"][2].pop("check")
    assert outputs(zone)[2]["hintFrom"] == NAME


def test_hint_columns_of_a_template():
    meta = normalize_crator({"fields": [], "zones": [_zone()]}, PAGE)
    assert name_hint.hint_columns(meta) == HINTS
    plain = _zone()
    plain["outputs"][2].pop("hintFrom")
    assert name_hint.hint_columns(normalize_crator({"fields": [], "zones": [plain]}, PAGE)) == {}
    assert name_hint.hint_columns(None) == {}


def test_only_an_email_value_that_takes_a_hint_is_read_with_its_doubtful_letters():
    targets = [(NAME, [0, 0, 1, 1], "name"), (MOBILE, [0, 0, 1, 1], "mobile"), (EMAIL, [0, 0, 1, 1], "email"),
               ("Other_Email", [0, 0, 1, 1], "email")]
    assert name_hint.reader_charsets(targets, [EMAIL]) == ["name", "mobile", name_hint.HINTED_CHARSET, "email"]
    assert name_hint.reader_charsets(targets, []) == ["name", "mobile", "email", "email"]
    assert name_hint.reader_charsets(targets, [NAME, MOBILE]) == ["name", "mobile", "email", "email"]  # e-mail values only


@pytest.mark.parametrize("lent", [True, False])
def test_a_reading_gives_the_reader_the_values_that_take_a_hint_and_nothing_without(tmp_path, monkeypatch, lent):
    """The run tells the offline reader which e-mail values take a hint (their lines keep doubtful letters); a template
    without ``hintFrom`` builds the reader exactly as before (WP-D's review: no line read again for nothing)."""
    from concurrent.futures import Future

    from src.generic import handwriting

    zone = _zone()
    if not lent:
        zone["outputs"][2].pop("hintFrom")
    out = _seed(tmp_path, [PLAIN], zones=(zone,))
    record = out / ".crator"
    built = []

    class Reader:
        processes = 0

        def __init__(self, *args, **kwargs):
            built.append((args, kwargs))

        def crops(self, *_):
            return []

        def submit(self, *_):
            future = Future()
            future.set_result([])
            return future

        def values(self, *_):
            return {}, [], []

        def close(self):
            pass

    class Aligner:
        def __init__(self, *_):
            pass

        def align(self, *_):
            return np.full((1620, 1240), 255, np.uint8), np.eye(3)

    monkeypatch.setattr(handwriting, "LocalZoneReader", Reader)
    monkeypatch.setattr(handwriting, "_Aligner", Aligner)
    monkeypatch.setattr(handwriting, "discover_sheets", lambda *_: [tmp_path / "inputs" / "S0.jpg"])
    handwriting.run_handwriting_extraction(tmp_path / "inputs", record, record / "template" / "template.json", engine="local",
                                           info_threads=1, local_processes=0)
    assert len(built) == 1
    assert built[0][1].get("hinted", "not passed") == ([EMAIL] if lent else "not passed")


# ---------------------------------------------------------------- the rule


def test_one_doubtful_letter_is_taken_from_the_name():
    change = name_hint.letter_from("velnora.quist88@gmail.com", "Velmora Quist", OFFLINE)
    assert change == {"value": "velmora.quist88@gmail.com", "at": 3, "was": "n", "now": "m", "word": "velmora"}
    # Capitals stay capitals.
    assert name_hint.letter_from("VELNORA.QUIST88@GMAIL.COM", "VELMORA QUIST", OFFLINE)["value"] == "VELMORA.QUIST88@GMAIL.COM"
    # Titles and the order of the words do not matter; the name's other word may be anywhere.
    assert name_hint.letter_from("velnora.quist88@gmail.com", "Mrs. Quist Velmora", OFFLINE)["value"] == "velmora.quist88@gmail.com"


@pytest.mark.parametrize("email,name,offline", [
    ("velnora.quist88@gmail.com", "Velmora Quist", None),                                         # no offline doubt kept
    ("velnora.quist88@gmail.com", "Velmora Quist", doubts("velnora.quist88@gmail.com")),          # none at all
    ("velnora.quist88@gmail.com", "Velmora Quist", doubts("velnora.quist88@gmail.com", (3, "n", "h"))),  # the name's letter not seen
    ("velnora.quist88@gmail.com", "Velmora Quist", doubts("velnora.quist88@gmail.com", (2, "l", "m"))),  # another letter doubtful
    ("velnora.quist88@gmail.com", "Velmora Quist", doubts("velhora.quist88@gmail.com", (3, "h", "m"))),  # offline read another letter
    ("velxora.quist88@gmail.com", "Velmora Quist", doubts("velxora.quist88@gmail.com", (3, "x", "m"))),  # x / m do not look alike
    ("velnosa.quist88@gmail.com", "Velmora Quist", doubts("velnosa.quist88@gmail.com", (3, "n", "m"))),  # two letters differ
    ("velnra.quist88@gmail.com", "Velmora Quist", doubts("velnra.quist88@gmail.com", (3, "n", "m"))),    # a letter missing: never added
    ("quist.velnora@gmail.com", "Velmora / Quist Velmora", doubts("quist.velnora@gmail.com", (8, "n", "m"))),  # two people
    ("quist.velnora@gmail.com", "Velmora & Dorsk", doubts("quist.velnora@gmail.com", (8, "n", "m"))),
    ("quist.velnora@gmail.com", "Velmora and Dorsk", doubts("quist.velnora@gmail.com", (8, "n", "m"))),
    ("quist.velnora@gmail.com", "Velmora, Dorsk", doubts("quist.velnora@gmail.com", (8, "n", "m"))),
    ("brin.qold@gmail.com", "Brim Qold", doubts("brin.qold@gmail.com", (3, "n", "m"))),            # words shorter than 5 letters
    ("velnoravelnora@gmail.com", "Velmora", doubts("velnoravelnora@gmail.com", (3, "n", "m"), (10, "n", "m"))),  # fits two places
    ("velnora.velmora@gmail.com", "Velmora", doubts("velnora.velmora@gmail.com", (3, "n", "m"))),  # already there as it is
    ("quist88@velnora.com", "Velmora Quist", doubts("quist88@velnora.com", (11, "n", "m"))),       # after the @: never
    ("velnora.quist88gmail.com", "Velmora Quist", doubts("velnora.quist88gmail.com", (3, "n", "m"))),  # no @: not an address
    ("velnora@quist@gmail.com", "Velmora Quist", doubts("velnora@quist@gmail.com", (3, "n", "m"))),    # two @
    ("ve1mora@gmail.com", "Velmora", doubts("ve1mora@gmail.com", (2, "1", "l"))),                  # a digit: never
    ("", "Velmora Quist", OFFLINE),
    ("velnora.quist88@gmail.com", "", OFFLINE),
])
def test_nothing_is_changed_unless_every_guard_holds(email, name, offline):
    assert name_hint.letter_from(email, name, offline) is None


def _row(**extra):
    return {"path": "S0.jpg", "rel": "S0.jpg", "values": {NAME: "Velmora Quist", EMAIL: "velnora.quist88@gmail.com", MOBILE: "9123450987"},
            "uncertain": [EMAIL], "crossed": [], "error": "", "doubts": {EMAIL: OFFLINE}, **extra}


ANSWER = {NAME: "Velmora Quist", EMAIL: "velnora.quist88@gmail.com", MOBILE: "9123450987"}


def test_settle_records_each_change_and_leaves_the_answer_as_it_came():
    row = _row()
    answer = dict(ANSWER)
    out = name_hint.settle(row, answer, [], CONTACT, HINTS)
    assert out[EMAIL] == "velmora.quist88@gmail.com" and answer == ANSWER
    assert row["hints"] == {EMAIL: {"by": NAME, "at": 3, "was": "n", "now": "m"}}


@pytest.mark.parametrize("uncertain,replace", [
    ([EMAIL], CONTACT),           # AI unsure of the e-mail
    ([NAME], CONTACT),            # AI unsure of the name
    ([], [EMAIL, MOBILE]),        # the name not read by AI in this request (corrected on Results)
])
def test_settle_needs_ai_sure_of_both_readings(uncertain, replace):
    row = _row()
    assert name_hint.settle(row, dict(ANSWER), uncertain, replace, HINTS)[EMAIL] == ANSWER[EMAIL]
    assert "hints" not in row


def test_a_value_not_asked_is_never_touched_and_keeps_its_note():
    """A value corrected on Results (or a verified sheet) is not asked: the rule leaves it and its record alone."""
    row = _row(hints={EMAIL: {"by": NAME, "at": 3, "was": "n", "now": "m"}})
    out = name_hint.settle(row, {NAME: "Velmora Quist"}, [], [NAME, MOBILE], HINTS)
    assert EMAIL not in out and row["hints"] == {EMAIL: {"by": NAME, "at": 3, "was": "n", "now": "m"}}


def test_an_answer_asked_again_without_a_change_loses_the_old_note():
    row = _row(hints={EMAIL: {"by": NAME, "at": 3, "was": "n", "now": "m"}})
    name_hint.settle(row, dict(ANSWER, **{EMAIL: "dorsk@gmail.com"}), [], CONTACT, HINTS)
    assert "hints" not in row


def test_without_hints_nothing_runs():
    row = _row()
    answer = dict(ANSWER)
    assert name_hint.settle(row, answer, [], CONTACT, None) is answer and "hints" not in row
    assert name_hint.settle(row, answer, [], CONTACT, {}) is answer


def test_merge_takes_the_settled_letter_and_merging_twice_gives_the_same():
    row = _row()
    resolved = merge_ai_answer(row, dict(ANSWER), [], CONTACT, {EMAIL}, (), [MOBILE], HINTS)
    first = json.loads(json.dumps(row))
    assert row["values"][EMAIL] == "velmora.quist88@gmail.com" and EMAIL in resolved
    assert row["uncertain"] == [] and row["doubts"] == {EMAIL: OFFLINE}
    merge_ai_answer(row, dict(ANSWER), [], CONTACT, {EMAIL}, (), [MOBILE], HINTS)
    assert row == first
    # The same answer laid without hints (a template without hintFrom): AI's reading, nothing recorded.
    plain = _row()
    merge_ai_answer(plain, dict(ANSWER), [], CONTACT, {EMAIL}, (), [MOBILE])
    assert plain["values"][EMAIL] == ANSWER[EMAIL] and "hints" not in plain


# ---------------------------------------------------------------- never more than one look-alike letter


def _word(rng, low=3, high=9):
    return "".join(rng.choice(string.ascii_lowercase) for _ in range(rng.randint(low, high)))


def _like(rng, letter):
    pairs = [tuple(pair) for pair in name_hint.LOOKALIKE if letter in pair]
    if not pairs:
        return letter
    a, b = rng.choice(pairs)
    return b if a == letter else a


def test_the_rule_changes_at_most_one_look_alike_letter_before_the_at_on_any_input():
    """Random names and addresses (made from the name with look-alike letters, letters added and dropped, digits,
    dots, the name after the @) and random doubts: the output is the input, or the input with one letter before the
    @ replaced by its look-alike, the case kept; never a different length, never a digit or the domain."""
    rng = random.Random(20261114)
    changed = 0
    for _case in range(4000):
        words = [_word(rng) for _ in range(rng.randint(1, 3))]
        name = rng.choice([" ", " ", "  ", " . "]).join(w.capitalize() for w in words)
        local = list("".join(rng.sample(words, len(words))))
        for _edit in range(rng.randint(0, 2)):  # letters added, dropped, written in capitals
            if not local:
                break
            k = rng.randrange(len(local))
            kind = rng.random()
            if kind < 0.35:
                local.insert(k, rng.choice(string.ascii_lowercase + string.digits + "._"))
            elif kind < 0.7:
                del local[k]
            else:
                local[k] = local[k].upper()
        swapped = []
        for _edit in range(rng.randint(0, 2)):  # look-alike letters read in place of the name's
            if local:
                k = rng.randrange(len(local))
                swapped.append((k, local[k].lower()))
                local[k] = _like(rng, local[k].lower())
        domain = rng.choice(["gmail.com", "yahoo.co.in", "".join(words[:1]) + ".com", "mail" + _word(rng) + ".org"])
        email = "".join(local) + rng.choice(["@", "@", "@", ""]) + domain
        raw = email.lower() if rng.random() < 0.8 else email.lower()[1:]
        at = [[k, raw[k], "".join(sorted({original, rng.choice(string.ascii_lowercase)}))] for k, original in swapped if k < len(raw) and rng.random() < 0.8]
        for _d in range(rng.randint(0, 3)):  # and doubts anywhere
            if raw:
                k = rng.randrange(len(raw))
                at.append([k, raw[k], "".join(sorted({_like(rng, raw[k]), rng.choice(string.ascii_lowercase)}))])
        change = name_hint.letter_from(email, name, {"raw": raw, "at": at})
        if change is None:
            continue
        changed += 1
        out = change["value"]
        assert len(out) == len(email)
        diff = [i for i in range(len(email)) if out[i] != email[i]]
        assert diff == [change["at"]]
        position = diff[0]
        assert email.count("@") == 1 and position < email.index("@")
        before, after = email[position], out[position]
        assert before.isalpha() and after.isalpha() and before.isupper() == after.isupper()
        assert frozenset((before.lower(), after.lower())) in name_hint.LOOKALIKE
        assert out.split("@")[1] == email.split("@")[1]
    assert changed > 50  # the property was tested on real changes, not only on refusals


# ---------------------------------------------------------------- the record: notes, status, result files


def _seed(root: Path, rows, zones=(BAND,)) -> Path:
    out = root / "results"
    record = out / ".crator"
    (record / "template").mkdir(parents=True)
    inputs = root / "inputs"
    inputs.mkdir(exist_ok=True)
    meta = normalize_crator({"fields": [], "zones": [json.loads(json.dumps(zone)) for zone in zones]}, PAGE)
    columns = [output["name"] for zone in meta["zones"] for output in zone["outputs"]]
    summary = {
        "format": 1, "app": "CRATOR", "templateName": "Contact", "templateId": "contact", "created": "2026-11-14T10:00:00+00:00",
        "inputDir": str(inputs), "outputDir": str(out), "columns": columns, "pageDimensions": PAGE,
        "counts": {"total": len(rows), "ok": len(rows), "review": 0, "error": 0},
        "handwriting": {"choice": "local", "engine": "local", "offline": ["Contact details"], "ai": [], "skipped": [], "aiReadOffline": ["Contact details"]},
    }
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    (record / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    sheets, written = [], []
    for index, extra in enumerate(rows):
        path = inputs / f"S{index}.jpg"
        path.write_bytes(b"not an image")
        sheets.append({"i": index, "file": path.name, "rel": path.name, "path": str(path), "folder": "inputs", "status": "ok", "issues": [],
                       "values": {column: "" for column in columns}, "M": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]})
        written.append({"path": str(path), "rel": path.name, "uncertain": [], "crossed": [], "error": "", **extra})
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in sheets), encoding="utf-8")
    (record / "handwriting.jsonl").write_text("".join(json.dumps(row) + "\n" for row in written), encoding="utf-8")
    return out


SETTLED = {"values": {NAME: "Velmora Quist", MOBILE: "9123450987", EMAIL: "velmora.quist88@gmail.com"},
           "doubts": {EMAIL: OFFLINE}, "hints": {EMAIL: {"by": NAME, "at": 3, "was": "n", "now": "m"}}}
PLAIN = {"values": {NAME: "Dorsk Velmora", MOBILE: "9123450988", EMAIL: "dorsk@gmail.com"}}
NOTE_TEXT = 'Letter settled by another value: Email_ID has "m" where AI read "n", as in Parent_Name'


def test_a_settled_letter_is_a_note_in_review_notes_not_a_problem(tmp_path):
    from src.generic import overlay, runstore

    out = _seed(tmp_path, [SETTLED, PLAIN])
    summary, sheets = runstore.load_run(out)
    assert sheets[0]["issues"] == [{"col": "", "code": "hw_hint", "msg": NOTE_TEXT}]
    assert [sheet["status"] for sheet in sheets] == ["ok", "ok"]
    # The overlay the Results index keeps gives the same sheet (ADR-056).
    streamed = list(overlay.iter_sheets(out))
    assert [sheet["issues"] for sheet in streamed] == [sheet["issues"] for sheet in sheets]
    assert [sheet["status"] for sheet in streamed] == ["ok", "ok"]
    zone_columns = export.zone_columns_to_check(summary, summary["columns"])
    assert export.to_check(sheets[0], zone_columns) == "" and export.notes_for(sheets[0]) == NOTE_TEXT
    with open(export.build_outputs(out, formats=["csv"])["csv"], encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["Review Notes"] for row in rows] == [NOTE_TEXT, ""]
    assert [row["Handwriting To Check"] for row in rows] == ["", ""]
    assert [row["Status"] for row in rows] == ["OK", "OK"] and rows[0][EMAIL] == "velmora.quist88@gmail.com"
    # Verifying keeps the note (a note, not a problem); so does a correction of another value.
    runstore.save_edit(out, sheets[0]["rel"], {MOBILE: "9123450980"}, verified=True)
    _summary, sheets = runstore.load_run(out)
    assert {"col": "", "code": "hw_hint", "msg": NOTE_TEXT} in sheets[0]["issues"] and sheets[0]["status"] == "ok"


def test_the_results_index_gives_what_ai_read_and_the_note_as_load_run_does(tmp_path):
    """Results reads a sheet through the index (ADR-056/060): "As read by the AI" and the note come out of it as out of
    ``load_run``, the oracle, key for key; a sheet without them has neither."""
    from src.generic import results_index as ri
    from src.generic import runstore

    read_by_ai = dict(SETTLED, aiRead={EMAIL: "velnora.quist88@gmail.com"})
    out = _seed(tmp_path, [read_by_ai, PLAIN])
    target = tmp_path / "index" / "results.sqlite"
    target.parent.mkdir()
    ri.build(out, target)
    index = ri.Index(out, ri.connect(target))
    try:
        assert index.check() == "current"
        sheets = runstore.load_run(out)[1]
        for sheet in sheets:
            assert index.full_sheet(sheet["i"]) == sheet, sheet["i"]
        assert index.full_sheet(0)["aiRead"] == {EMAIL: "velnora.quist88@gmail.com"}
        assert "aiRead" not in index.full_sheet(1)
        assert [ri.sheet_public(row)["issues"] for row in index.page("", "", "", 0, 10)] == [[{"col": "", "code": "hw_hint", "msg": NOTE_TEXT}], []]
    finally:
        index.conn.close()


def test_a_row_with_doubts_and_no_hints_is_an_ordinary_row(tmp_path):
    """Doubtful letters kept in the row change nothing by themselves: no note, no flag, the same result files."""
    from src.generic import runstore

    plain = _seed(tmp_path / "a", [PLAIN])
    kept = _seed(tmp_path / "b", [dict(PLAIN, doubts={EMAIL: OFFLINE})])
    assert [sheet["issues"] for sheet in runstore.load_run(plain)[1]] == [sheet["issues"] for sheet in runstore.load_run(kept)[1]] == [[]]
    a = Path(export.build_outputs(plain, formats=["csv"])["csv"]).read_bytes()
    b = Path(export.build_outputs(kept, formats=["csv"])["csv"]).read_bytes()
    assert a.replace(b"\\a\\", b"\\b\\").replace(b"/a/", b"/b/") == b


def test_the_google_batch_carries_the_hints_and_its_merge_settles_the_letter(tmp_path, monkeypatch):
    from src.generic import ai_batch, handwriting

    out = _seed(tmp_path, [dict(PLAIN, values=dict(ANSWER), doubts={EMAIL: OFFLINE}, uncertain=[EMAIL])])

    class Aligner:
        page_dimensions = PAGE

        def crops(self, path, zones):
            return [np.full((20, 80), 240, np.uint8) for _ in zones]

    monkeypatch.setattr(handwriting, "snapshot_aligner", lambda *args, **kwargs: Aligner())
    record = out / ".crator"
    document = json.loads((record / "template" / "template.json").read_text(encoding="utf-8"))
    manifest = ai_batch.prepare_batch(record, record / "template" / "template.json", document, 1, None, None, tmp_path / "batch")
    assert manifest["hints"] == HINTS and list(manifest["sheets"]) == ["s0"]
    names = manifest["sheets"]["s0"]["names"]
    keys = {name: key for key, name in names.items()}
    envelope = {"candidates": [{"content": {"parts": [{"text": json.dumps({**{keys[n]: v for n, v in ANSWER.items()}, "uncertain_fields": []})}]}, "finishReason": "STOP"}]}
    read, missing, _tokens = ai_batch.parse_answers(manifest, ["s0"], {"s0": {"envelope": envelope}})
    assert not missing
    counts = ai_batch.merge_answers(out, manifest, read)
    assert counts["sheets"] == 1
    row = json.loads((record / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert row["values"][EMAIL] == "velmora.quist88@gmail.com" and row["hints"][EMAIL]["now"] == "m"
    # Laid over again (a stop between writing and noting it): the same row.
    ai_batch.merge_answers(out, manifest, read)
    again = json.loads((record / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert again == row
    # A manifest packed for a template without hintFrom has no hints, and its merge changes nothing.
    plain = dict(manifest)
    plain.pop("hints")
    (record / "handwriting.jsonl").write_text(json.dumps(dict(PLAIN, values=dict(ANSWER), doubts={EMAIL: OFFLINE}, path=row["path"], rel=row["rel"],
                                                              uncertain=[EMAIL], crossed=[], error="")) + "\n", encoding="utf-8")
    ai_batch.merge_answers(out, plain, read)
    row = json.loads((record / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert row["values"][EMAIL] == ANSWER[EMAIL] and "hints" not in row


# ---------------------------------------------------------------- the unsure pass, end to end (a stand-in for AI)


FAKE_AI_WORKER = r"""
import json, os, pathlib, sys
import numpy as np
from src.generic import handwriting

input_dir, output_dir, template = map(pathlib.Path, sys.argv[1:4])

class Aligner:
    def __init__(self, snapshot_path, template_dir, document, resource_config):
        pass
    def crops(self, path, zones):
        return [np.full((20, 80), 240, np.uint8) for _ in zones]
    def zone_crops(self, image, matrix, zones):
        return self.crops("?", zones)

def extract(self, crops):
    answers = json.loads(os.environ["FAKE_AI_ANSWERS"])
    return ({name: answers.get(name, "") for name in self.key_to_name.values()}, [])

handwriting._Aligner = Aligner
handwriting.GeminiZoneExtractor.extract = extract
handwriting.run_handwriting_extraction(input_dir, output_dir, template, info_threads=1, engine="ai-unsure")
"""


def test_the_unsure_pass_settles_the_letter_and_the_result_files_say_it(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_ANSWERS", json.dumps(ANSWER))
    real_popen = subprocess.Popen

    def popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command or command[command.index("--hwEngine") + 1] != "ai-unsure":
            return real_popen(command, *args, **kwargs)
        return real_popen([sys.executable, "-c", FAKE_AI_WORKER, command[command.index("-i") + 1],
                           command[command.index("--outputDir") + 1], command[command.index("--template") + 1]], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)
    from agent.app import create_app

    origin = {"Origin": "http://127.0.0.1:5757"}
    out = _seed(tmp_path, [dict(values={NAME: "Velmora Quist", MOBILE: "9123450987", EMAIL: "velnora.quist88@gmail.com"},
                                doubts={EMAIL: OFFLINE}, uncertain=[EMAIL])])
    with TestClient(create_app()) as client:
        run = client.post("/api/runs/open", json={"dir": str(out)}, headers=origin).json()["dir"]
        started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=origin)
        assert started.status_code == 200, started.text
        deadline = time.time() + 60
        while client.get(f"/api/jobs/{started.json()['id']}").json()["state"] in ("queued", "running"):
            assert time.time() < deadline
            time.sleep(0.05)
        rows = client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]
        detail = client.get("/api/runs/sheet", params={"dir": run, "i": 0}).json()
    assert rows[0]["values"][EMAIL] == "velmora.quist88@gmail.com" and rows[0]["status"] == "ok"
    # The sheet's detail says what AI gave (Results: "As read by the AI").
    assert detail["aiRead"] == {EMAIL: "velnora.quist88@gmail.com"}
    assert rows[0]["issues"] == [{"col": "", "code": "hw_hint", "msg": NOTE_TEXT}]
    with open(out / "results.csv", encoding="utf-8-sig", newline="") as handle:
        row = next(csv.DictReader(handle))
    assert row[EMAIL] == "velmora.quist88@gmail.com" and row["Review Notes"] == NOTE_TEXT and row["Handwriting To Check"] == ""


# ---------------------------------------------------------------- the offline reader's doubtful letters


hl = pytest.importorskip("src.generic.handwriting_local")
needs_model = pytest.mark.skipif(not hl.available(), reason="the offline reader is not installed")


@pytest.fixture(scope="module")
def email_table():
    """The table of an e-mail value that takes a hint: its lines keep their doubtful letters."""
    return hl._charset_table(hl.vocabulary(), name_hint.HINTED_CHARSET)


@pytest.fixture(scope="module")
def plain_email_table():
    """The table of every other e-mail value: the same letters, decoded as before."""
    return hl._charset_table(hl.vocabulary(), "email")


def _line(table, frames):
    """A merged (T, groups) array: each frame ``{letter or "": probability}``, the rest spread over the blank."""
    _idx, grp, outputs = table
    group_ids = grp[np.flatnonzero(np.r_[True, grp[1:] != grp[:-1]])].tolist()
    column = {("" if g == 0 else outputs[g - 1]): j for j, g in enumerate(group_ids)}
    merged = np.zeros((len(frames), len(group_ids)), np.float32)
    for t, frame in enumerate(frames):
        for letter, p in frame.items():
            merged[t, column[letter]] = p
        merged[t, column[""]] += 1.0 - sum(frame.values())
    return merged


@needs_model
def test_an_email_line_keeps_its_doubtful_letters(email_table):
    merged = _line(email_table, [{"v": 0.98}, {}, {"e": 0.97}, {}, {"n": 0.70, "m": 0.25}, {"n": 0.62, "m": 0.30}, {}, {"a": 0.96}])
    text, probs = hl.decode_merged(merged, email_table)
    assert text == "vena" and list(probs) == pytest.approx([0.98, 0.97, 0.70, 0.96], abs=1e-6)
    assert probs.doubts == ((2, "n", "m"),)
    assert not hl.near_decision(merged, probs, 0.01)
    # Another letter's probability close to the threshold, or two frames of the letter about as sure: near (the
    # graphics card's line is read again on the processor, so both record the same doubtful letters).
    close = _line(email_table, [{"v": 0.98}, {}, {"e": 0.97}, {}, {"n": 0.70, "m": 0.054}, {}, {"a": 0.96}])
    assert hl.near_decision(close, hl.decode_merged(close, email_table)[1], 0.01)
    twin = _line(email_table, [{"v": 0.98}, {}, {"e": 0.97}, {}, {"n": 0.700, "m": 0.25}, {"n": 0.696, "m": 0.25}, {}, {"a": 0.96}])
    assert hl.near_decision(twin, hl.decode_merged(twin, email_table)[1], 0.01)
    # A sure letter, a digit read below the threshold: no doubt kept.
    sure = _line(email_table, [{"v": 0.95, "u": 0.04}, {}, {"7": 0.6, "t": 0.3}])
    assert hl.decode_merged(sure, email_table)[1].doubts == ()


@needs_model
def test_other_kinds_are_decoded_as_before(email_table):
    table = hl._charset_table(hl.vocabulary(), "name")
    rng = np.random.default_rng(3)
    merged = rng.dirichlet(np.ones(len(np.unique(table[1]))), size=40).astype(np.float32)
    _text, probs = hl.decode_merged(merged, table)
    assert type(probs) is list


@needs_model
def test_an_email_value_without_a_hint_is_decoded_and_guarded_as_before(email_table, plain_email_table):
    """WP-D's review (14 November 2026): only a value that takes a hint keeps doubtful letters. Every other e-mail line
    is decoded as before (a plain list) and the graphics card's guard reads again exactly the lines it read before."""
    assert type(plain_email_table[2]) is list and plain_email_table[2] == email_table[2]
    np.testing.assert_array_equal(plain_email_table[0], email_table[0])
    np.testing.assert_array_equal(plain_email_table[1], email_table[1])
    # Near only through a look-alike against 0.05: read again for a value that takes a hint, not for any other.
    close = _line(email_table, [{"v": 0.98}, {}, {"e": 0.97}, {}, {"n": 0.70, "m": 0.054}, {}, {"a": 0.96}])
    plain, hinted = hl.decode_merged(close, plain_email_table), hl.decode_merged(close, email_table)
    assert plain == hinted and type(plain[1]) is list and hinted[1].doubts == ((2, "n", "m"),)
    assert hl.near_decision(close, hinted[1], 0.01) and not hl.near_decision(close, plain[1], 0.01)
    assert hl.postfix(" Ve.na@gmail,com ", name_hint.HINTED_CHARSET) == hl.postfix(" Ve.na@gmail,com ", "email")


@needs_model
def test_whether_a_letter_is_doubtful_is_guarded_on_its_own(email_table, plain_email_table, monkeypatch):
    """WP-D's review: a letter with look-alikes read close to DOUBT_BELOW is near for the card's guard by its own
    margin, not only because DOUBT_BELOW equals the reader's LOW_CONFIDENCE (pinned here: moving either means
    measuring ADR-062 again); with LOW_CONFIDENCE moved away the guard still holds."""
    assert name_hint.DOUBT_BELOW == hl.LOW_CONFIDENCE

    def line(read):
        return _line(email_table, [{"v": 0.98}, {}, {"n": read}, {}, {"a": 0.96}])

    for low in (hl.LOW_CONFIDENCE, 0.5):
        monkeypatch.setattr(hl, "LOW_CONFIDENCE", low)
        for read in (name_hint.DOUBT_BELOW - 0.0025, name_hint.DOUBT_BELOW + 0.0025):
            merged = line(read)
            assert hl.near_decision(merged, hl.decode_merged(merged, email_table)[1], 0.01), (low, read)
            # Only the reader's own threshold guards a line without doubtful letters: with it moved, nothing does.
            assert hl.near_decision(merged, hl.decode_merged(merged, plain_email_table)[1], 0.01) == (low == name_hint.DOUBT_BELOW)
        far = line(0.80)
        assert not hl.near_decision(far, hl.decode_merged(far, email_table)[1], 0.01)


@needs_model
def test_doubtful_letters_survive_a_trip_between_processes(email_table):
    merged = _line(email_table, [{"v": 0.98}, {}, {"n": 0.70, "m": 0.25}])
    decoded = hl.decode_merged(merged, email_table)
    back = pickle.loads(pickle.dumps(decoded))
    assert back == decoded and back[1].doubts == decoded[1].doubts and back[1].doubt_margin == decoded[1].doubt_margin


@needs_model
def test_a_box_of_two_lines_counts_its_letters_across_both(email_table):
    one = hl.decode_merged(_line(email_table, [{"q": 0.97}, {}, {"n": 0.7, "u": 0.2}]), email_table)
    two = hl.decode_merged(_line(email_table, [{"a": 0.6, "o": 0.3}, {}, {"z": 0.97}]), email_table)
    crop = {"inked": True, "dash": False, "crossed": False, "empty": None, "quiet": False}
    prep = {"charsets": [name_hint.HINTED_CHARSET], "crops": [crop], "owners": [0, 0]}
    rows = hl.assemble_rows(prep, [one, two], None, None)
    assert rows[0]["text"] == "qnaz" and rows[0]["doubts"] == {"raw": "qnaz", "at": [[1, "n", "u"], [2, "a", "o"]]}
    # Another e-mail value's box keeps none; nor does a value the model does not read (WP-F's "skipped" crops).
    assert "doubts" not in hl.assemble_rows(dict(prep, charsets=["email"]), [one, two], None, None)[0]
    assert "doubts" not in hl.assemble_rows(dict(prep, crops=[dict(crop, skipped=True)]), [one, two], None, None)[0]


# ---------------------------------------------------------------- the graphics card records the processor's doubts


EMAILS = ["velnora.quist88@gmail.com", "dorsk.unvel@yahoo.co.in", "quintavel99@gmail.com", "molvera.kenrith@gmail.com"]
CARD_CHARSETS = ["name", name_hint.HINTED_CHARSET, "mobile"]


def _crop(text, seed):
    import cv2

    rng = random.Random(seed)
    image = np.full((70, 620), 255, np.uint8)
    cv2.rectangle(image, (4, 6), (615, 62), 0, 2)
    cv2.putText(image, text, (14 + rng.randint(0, 20), 46), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, rng.uniform(0.75, 0.95), 30, 2, cv2.LINE_AA)
    noise = np.random.default_rng(seed).integers(0, 40, image.shape, dtype=np.uint8)
    image = cv2.subtract(image, noise)
    return cv2.GaussianBlur(image, (3, 3), rng.uniform(0.4, 1.1))


def _card_sheets(count=24):
    return [[_crop("Velmora Quist", s), _crop(EMAILS[s % len(EMAILS)], 100 + s), _crop("9123450987", 200 + s)] for s in range(count)]


@needs_model
@pytest.mark.parametrize("change,same", [
    ({"noise": 0.0}, True),
    ({"noise": 1e-3}, True),  # every probability off by up to 0.1% (relative)
    # WP-D's review: every frame of every batch moved by the largest drift a card the checks keep can have on lines
    # no check saw (just under EPS / 2, ADR-059 item 32), no batch checked: still the processor's rows; and one well
    # past what the guard covers, which must be seen (the comparison can fail).
    ({"bad_after": 0, "bad_shift": 0.0079}, True),
    ({"bad_after": 0, "bad_shift": 0.03}, False),
])
def test_the_card_records_exactly_the_processors_doubtful_letters(change, same):
    from concurrent.futures import Future
    from fake_card import ThreadLink

    from src.generic import hw_card

    assert not same or change.get("bad_shift", 0.0) < hw_card.EPS / 2
    reader = hl.LocalTextReader.load()
    sheets = _card_sheets(48)
    expected = [reader.read(crops, CARD_CHARSETS) for crops in sheets]
    assert sum(1 for rows in expected if rows[1].get("doubts")) >= 6  # the test has doubtful letters to compare

    def now(fn, *args):
        future = Future()
        future.set_result(fn(*args))
        return future

    cols = hl.card_columns(reader.vocab)
    tables = hw_card.charset_tables(cols, {cs: reader._table(cs) for cs in hl.CHARSETS})

    def read_groups(prep, groups):
        lines = {i: prep["lines"][i] for _w, members in groups for i in members}
        return now(reader.read_groups, lines, groups, {i: prep["charsets"][prep["owners"][i]] for i in lines})

    card = hw_card.CardReader(setup={"cols": cols, "seed": 11, **change}, tables=tables,
                              prepare=lambda crops, scales: now(hl.analyse_crops, crops, CARD_CHARSETS, scales, None, True),
                              read_groups=read_groups, assemble=hl.assemble_rows, decode=hl.decode_merged, near=hl.near_decision,
                              record=hw_card.DeviceRecord(name="Test card"), on_change=lambda record: None, audit=None,
                              processes=lambda: 1, link_factory=ThreadLink)
    assert card.start()
    try:
        rows = [future.result(timeout=120) for future in [card.submit(crops, None) for crops in sheets]]
    finally:
        card.close()
    keep = ("text", "low", "blank", "crossed", "doubts")
    got = [[{k: r.get(k) for k in keep} for r in sheet] for sheet in rows]
    want = [[{k: r.get(k) for k in keep} for r in sheet] for sheet in expected]
    assert (got == want) == same
