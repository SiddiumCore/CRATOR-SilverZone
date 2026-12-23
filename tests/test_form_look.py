"""Before a run: the first sheets of the scans folder are compared with the chosen template, exactly as the run will judge
them (src/generic/form_look.py, agent/form_looks.py; owner, 22 December 2026). The forms are the ones
tests/test_other_form.py draws: three built-in designs with the same corner marks on the same page."""

import json
import os
import shutil
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.generic import form_look, sheet_list
from src.generic.form_look import FITS, NO_MARKS, OTHER, Checker, Stopped, look, name_templates
from src.generic.run_hooks import skip_dir_for
from src.generic.runner import GenericRun
from tests.test_other_form import EXAM, JEE, LIBRARY, QUICK, forms  # noqa: F401  (fixture)
from tests.test_results_round3 import ORIGIN, client  # noqa: F401  (fixture)


def _template(name: str) -> Path:
    return LIBRARY / name / "template.json"


@pytest.fixture(scope="module")
def drawn(forms, tmp_path_factory):  # noqa: F811
    """Each kind of scan as a file, to be copied into scans folders."""
    folder = tmp_path_factory.mktemp("drawn")
    pictures = {"right": forms[QUICK], "exam": forms[EXAM], "jee": forms[JEE], "turned": cv2.rotate(forms[QUICK], cv2.ROTATE_180),
                "exam turned": cv2.rotate(forms[EXAM], cv2.ROTATE_180), "blank": np.full_like(forms[QUICK], 250)}
    files = {}
    for name, picture in pictures.items():
        files[name] = folder / f"{name}.png"
        cv2.imwrite(str(files[name]), picture)
    files["broken"] = folder / "broken.png"
    files["broken"].write_bytes(b"not a picture")
    return files


def _fill(folder: Path, drawn, kinds) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for index, kind in enumerate(kinds):
        shutil.copy(drawn[kind], folder / f"{index:04}.png")
    return folder


def _look(folder: Path, template: str = QUICK, **options):
    answer = look(folder, _template(template), skip_dir=skip_dir_for(folder), **options)
    answer.pop("times")  # the agent's (below)
    return answer


def _counts(answer):
    return answer["verdict"], answer["errors"], answer["looked"]


@pytest.fixture()
def opened(monkeypatch):
    """The scans opened, in order (the template's own pictures are not counted)."""
    paths = []
    real = cv2.imread

    def reading(path, *args):
        if Path(path).name not in ("reference.jpg", "omr_marker.jpg"):
            paths.append(Path(path).name)
        return real(path, *args)

    monkeypatch.setattr(cv2, "imread", reading)
    return paths


# ------------------------------------------------------------------ the listing


def test_sheets_in_order_are_the_sheets_of_the_run_in_its_order(tmp_path, monkeypatch):
    names = ["b.JPG", "a.jpeg", "notes.txt", "omr_marker.jpg", "Part 1/i.jpg", "Part 1/J.JPG", "part 2/k.jpg", "part 2.jpg",
             ".crator/l.jpg", "Z/deep/er/p.jpg", "MBDL002/MBDL0020001.jpg", "Processed_files/x.jpg", "a b/1.png", "a/2.png", "a.b/3.tif", "reference.jpg"]
    for name in names:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b"scan")
    skip, exclude = skip_dir_for(tmp_path), [tmp_path / "reference.jpg"]
    expected = sheet_list.list_sheets(tmp_path, exclude, skip)
    assert len(expected) == 11 and list(sheet_list.sheets_in_order(tmp_path, exclude, skip)) == expected
    assert list(sheet_list.sheets_in_order(tmp_path, exclude, skip, entries=sheet_list.folder_entries(tmp_path, skip))) == expected
    # One at a time: only the scans folder and the folder of its first sheet are listed for the first one.
    listed = []
    real = os.scandir
    monkeypatch.setattr(sheet_list.os, "scandir", lambda path: (listed.append(Path(path).name), real(path))[1])
    assert next(sheet_list.sheets_in_order(tmp_path, exclude, skip)) == expected[0]
    assert listed == [tmp_path.name, "a"]
    assert list(sheet_list.sheets_in_order(tmp_path / "gone")) == []
    with pytest.raises(sheet_list.ListingStopped):
        next(sheet_list.sheets_in_order(tmp_path, stop=lambda: True))


def test_the_look_is_spread_over_the_folder_and_shows_fronts_and_backs():
    assert [form_look.sheet_places(count) for count in (1, 2, 5, 7)] == [[0], [0, 1], [0, 1, 2, 3, 4], [0, 2, 3, 4, 6]]
    for count in range(1, 3000):
        places = form_look.sheet_places(count)
        assert places[0] == 0 and len(set(places)) == min(count, 5) and places == sorted(places) and 0 <= places[-1] < count
        assert places[-1] >= count - 2
        if count > 10:
            assert [place % 2 for place in places] == [0, 1, 0, 1, 0]


# ------------------------------------------------------------------ one sheet: never another answer than the run's


def test_the_look_and_the_run_never_disagree_about_a_sheet(drawn, tmp_path):
    kinds = list(drawn)
    scans = _fill(tmp_path / "scans", drawn, kinds)
    for template in (QUICK, EXAM, JEE):
        out = tmp_path / template
        GenericRun(scans, out, _template(template), num_threads=1, allow_processes=False, local_icr=False, progress=lambda line: None).run()
        records = [json.loads(line) for line in (out / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines()]
        codes = {record["file"]: {item["code"] for item in record["issues"]} for record in records}
        with Checker(_template(template)) as checker:
            for index, kind in enumerate(kinds):
                judged, run = checker.judge(scans / f"{index:04}.png"), codes[f"{index:04}.png"]
                assert (judged is None) == ("unreadable" in run), kind
                assert (judged == NO_MARKS) == ("no_markers" in run), kind
                assert (judged == OTHER) == ("frame_check" in run), kind
        read = [kind for index, kind in enumerate(kinds) if not codes[f"{index:04}.png"] & {"frame_check", "no_markers", "unreadable"}]
        assert read == {QUICK: ["right", "turned"], EXAM: ["exam", "exam turned"], JEE: ["jee"]}[template]


# ------------------------------------------------------------------ one folder


def test_a_folder_of_the_right_form_costs_one_sheet_and_reads_nothing_on_it(drawn, tmp_path, opened, monkeypatch):
    from src.engine import SheetTemplate

    monkeypatch.setattr(SheetTemplate, "read", lambda *args, **kwargs: pytest.fail("the look reads no answers"))
    scans = _fill(tmp_path / "scans", drawn, ["right"] * 9)
    before = sorted((path.name, path.stat().st_mtime_ns) for path in scans.iterdir())
    assert _look(scans) == {"verdict": "fits", "looked": 1, "errors": 0, "noMarks": 0, "unsure": 0, "folders": [], "sheets": []}
    assert set(opened) == {"0000.png"}
    assert sorted((path.name, path.stat().st_mtime_ns) for path in scans.iterdir()) == before
    shutil.rmtree(scans)  # nothing is held open


@pytest.mark.parametrize("kinds, expected", [
    (["exam"] * 40, ("other", 5, 5)),
    (["exam"] * 5 + ["right"] + ["exam"] * 34, ("other", 5, 5)),  # the one right sheet is not among the five
    (["exam", "exam turned", "right", "jee", "exam"], ("other", 4, 5)),
    (["exam turned"] * 3, ("other", 3, 3)),
    (["exam"], ("other", 1, 1)),
    (["exam", "exam"], ("other", 2, 2)),
    (["blank", "blank", "blank"], ("other", 3, 3)),  # no corner marks: errors in the run as well
    (["turned", "exam", "exam", "exam"], ("fits", 0, 1)),  # the first sheet, upside down, is read: nothing more is looked at
    (["exam"] + ["right"] * 30, ("fits", 1, 3)),  # one odd first sheet
    (["blank", "exam"] + ["right"] * 30, ("fits", 1, 3)),
    (["exam", "right"] * 30, ("fits", 2, 4)),  # backs of the sheets first, then fronts, in turn
    (["exam", "right"], ("unknown", 1, 2)),
    (["broken", "broken", "exam", "exam", "exam", "exam", "exam", "exam"], ("other", 5, 5)),  # what cannot be opened is passed over
    (["broken", "right", "exam"], ("fits", 0, 1)),
    (["broken"] * 8, ("unknown", 0, 0)),
    (["exam"] + ["broken"] * 11, ("unknown", 1, 1)),  # one sheet of many says too little
    ([], ("unknown", 0, 0)),
])
def test_what_is_said_of_a_folder(drawn, tmp_path, kinds, expected):
    answer = _look(_fill(tmp_path / "scans", drawn, kinds))
    assert _counts(answer) == expected
    assert bool(answer["sheets"]) == (expected[0] == "other")
    assert answer["noMarks"] == (3 if kinds == ["blank"] * 3 else answer["noMarks"])


def test_one_odd_sheet_is_never_the_whole_folder_when_the_listing_stops_after_it():
    """A slow drive: the time ran out while the rest of the folder was being listed."""
    def listing(count):
        yield from range(count)
        raise sheet_list.ListingStopped()

    for listed, misfit in ((1, False), (2, False), (3, True)):
        folder = form_look._look_in("", listing(listed), lambda place: OTHER, lambda: False)
        assert len(folder.seen) == listed and folder.misfit() is misfit


@pytest.mark.parametrize("sheets, fits, misfit", [
    ("ooooo", False, True), ("ouuoo", False, True), ("uouuo", False, True), ("ofouo", False, True),
    ("uuuuu", False, False), ("uuouu", False, False),  # hard to judge: pale scans of the right form perhaps
    ("nuuuu", False, False), ("nnuuu", False, False), ("nnnnu", False, True), ("nnnfn", False, True), ("nnnfu", False, False),
    ("ofoff", True, False), ("off", True, False), ("uff", True, False),
    ("f", True, False), ("o", False, True), ("u", False, False), ("oo", False, True), ("of", False, False),  # small folders
])
def test_sheets_that_are_hard_to_judge_count_only_beside_sheets_of_another_form(sheets, fits, misfit):
    kinds = {"o": OTHER, "u": form_look.UNSURE, "n": NO_MARKS, "f": FITS}
    folder = form_look._look_in("", iter(range(len(sheets))), lambda place: kinds[sheets[place]], lambda: False)
    assert (folder.fits(), folder.misfit()) == (fits, misfit)


def test_nothing_is_said_when_the_template_cannot_tell(drawn, tmp_path, opened):
    from src.engine.template_documents import write_template

    scans = _fill(tmp_path / "scans", drawn, ["exam"] * 9)
    no_picture = tmp_path / "no picture"
    shutil.copytree(LIBRARY / QUICK, no_picture)
    (no_picture / "reference.jpg").unlink()
    assert _counts(look(scans, no_picture / "template.json")) == ("unknown", 0, 1)
    no_markers = tmp_path / "no markers"
    shutil.copytree(LIBRARY / QUICK, no_markers)
    document = json.loads((no_markers / "template.json").read_text(encoding="utf-8"))
    document["preProcessors"] = [item for item in document["preProcessors"] if item["name"] != "CropOnMarkers"]
    write_template(no_markers, document)
    opened.clear()
    assert _counts(look(scans, no_markers / "template.json")) == ("unknown", 0, 0) and opened == []
    assert _counts(look(tmp_path / "gone", _template(QUICK))) == ("unknown", 0, 0)


def test_the_first_page_of_a_tiff_is_looked_at_as_the_run_reads_it(forms, tmp_path):  # noqa: F811
    scans = tmp_path / "scans"
    scans.mkdir()
    cv2.imwritemulti(str(scans / "a.tif"), [forms[QUICK], forms[EXAM]])
    assert _counts(_look(scans)) == ("fits", 0, 1)
    assert _counts(_look(scans, EXAM)) == ("other", 1, 1)


# ------------------------------------------------------------------ folders in the scans folder (bundles)


def test_one_bundle_of_another_form_is_named(drawn, tmp_path, opened):
    root = tmp_path / "scans"
    for number, kind in enumerate(["right", "right", "exam", "right"], 1):
        _fill(root / f"MBDL00{number}", drawn, [kind] * 12)
    _fill(root / "Processed_files" / "MBDL009", drawn, ["exam"] * 3)  # an earlier batch's: not looked at
    answer = _look(root)
    assert _counts(answer) == ("some", 5, 5) and answer["folders"] == ["MBDL003"]
    assert len(opened) == 1 + 3 + 5  # the marker size's first sheet, one of each right bundle, five of the other


def test_every_bundle_of_another_form_is_the_whole_folder(drawn, tmp_path):
    root = tmp_path / "scans"
    for number in range(1, 4):
        _fill(root / f"MBDL00{number}" / "Part 1", drawn, ["exam"] * 6)
    (root / "empty").mkdir()
    answer = _look(root)
    assert _counts(answer) == ("other", 15, 15) and answer["folders"] == []
    assert len({path.parents[1].name for path in answer["sheets"]}) == 3  # those the other templates are tried on


def test_no_more_than_a_few_folders_are_looked_at_spread_over_them(drawn, tmp_path, monkeypatch):
    root = tmp_path / "scans"
    for number in range(40):
        _fill(root / f"MBDL{number:03}", drawn, ["right"] * 2)
    monkeypatch.setattr(form_look, "FOLDERS", 4)
    assert _counts(_look(root)) == ("fits", 0, 4)


def test_sheets_beside_folders_are_a_folder_of_their_own(drawn, tmp_path):
    root = _fill(tmp_path / "MBDL001", drawn, ["exam"] * 5)
    _fill(root / "Part 2", drawn, ["right"] * 5)
    answer = _look(root)
    assert _counts(answer) == ("some", 5, 5) and answer["folders"] == [""]


# ------------------------------------------------------------------ slow, stopped


def test_a_slow_drive_is_given_up_quietly(drawn, tmp_path, monkeypatch, opened):
    scans = _fill(tmp_path / "scans", drawn, ["exam"] * 9)
    monkeypatch.setattr(form_look, "SECONDS", -1.0)
    assert _counts(_look(scans)) == ("unknown", 0, 0)
    # The time runs out after two sheets: two of five say too little.
    monkeypatch.setattr(form_look, "SECONDS", 1000.0)
    clock = [0.0]
    monkeypatch.setattr(form_look.time, "monotonic", lambda: clock[0])
    real = Checker.judge

    def slow(self, path):
        clock[0] += 600.0
        return real(self, path)

    monkeypatch.setattr(Checker, "judge", slow)
    assert _counts(_look(scans)) == ("unknown", 2, 2)


def test_a_look_that_is_stopped_ends_between_two_sheets_and_leaves_nothing(drawn, tmp_path, monkeypatch):
    import tempfile

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "temp"))
    (tmp_path / "temp").mkdir()
    scans = _fill(tmp_path / "scans", drawn, ["exam"] * 9)
    judged = []
    real = Checker.judge
    monkeypatch.setattr(Checker, "judge", lambda self, path: (judged.append(path.name), real(self, path))[1])
    with pytest.raises(Stopped):
        _look(scans, stop=lambda: len(judged) >= 2)
    assert len(judged) == 2 and list((tmp_path / "temp").iterdir()) == []
    _look(scans)
    assert list((tmp_path / "temp").iterdir()) == []


# ------------------------------------------------------------------ the template they do look like


def test_the_template_the_sheets_do_look_like_is_named(drawn, tmp_path, monkeypatch):
    scans = _fill(tmp_path / "scans", drawn, ["exam", "exam turned"] * 5)
    sheets = _look(scans)["sheets"]
    assert len(sheets) == 3
    broken = tmp_path / "broken.json"
    broken.write_text("{}", encoding="utf-8")
    every = [(name, name.title(), _template(name), True) for name in (JEE, EXAM, "designer-survey-20", "olympiad-50")]
    own = [("broken", "Broken", broken, False), ("gone", "Gone", tmp_path / "gone.json", False), ("jee", "Jee", _template(JEE), False)]
    assert name_templates(sheets, own + every) == [{"id": EXAM, "name": EXAM.title()}]
    # Copies of one template fit alike; a built-in one is not named beside the user's own.
    own += [(name, name.title(), _template(EXAM), False) for name in ("copy", "second copy")]
    assert [item["id"] for item in name_templates(sheets, own + every)] == ["copy", "second copy"]
    # Every sheet must fit it, not most of them.
    shutil.copy(drawn["jee"], sheets[1])
    assert name_templates(sheets, every) == [] and name_templates([], every) == []
    monkeypatch.setattr(form_look, "NAMING_SECONDS", -1.0)
    assert name_templates(sheets[:1], every) == []
    with pytest.raises(Stopped):
        name_templates(sheets, every, stop=lambda: True)


# ------------------------------------------------------------------ the agent


def _finished(answer):
    return answer["state"] == "done" and not answer.get("naming")


def _ask(client, scans, template=QUICK, until=_finished, timeout=60.0):  # noqa: F811
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get("/api/batches/form", params={"input": str(scans), "template": template})
        assert response.status_code == 200, response.text
        if until(response.json()):
            return response.json()
        time.sleep(0.05)
    raise AssertionError(response.json())


@pytest.fixture()
def looks(monkeypatch):
    """Every look really made: (scans folder, template folder)."""
    made = []
    real = form_look.look

    def counted(scans, template, *args, **kwargs):
        made.append((Path(scans).name, Path(template).parent.name))
        return real(scans, template, *args, **kwargs)

    monkeypatch.setattr(form_look, "look", counted)
    return made


def test_the_agent_says_it_and_names_the_template(client, drawn, tmp_path, looks):  # noqa: F811
    assert "formLook" in client.get("/system/paths").json()["features"]
    wrong, right = _fill(tmp_path / "wrong", drawn, ["exam"] * 9), _fill(tmp_path / "right", drawn, ["right"] * 9)
    answer = _ask(client, wrong)
    assert answer == {"state": "done", "verdict": "other", "looked": 5, "errors": 5, "noMarks": 0, "unsure": 0, "folders": [],
                      "named": [{"id": EXAM, "name": client.get(f"/api/templates/{EXAM}").json()["summary"]["name"]}]}
    assert _ask(client, right) == {"state": "done", "verdict": "fits", "looked": 1, "errors": 0, "noMarks": 0, "unsure": 0, "folders": []}
    assert _ask(client, wrong, EXAM)["verdict"] == "fits"
    # Kept for the same folder and template, however often it is asked.
    assert _ask(client, wrong) == answer and _ask(client, str(wrong) + os.sep) == answer
    assert looks == [("wrong", QUICK), ("right", QUICK), ("wrong", EXAM)]
    assert client.get("/api/batches/form", params={"input": str(wrong), "template": "no-such"}).status_code == 404
    for folder in (tmp_path / "gone", "scans", wrong / "0000.png"):
        assert _ask(client, folder)["verdict"] == "unknown"
    assert len(looks) == 3


def test_a_changed_folder_or_template_is_looked_at_again(client, drawn, tmp_path, looks, monkeypatch):  # noqa: F811
    from agent import form_looks

    scans = _fill(tmp_path / "scans", drawn, ["right"])
    assert _ask(client, scans)["verdict"] == "fits"
    (scans / "0000.png").unlink()
    _fill(scans, drawn, ["exam"] * 4)
    os.utime(scans, ns=(1, 1))
    assert _ask(client, scans)["verdict"] == "fits"  # scans being copied in: not again and again
    monkeypatch.setattr(form_looks, "SETTLED", -1.0)  # not 0: the clock may stand still between two calls
    assert _ask(client, scans)["verdict"] == "other"
    copy = client.post(f"/api/templates/{EXAM}/duplicate", json={"name": "Mine"}, headers=ORIGIN).json()["template"]["id"]
    assert _ask(client, scans, copy)["verdict"] == "fits"
    path = client.app.state.template_library.template_path(copy)
    os.utime(path, ns=(1, 1))
    count = len(looks)
    assert _ask(client, scans, copy)["verdict"] == "fits" and len(looks) == count + 1
    # Templates added or deleted: another may be the one to name.
    assert [item["id"] for item in _ask(client, scans)["named"]] == [copy]  # the user's own, not the built-in one too
    assert client.delete(f"/api/templates/{copy}", headers=ORIGIN).status_code == 200
    assert [item["id"] for item in _ask(client, scans)["named"]] == [EXAM]


def test_a_change_inside_a_bundle_is_seen_and_nothing_else_starts_a_look(client, drawn, tmp_path, looks, monkeypatch):  # noqa: F811
    from agent import form_looks

    monkeypatch.setattr(form_looks, "SETTLED", -1.0)  # not 0: the clock may stand still between two calls
    root = tmp_path / "Input"
    _fill(root / "MBDL001" / "Part 1", drawn, ["right"] * 3)
    odd = _fill(root / "MBDL002" / "Part 1", drawn, ["exam"] * 5)

    def told(count):
        """The answer, asked for twice, when ``count`` looks were made in all: the kept one serves."""
        verdicts = {_ask(client, root)["verdict"] for _ in range(2)}
        assert len(looks) == count and len(verdicts) == 1
        return verdicts.pop()

    assert told(1) == "some"
    times = [os.stat(folder).st_mtime_ns for folder in (root, odd.parent, odd)]
    for path in odd.iterdir():  # the right scans copied over them, under the same names: no folder changes
        shutil.copy(drawn["right"], path)
    assert [os.stat(folder).st_mtime_ns for folder in (root, odd.parent, odd)] == times
    assert told(2) == "fits"
    shutil.rmtree(odd)
    _fill(root / "MBDL002", drawn, ["exam"] * 5)  # other scans in the bundle: the scans folder itself does not change
    assert os.stat(root).st_mtime_ns == times[0]
    assert told(3) == "some"
    for path in (root / "MBDL002").iterdir():
        path.unlink()
    assert told(4) == "fits"
    _fill(root / "MBDL002", drawn, ["exam"] * 5)  # it was empty when it was looked at
    assert told(5) == "some"
    (root / "notes").mkdir()  # the scans folder itself, as before
    assert told(6) == "some"


class _Held:
    """A look that goes on until it is let go or stopped."""

    def __init__(self, monkeypatch):
        self.started, self.release, self.stopped = threading.Semaphore(0), threading.Event(), []
        monkeypatch.setattr(form_look, "look", self._look)

    def _look(self, scans, template, config, skip_dir, stop):
        self.started.release()
        while not self.release.wait(0.02):
            if stop():
                self.stopped.append(Path(scans).name)
                raise Stopped()
        return {"verdict": "fits", "looked": 1, "errors": 0, "noMarks": 0, "unsure": 0, "folders": [], "sheets": []}


def _until(condition, timeout=20.0):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.02)


def test_a_look_nobody_asks_about_any_more_ends(client, tmp_path, monkeypatch):  # noqa: F811
    from agent import form_looks

    held = _Held(monkeypatch)
    monkeypatch.setattr(form_looks, "ASKED_WITHIN", 0.3)
    folders = [tmp_path / name for name in ("one", "two", "three")]
    for folder in folders:
        folder.mkdir()
    looking = lambda answer: answer == {"state": "looking"}  # noqa: E731
    _ask(client, folders[0], until=looking)
    _ask(client, folders[1], until=looking)
    _ask(client, folders[2], until=looking)  # two at once at most: this one waits its turn
    assert held.started.acquire(timeout=10) and held.started.acquire(timeout=10) and not held.started.acquire(timeout=0.05)
    _until(lambda: sorted(held.stopped) == ["one", "two"])
    held.release.set()
    assert _ask(client, folders[2])["verdict"] == "fits" and _ask(client, folders[0])["verdict"] == "fits"


def test_a_drive_that_stopped_answering_gives_no_warning(client, tmp_path, monkeypatch):  # noqa: F811
    from agent import form_looks

    held = _Held(monkeypatch)
    _ask(client, tmp_path, until=lambda answer: answer["state"] == "looking")
    monkeypatch.setattr(form_looks, "GIVEN_UP", 0.0)
    assert _ask(client, tmp_path)["verdict"] == "unknown"
    held.release.set()


def test_whatever_goes_wrong_is_no_warning(client, tmp_path, monkeypatch, drawn):  # noqa: F811
    monkeypatch.setattr(form_look, "look", lambda *args: (_ for _ in ()).throw(ValueError("broken")))
    assert _ask(client, tmp_path)["verdict"] == "unknown"
    monkeypatch.undo()


def test_templates_that_cannot_be_listed_do_not_take_the_warning_away(client, drawn, tmp_path, monkeypatch):  # noqa: F811
    from src.generic.library import TemplateLibrary

    scans = _fill(tmp_path / "scans", drawn, ["exam"] * 3)
    monkeypatch.setattr(TemplateLibrary, "list", lambda self: (_ for _ in ()).throw(PermissionError(13, "held")))
    answer = _ask(client, scans)
    assert answer["verdict"] == "other" and "named" not in answer


def test_start_does_not_wait_for_the_look_and_ends_it(client, drawn, tmp_path, monkeypatch):  # noqa: F811
    from tests.test_bundle_batches import _session, _start
    from tests.test_generic_api import _wait_done

    scans = tmp_path / "1. Input"
    _fill(scans / "EBDL002", drawn, ["exam", "exam"])
    held = _Held(monkeypatch)
    _ask(client, scans, until=lambda answer: answer["state"] == "looking")
    assert held.started.acquire(timeout=10)
    session_id = _session(client)
    assert _start(client, session_id, scans, tmp_path / "2. Output", templateId=QUICK).status_code == 200  # warned or not
    _until(lambda: held.stopped == ["1. Input"])
    done = _wait_done(client, session_id)
    assert done["state"] == "done" and done["counts"]["error"] == done["counts"]["total"] == 2


def test_scans_that_are_moved_are_not_looked_at_and_forgotten(client, drawn, tmp_path, looks, monkeypatch):  # noqa: F811
    scans = _fill(tmp_path / "Input" / "EBDL002", drawn, ["exam"])
    assert _ask(client, scans)["verdict"] == "other" and _ask(client, scans.parent)["verdict"] == "other"
    moves = client.app.state.file_moves
    monkeypatch.setattr(moves, "busy_scans", lambda folder: "CRATOR is still moving the scans")
    assert _ask(client, scans)["verdict"] == "unknown"
    monkeypatch.undo()
    assert len(looks) == 2
    moves.scans_changed(scans)
    assert _ask(client, scans.parent)["verdict"] == "other"


def test_asking_is_not_written_in_the_log():
    from agent.log_filters import POLLING

    assert POLLING.match("/api/batches/form") and POLLING.match("/api/batches/count") and not POLLING.match("/api/batches/plan")
