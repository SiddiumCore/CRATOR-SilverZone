"""Where the result files' columns go, CRATOR's own (File, Error, Status, ...) among the template's (owner,
10 November 2026: "reorder the file path column or the error column ... so that next time the csv or other
files be in that order"). ``src/generic/result_layout.py``."""

from __future__ import annotations

from src.generic import result_layout as rl

COLUMNS = ["Roll", "Q1", "Q2", "Mobile"]
DEFAULT = ["File", "Roll", "Q1", "Q2", "Mobile", "Error", "Status", "Review Notes", "Folder", "File Path"]


def F(key):
    return {"fixed": key}


def test_without_a_saved_order_the_files_keep_the_order_they_always_had():
    assert rl.header(rl.resolve(None, COLUMNS, False)) == DEFAULT
    assert rl.header(rl.resolve([], COLUMNS, True)) == DEFAULT + ["Handwriting To Check"]


def test_file_path_and_error_can_go_anywhere():
    saved = [F("path"), F("file"), F("error"), "Roll", "Q1", "Q2", "Mobile", F("status"), F("notes"), F("folder")]
    assert rl.header(rl.resolve(saved, COLUMNS, False)) == [
        "File Path", "File", "Error", "Roll", "Q1", "Q2", "Mobile", "Status", "Review Notes", "Folder"]
    # Between two template columns too.
    saved = [F("file"), "Roll", F("error"), "Q1", "Q2", "Mobile", F("status"), F("notes"), F("folder"), F("path")]
    assert rl.header(rl.resolve(saved, COLUMNS, False))[:4] == ["File", "Roll", "Error", "Q1"]


def test_the_template_columns_fill_their_places_in_their_own_order():
    """The drawer's Layers reordered the template's columns since: CRATOR's columns keep their places."""
    saved = [F("file"), "Roll", F("error"), "Q1", "Q2", "Mobile", F("status"), F("notes"), F("folder"), F("path")]
    assert rl.header(rl.resolve(saved, ["Q2", "Q1", "Roll", "Mobile"], False))[:5] == ["File", "Q2", "Error", "Q1", "Roll"]


def test_a_column_added_since_goes_after_the_last_template_column_and_a_removed_one_goes():
    saved = [F("path"), F("file"), "Roll", "Q1", F("error"), F("status"), F("notes"), F("folder")]
    assert rl.header(rl.resolve(saved, ["Roll", "Q1", "Q3"], False)) == [
        "File Path", "File", "Roll", "Q1", "Q3", "Error", "Status", "Review Notes", "Folder"]
    assert rl.header(rl.resolve(saved, ["Q1"], False)) == ["File Path", "File", "Q1", "Error", "Status", "Review Notes", "Folder"]


def test_a_template_column_named_like_a_crator_column_is_still_a_template_column():
    saved = [F("error"), F("file"), "Error", F("status"), F("notes"), F("folder"), F("path")]
    layout = rl.resolve(saved, ["Error"], False)
    assert rl.header(layout) == ["Error", "File", "Error", "Status", "Review Notes", "Folder", "File Path"]
    assert [rl.fixed_key(item) for item in layout][:3] == ["error", "file", None]


def test_handwriting_to_check_takes_its_usual_place_when_the_order_was_saved_without_it():
    saved = [F("path"), F("file"), "Roll", F("error"), F("status"), F("notes"), F("folder")]
    assert rl.header(rl.resolve(saved, ["Roll"], True)) == [
        "File Path", "File", "Roll", "Error", "Status", "Review Notes", "Folder", "Handwriting To Check"]
    # Saved with it, used without it: dropped.
    assert "Handwriting To Check" not in rl.header(rl.resolve(saved + [F("check")], ["Roll"], False))


def test_a_layout_naming_no_template_column_puts_them_after_file():
    assert rl.header(rl.resolve([F("path"), F("file")], ["Roll"], False)) == [
        "File Path", "File", "Roll", "Error", "Status", "Review Notes", "Folder"]


def test_junk_and_repeats_are_dropped():
    assert rl.clean_layout(["Roll", "Roll", F("file"), {"fixed": "nope"}, {"other": 1}, 3, None, "", F("file")]) == ["Roll", F("file")]
    assert rl.clean_layout("not a list") == []


def test_a_template_keeps_no_layout_for_the_default_order():
    assert rl.for_template(rl.default_layout(COLUMNS, True), COLUMNS) == []
    assert rl.for_template(rl.default_layout(COLUMNS, False), COLUMNS) == []
    moved = [F("path")] + rl.default_layout(COLUMNS, True)[:-2] + [F("check")]
    assert rl.for_template(moved + ["Gone"], COLUMNS) == moved


# ------------------------------------------------------------- titles ("also renamable")


def test_a_title_changes_only_the_header():
    titles = {"columns": {"Mobile": "Mobile Number"}, "fixed": {"path": "Image Path"}}
    assert rl.header(rl.resolve(None, COLUMNS, False), rl.clean_titles(titles)) == [
        "File", "Roll", "Q1", "Q2", "Mobile Number", "Error", "Status", "Review Notes", "Folder", "Image Path"]


def test_titles_are_cleaned_and_their_own_name_or_a_blank_gives_the_name_back():
    raw = {"columns": {"Roll": "  Roll   No ", "Q1": "Q1", "Q2": " "}, "fixed": {"file": "File", "nope": "X", "error": "Problem"}, "other": {}}
    assert rl.clean_titles(raw) == {"columns": {"Roll": "Roll No"}, "fixed": {"error": "Problem"}}
    assert rl.clean_titles({"columns": {"Roll": "Roll.No"}}) == {}  # Access refuses "."
    assert rl.clean_titles("nonsense") == {}


def test_what_access_cannot_take_is_refused_with_the_reason():
    assert rl.title_problem("Roll No (2026)") is None
    for bad in ("Roll.No", "A!", "a[b]", 'say "x"', "tab\there", "x" * 65):
        assert rl.title_problem(bad), bad


def test_a_new_title_may_not_take_another_columns_title():
    layout = rl.resolve(None, COLUMNS, False)
    assert rl.title_clashes(layout, {"columns": {"Mobile": "roll"}}) == ["roll"]
    assert rl.title_clashes(layout, {"fixed": {"path": "Folder"}}) == ["folder"]
    assert rl.title_clashes(layout, {"columns": {"Mobile": "Phone"}, "fixed": {"path": "Mobile"}}) == []
    # A clash the template already had (a column named "Error") is not a new title's doing.
    assert rl.title_clashes(rl.resolve(None, ["Error"], False), {}) == []


def test_a_template_keeps_the_titles_of_its_own_columns():
    raw = {"columns": {"Roll": "Roll No", "Gone": "X"}, "fixed": {"path": "Image Path"}}
    assert rl.titles_for(raw, COLUMNS) == {"columns": {"Roll": "Roll No"}, "fixed": {"path": "Image Path"}}
    assert rl.titles_for({"columns": {"Gone": "X"}}, COLUMNS) == {}
