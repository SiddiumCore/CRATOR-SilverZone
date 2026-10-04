"""Answer-key input/output.

* :func:`key_template_xlsx` writes a friendly Excel template (one row per
  question) with a "How to fill" sheet showing every answer syntax.
* :func:`import_key` reads an answer key from .xlsx/.xlsm/.csv/.tsv/.txt (and
  .xls when an xls engine is installed) in any of these layouts:

  - **template**: the file written by :func:`key_template_xlsx`
    (Question, Options, Answer | Answer A, Answer B..., Marks Correct,
    Marks Wrong, Marks Blank, Section, Bonus, Drop);
  - **long**: one row per (set, question): Set, Question, Answer, optional
    marks/section columns;
  - **wide**: one row per set: Set, Q1, Q2, ... (or the template's column
    names as headers);
  - **two-column**: question, answer -- with or without a header row.

  Question identifiers are matched leniently: exact column name, then
  case/punctuation-insensitive, then by number ("Q1", "1", "Question 1",
  "F001") -- by the number in the template's column names when every number
  in the file exists there, otherwise by position in the template's question
  order.
* :func:`key_from_sheet` builds a key set from one scanned master sheet.
"""

from __future__ import annotations

import csv
import io
import os
import re
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple, Union

from src.scoring.config import (
    AnswerSyntaxError,
    OptionSpace,
    format_number,
    is_numeric_question,
    parse_answer,
    parse_number,
)

TEMPLATE_SHEET = "Answer Key"
HELP_SHEET = "How to fill"

_QUESTION_ALIASES = {
    "question", "questions", "q", "qn", "qno", "qnum", "qnumber", "questionno", "questionnumber",
    "questionid", "ques", "quesno", "item", "itemno", "column", "field", "no", "number", "sno",
    "srno", "slno", "serial", "serialno",
}
_ANSWER_ALIASES = {
    "answer", "answers", "ans", "key", "answerkey", "correct", "correctanswer", "correctoption",
    "correctans", "correctresponse", "solution", "keyanswer", "rightanswer",
}
_SET_ALIASES = {
    "set", "setname", "setno", "paperset", "series", "version", "booklet", "bookletcode",
    "bookletseries", "testbooklet", "papercode", "testcode", "testset", "questionpaperset",
}
_OPTIONS_ALIASES = {"options", "choices", "values", "optionvalues"}
_CORRECT_ALIASES = {
    "markscorrect", "correctmarks", "marks", "mark", "positive", "positivemarks", "plus",
    "maxmarks", "score", "points", "weightage", "marksforcorrect",
}
_WRONG_ALIASES = {
    "markswrong", "wrongmarks", "negative", "negativemarks", "minus", "penalty", "deduction",
    "marksforwrong", "incorrectmarks",
}
_BLANK_ALIASES = {"marksblank", "blankmarks", "unattempted", "marksunattempted", "skipped", "skipmarks"}
_SECTION_ALIASES = {"section", "sectionname", "subject", "part"}
_BONUS_ALIASES = {"bonus"}
_DROP_ALIASES = {"drop", "dropped", "delete", "deleted", "exclude", "excluded", "cancel", "cancelled"}
_PER_SET_ANSWER = re.compile(
    r"^(?:answer|answers|ans|key|correct|set)\s*[-_:#(\[]*\s*(?:set\s*)?([a-z0-9]{1,12})\s*[)\]]*$",
    re.IGNORECASE,
)
_NUMBERED = re.compile(r"^[A-Za-z_.#\- ]{0,12}?\s*(\d{1,5})\s*[.)]?$")
_TRAILING_NUMBER = re.compile(r"(\d+)\s*$")
_YES = {"yes", "y", "true", "1", "x", "drop", "dropped"}


class KeyImportError(ValueError):
    """The file could not be read as an answer key."""


# ---------------------------------------------------------------------------
# Template
# ---------------------------------------------------------------------------


def _options_text(question: Mapping[str, Any]) -> str:
    if is_numeric_question(question):
        return "number"
    return " ".join(str(option) for option in question.get("options") or [])


def _answer_text(spec: Any) -> str:
    """Canonical config answer -> text a person can type back."""
    if spec is None:
        return ""
    if isinstance(spec, str):
        return spec
    try:
        key = parse_answer(spec, {"kind": "numeric", "options": []})
    except AnswerSyntaxError:
        return str(spec)
    return key.display if key is not None else ""


def _atomic_workbook_path(path: Path) -> Path:
    return path.with_name(f"{path.stem}.tmp-{os.getpid()}{path.suffix or '.xlsx'}")


def key_template_xlsx(
    path: Union[str, Path],
    questions_meta: Sequence[Mapping[str, Any]],
    sets: Optional[Sequence[str]] = None,
    config: Optional[Mapping[str, Any]] = None,
) -> Path:
    """Write an answer-key template workbook and return its path.

    ``sets`` defaults to ``["A"]`` (or the config's sets). With ``config`` the
    current answers, sections, marks and bonus/drop settings are filled in, so
    the file round-trips through :func:`import_key`.
    """
    import xlsxwriter

    path = Path(path)
    if sets is None:
        sets = list((config or {}).get("sets") or {}) or ["A"]
    sets = [str(name).strip() for name in sets if str(name).strip()] or ["A"]
    columns = [str(item["column"]) for item in questions_meta]
    if config and config.get("questions"):
        configured = [column for column in config["questions"] if column in columns]
        columns = configured + [column for column in columns if column not in configured]
    meta_by_column = {str(item["column"]): item for item in questions_meta}

    section_of: Dict[str, Dict[str, Any]] = {}
    for section in (config or {}).get("sections") or []:
        for column in section.get("questions") or []:
            section_of[column] = section
    overrides = (config or {}).get("overrides") or {}
    default_marks = (config or {}).get("marks") or {}

    temp = _atomic_workbook_path(path)
    workbook = xlsxwriter.Workbook(str(temp), {"strings_to_numbers": False, "strings_to_formulas": False,
                                               "strings_to_urls": False})
    try:
        header = workbook.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": "#1E3A8A",
                                      "border": 1, "border_color": "#1E3A8A", "valign": "vcenter",
                                      "text_wrap": True})
        text = workbook.add_format({"num_format": "@", "border": 1, "border_color": "#E5E7EB"})
        locked = workbook.add_format({"num_format": "@", "border": 1, "border_color": "#E5E7EB",
                                      "font_color": "#6B7280", "bg_color": "#F9FAFB"})
        answer = workbook.add_format({"num_format": "@", "border": 1, "border_color": "#BFDBFE",
                                      "bg_color": "#EFF6FF", "bold": True, "align": "center"})
        number = workbook.add_format({"num_format": "General", "border": 1, "border_color": "#E5E7EB",
                                      "align": "center"})
        sheet = workbook.add_worksheet(TEMPLATE_SHEET)
        answer_titles = ["Answer"] if len(sets) == 1 else [f"Answer {name}" for name in sets]
        titles = ["Question", "Options", *answer_titles, "Marks Correct", "Marks Wrong", "Marks Blank",
                  "Section", "Bonus", "Drop"]
        sheet.set_row(0, 30)
        for index, title in enumerate(titles):
            sheet.write_string(0, index, title, header)
        first_answer = 2
        after = first_answer + len(answer_titles)
        sheet_sets = (config or {}).get("sets") or {}
        for row, column in enumerate(columns, start=1):
            question = meta_by_column.get(column, {"column": column, "options": []})
            sheet.write_string(row, 0, column, locked)
            sheet.write_string(row, 1, _options_text(question), locked)
            for offset, name in enumerate(sets):
                spec = ((sheet_sets.get(name) or {}).get("answers") or {}).get(column)
                sheet.write_string(row, first_answer + offset, _answer_text(spec), answer)
            override = overrides.get(column) or {}
            if config:
                marks = dict((section_of.get(column) or {}).get("marks") or default_marks)
                marks.update(override.get("marks") or {})
                for offset, key in enumerate(("correct", "wrong", "blank")):
                    if marks.get(key) is not None:
                        sheet.write_number(row, after + offset, float(marks[key]), number)
                    else:
                        sheet.write_blank(row, after + offset, None, number)
            else:
                for offset in range(3):
                    sheet.write_blank(row, after + offset, None, number)
            sheet.write_string(row, after + 3, str((section_of.get(column) or {}).get("name") or ""), text)
            sheet.write_string(row, after + 4, str(override.get("bonus") or ""), text)
            sheet.write_string(row, after + 5, "yes" if override.get("drop") else "", text)
        last = max(1, len(columns))
        sheet.data_validation(1, after + 4, last, after + 4, {
            "validate": "list", "source": ["all", "attempted"], "ignore_blank": True,
            "input_title": "Bonus", "input_message": "all = everyone gets full marks\nattempted = full marks for any response",
        })
        sheet.data_validation(1, after + 5, last, after + 5, {
            "validate": "list", "source": ["yes"], "ignore_blank": True,
            "input_title": "Drop", "input_message": "yes = question removed from score and maximum",
        })
        sheet.data_validation(1, first_answer, last, after - 1, {
            "validate": "any", "input_title": "Answer",
            "input_message": "C  |  A|C (either)  |  AC (both)  |  * (bonus)\nNumeric: 12.5, 2.5 +- 0.01, 2.45..2.55",
        })
        sheet.freeze_panes(1, 1)
        widths = [12, 12, *([11] * len(answer_titles)), 9, 9, 9, 16, 11, 8]
        for index, width in enumerate(widths):
            sheet.set_column(index, index, width)
        sheet.autofilter(0, 0, last, len(titles) - 1)
        _write_help_sheet(workbook, len(sets) > 1)
    finally:
        workbook.close()
    os.replace(temp, path)
    return path


def _write_help_sheet(workbook: Any, multi_set: bool) -> None:
    sheet = workbook.add_worksheet(HELP_SHEET)
    title = workbook.add_format({"bold": True, "font_size": 16, "font_color": "#1E3A8A"})
    heading = workbook.add_format({"bold": True, "font_size": 12, "font_color": "#111827", "top": 1,
                                   "top_color": "#E5E7EB"})
    head = workbook.add_format({"bold": True, "bg_color": "#F3F4F6", "border": 1, "border_color": "#E5E7EB"})
    cell = workbook.add_format({"text_wrap": True, "valign": "top", "border": 1, "border_color": "#E5E7EB"})
    code = workbook.add_format({"font_name": "Consolas", "bold": True, "font_color": "#1D4ED8",
                                "valign": "top", "border": 1, "border_color": "#E5E7EB", "num_format": "@"})
    note = workbook.add_format({"text_wrap": True, "font_color": "#4B5563", "valign": "top"})
    sheet.set_column(0, 0, 34)
    sheet.set_column(1, 1, 26)
    sheet.set_column(2, 2, 62)
    row = 0
    sheet.write_string(row, 0, "How to fill the answer key", title)
    row += 2
    sheet.write_string(row, 0, "Answer syntax", heading)
    row += 1
    for index, text in enumerate(("You want", "Type in the Answer cell", "Notes")):
        sheet.write_string(row, index, text, head)
    examples = [
        ("One correct option", "C", "The usual case."),
        ("Any one of several options is accepted", "A|C", "Also A/C or A or C. A student who marks A or C gets full marks."),
        ("Several options are all required (multi-correct)", "AC", "Also A+C or A,C. Partial-credit schemes of the section apply."),
        ("Bonus: any response is correct", "*", "Also BONUS. A blank response still gets the blank marks."),
        ("Numeric answer, exact", "12.5", "01 = 1 and +2 = 2. Partly filled digits count as invalid."),
        ("Numeric answer with tolerance", "2.5 +- 0.01", "Also 2.5 ± 0.01. Accepts 2.49 to 2.51."),
        ("Numeric answer in a range", "2.45..2.55", "Also 2.45 to 2.55."),
        ("Several numeric answers accepted", "2|3", "Each alternative may also be a tolerance or a range."),
        ("Question not scored", "(leave empty)", "Questions without an answer are left out of the score and the maximum."),
    ]
    for label, syntax, notes in examples:
        row += 1
        sheet.write_string(row, 0, label, cell)
        sheet.write_string(row, 1, syntax, code)
        sheet.write_string(row, 2, notes, cell)
    row += 2
    sheet.write_string(row, 0, "Other columns (all optional)", heading)
    row += 1
    for index, text in enumerate(("Column", "Example", "Meaning")):
        sheet.write_string(row, index, text, head)
    columns = [
        ("Marks Correct / Wrong / Blank", "4 / -1 / 0", "Marks for this question. Empty = the section or default marks set in CRATOR."),
        ("Section", "Physics", "Groups questions into sections. Questions of one section usually share marks."),
        ("Bonus", "all", "all = everyone gets full marks; attempted = full marks for any response."),
        ("Drop", "yes", "Removes the question from every score and from the maximum marks."),
    ]
    if multi_set:
        columns.insert(0, ("Answer A, Answer B, ...", "C", "One answer column per question-paper set."))
    for label, example, meaning in columns:
        row += 1
        sheet.write_string(row, 0, label, cell)
        sheet.write_string(row, 1, example, code)
        sheet.write_string(row, 2, meaning, cell)
    row += 2
    sheet.write_string(row, 0, "Other file layouts CRATOR can import", heading)
    layouts = [
        "Two columns: question, answer (a header row is optional).",
        "Long: one row per set and question with columns Set, Question, Answer.",
        "Wide: one row per set with columns Set, Q1, Q2, Q3 ...",
        "Questions can be written as Q1, 1, Question 1 or the template's own names (e.g. F001).",
        "Files can be .xlsx or .csv. Old .xls files: open in Excel and save as .xlsx.",
    ]
    for text in layouts:
        row += 1
        sheet.merge_range(row, 0, row, 2, text, note)


# ---------------------------------------------------------------------------
# Reading files
# ---------------------------------------------------------------------------


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        return format_number(value) if value == value else ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value).strip()


def _trim(rows: List[List[str]]) -> List[List[str]]:
    rows = [list(row) for row in rows]
    while rows and not any(cell for cell in rows[-1]):
        rows.pop()
    width = 0
    for row in rows:
        for index in range(len(row) - 1, -1, -1):
            if row[index]:
                width = max(width, index + 1)
                break
    return [row[:width] + [""] * (width - len(row[:width])) for row in rows]


def _read_xlsx(data: bytes) -> List[Tuple[str, List[List[str]]]]:
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # zipfile.BadZipFile, InvalidFileException, ...
        raise KeyImportError(f"This Excel file could not be opened ({exc.__class__.__name__}).") from None
    try:
        tables = []
        for worksheet in workbook.worksheets:
            rows = [[_cell_text(value) for value in row] for row in worksheet.iter_rows(values_only=True)]
            tables.append((worksheet.title, _trim(rows)))
        return tables
    finally:
        workbook.close()


def _read_xls(data: bytes) -> List[Tuple[str, List[List[str]]]]:
    try:
        import pandas as pd

        frames = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=object)
    except ImportError:
        raise KeyImportError(
            "Old Excel 97-2003 (.xls) files cannot be read on this computer. "
            "Open the file in Excel and use Save As > Excel Workbook (.xlsx) or CSV, then import that."
        ) from None
    except Exception as exc:
        raise KeyImportError(f"This .xls file could not be read ({exc.__class__.__name__}).") from None
    tables = []
    for name, frame in frames.items():
        rows = [[_cell_text(None if (isinstance(value, float) and value != value) else value) for value in row]
                for row in frame.itertuples(index=False, name=None)]
        tables.append((str(name), _trim(rows)))
    return tables


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _read_csv(data: bytes) -> List[List[str]]:
    text = _decode(data)
    sample = "\n".join(text.splitlines()[:20])
    delimiter = max((",", ";", "\t", "|"), key=lambda char: sample.count(char))
    if sample.count(delimiter) == 0:
        delimiter = ","
    if delimiter == "|" and sample.count(",") + sample.count(";") + sample.count("\t") > 0:
        delimiter = max((",", ";", "\t"), key=lambda char: sample.count(char))
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    return _trim([[cell.strip() for cell in row] for row in reader])


def _load_tables(source: Union[str, Path, bytes, bytearray], filename: Optional[str]) -> List[Tuple[str, List[List[str]]]]:
    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
        name = filename or "answer-key.xlsx"
    else:
        path = Path(source)
        if not path.is_file():
            raise KeyImportError(f"File not found: {path}")
        data = path.read_bytes()
        name = filename or path.name
    if not data:
        raise KeyImportError("The file is empty.")
    suffix = Path(name).suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        return _read_xlsx(data)
    if suffix == ".xls":
        if data[:2] == b"PK":  # an .xlsx renamed to .xls
            return _read_xlsx(data)
        return _read_xls(data)
    if suffix in (".csv", ".tsv", ".txt", ""):
        return [("csv", _read_csv(data))]
    raise KeyImportError(f"Unsupported file type '{suffix}'. Use .xlsx or .csv.")


def _pick_table(tables: List[Tuple[str, List[List[str]]]]) -> List[List[str]]:
    for name, rows in tables:
        if name.strip().lower() == TEMPLATE_SHEET.lower() and rows:
            return rows
    for name, rows in tables:
        if name.strip().lower() != HELP_SHEET.lower() and any(any(row) for row in rows):
            return rows
    raise KeyImportError("The file has no data.")


# ---------------------------------------------------------------------------
# Question matching
# ---------------------------------------------------------------------------


def _compact(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


class QuestionMatcher:
    """Lenient mapping of file question labels to template question columns."""

    def __init__(self, questions_meta: Sequence[Mapping[str, Any]]) -> None:
        self.columns: List[str] = [str(item["column"]) for item in questions_meta]
        self.meta: Dict[str, Mapping[str, Any]] = {str(item["column"]): item for item in questions_meta}
        self._exact = set(self.columns)
        self._lower: Dict[str, str] = {}
        self._compact: Dict[str, str] = {}
        for column in self.columns:
            self._lower.setdefault(column.lower(), column)
            self._compact.setdefault(_compact(column), column)
        numbers: Dict[int, List[str]] = {}
        for column in self.columns:
            match = _TRAILING_NUMBER.search(column)
            if match:
                numbers.setdefault(int(match.group(1)), []).append(column)
        self._by_number = {number: items[0] for number, items in numbers.items() if len(items) == 1}

    def direct(self, label: str) -> Optional[str]:
        """Match by name only (exact, case-insensitive, punctuation-insensitive)."""
        text = str(label).strip()
        if not text:
            return None
        if text in self._exact:
            return text
        if text.lower() in self._lower:
            return self._lower[text.lower()]
        return self._compact.get(_compact(text))

    @staticmethod
    def number_of(label: str) -> Optional[int]:
        match = _NUMBERED.match(str(label).strip())
        return int(match.group(1)) if match else None

    def resolve_all(self, labels: Iterable[str]) -> Dict[str, Optional[str]]:
        """Resolve every label, choosing number-vs-position mapping once for the file."""
        labels = list(dict.fromkeys(str(label).strip() for label in labels if str(label).strip()))
        result: Dict[str, Optional[str]] = {}
        pending: Dict[str, int] = {}
        for label in labels:
            column = self.direct(label)
            if column is not None:
                result[label] = column
                continue
            number = self.number_of(label)
            if number is None:
                result[label] = None
            else:
                pending[label] = number
        if pending:
            numbers = set(pending.values())
            by_name = bool(self._by_number) and numbers <= set(self._by_number)
            by_position = all(1 <= number <= len(self.columns) for number in numbers)
            for label, number in pending.items():
                if by_name:
                    result[label] = self._by_number[number]
                elif by_position:
                    result[label] = self.columns[number - 1]
                else:
                    result[label] = self._by_number.get(number)
        return result


# ---------------------------------------------------------------------------
# Interpreting a table
# ---------------------------------------------------------------------------


def _header_role(cell: str) -> Optional[Tuple[str, Optional[str]]]:
    """Classify a header cell: ``(role, set_name)``."""
    token = _compact(cell)
    if not token:
        return None
    for role, aliases in (
        ("question", _QUESTION_ALIASES),
        ("answer", _ANSWER_ALIASES),
        ("set", _SET_ALIASES),
        ("options", _OPTIONS_ALIASES),
        ("correct", _CORRECT_ALIASES),
        ("wrong", _WRONG_ALIASES),
        ("blank", _BLANK_ALIASES),
        ("section", _SECTION_ALIASES),
        ("bonus", _BONUS_ALIASES),
        ("drop", _DROP_ALIASES),
    ):
        if token in aliases:
            return role, None
    match = _PER_SET_ANSWER.match(str(cell).strip())
    if match:
        return "set_answer", _set_name(match.group(1))
    return None


def _set_name(text: str) -> str:
    text = str(text).strip()
    return text.upper() if len(text) == 1 else text


def _find_header(rows: List[List[str]], matcher: QuestionMatcher) -> Optional[Tuple[int, Dict[int, Tuple[str, Optional[str]]]]]:
    """Locate the header row in the first rows: ``(row index, {column: role})``.

    A header either names a question column (template / long / two-column),
    or is a wide header: a Set column and/or three or more question labels.
    """
    for index, row in enumerate(rows[:15]):
        roles = {position: role for position, cell in enumerate(row) if (role := _header_role(cell))}
        kinds = {role for role, _name in roles.values()}
        if "question" in kinds and ({"answer", "set_answer"} & kinds or len([c for c in row if c]) >= 2):
            return index, roles
        labels = [cell for position, cell in enumerate(row) if cell and position not in roles]
        question_like = sum(1 for label in labels if matcher.direct(label) or matcher.number_of(label))
        if "set" in kinds and labels and question_like >= max(1, len(labels) // 2):
            return index, roles
        if not roles and question_like >= 3 and question_like >= 0.6 * len(labels):
            return index, roles
    return None


class _Collector:
    """Accumulates answers, marks, sections and flags with row-aware warnings."""

    def __init__(self, matcher: QuestionMatcher) -> None:
        self.matcher = matcher
        self.sets: Dict[str, Dict[str, Any]] = {}
        self.seen: Dict[Tuple[str, str], int] = {}
        self.marks: Dict[str, Dict[str, float]] = {}
        self.section: Dict[str, str] = {}
        self.bonus: Dict[str, str] = {}
        self.drop: Dict[str, bool] = {}
        # Override fields a question's row gives a value for (an empty cell states nothing).
        self.stated: Dict[str, set] = {}
        self.warnings: List[str] = []

    def warn(self, message: str) -> None:
        if message not in self.warnings and len(self.warnings) < 200:
            self.warnings.append(message)

    def answer(self, set_name: str, column: str, value: str, where: str) -> None:
        set_name = set_name or "A"
        answers = self.sets.setdefault(set_name, {"answers": {}})["answers"]
        if not str(value).strip():
            return
        if (set_name, column) in self.seen:
            self.warn(f"{where}: {column} appears again for set {set_name}; the first answer (row {self.seen[(set_name, column)]}) is kept")
            return
        try:
            key = parse_answer(value, self.matcher.meta.get(column))
        except AnswerSyntaxError as exc:
            self.warn(f"{where} ({column}): {exc}")
            return
        if key is None:
            return
        self.seen[(set_name, column)] = int(re.sub(r"\D", "", where) or 0)
        answers[column] = key.spec

    def details(self, column: str, cells: Mapping[str, str], where: str) -> None:
        marks = {}
        for role in ("correct", "wrong", "blank"):
            text = cells.get(role, "")
            if text:
                number = parse_number(text)
                if number is None:
                    self.warn(f"{where} ({column}): marks '{text}' is not a number; ignored")
                else:
                    marks[role] = number
        if marks and column not in self.marks:
            self.marks[column] = marks
        if marks:
            self.stated.setdefault(column, set()).add("marks")
        section = cells.get("section", "").strip()
        if section and column not in self.section:
            self.section[column] = section[:60]
        bonus = cells.get("bonus", "").strip().lower()
        if bonus:
            understood = True
            if bonus in ("all", "yes", "y", "true", "1", "x", "everyone"):
                self.bonus[column] = "all"
            elif bonus in ("attempted", "attempt", "any"):
                self.bonus[column] = "attempted"
            elif bonus not in ("no", "n", "false", "0", "none"):
                self.warn(f"{where} ({column}): bonus '{bonus}' not understood (use all or attempted)")
                understood = False
            if understood:  # "no" states it too: no bonus
                self.stated.setdefault(column, set()).add("bonus")
        drop = cells.get("drop", "").strip().lower()
        if drop in _YES:
            self.drop[column] = True
        if drop:  # any other value: not dropped
            self.stated.setdefault(column, set()).add("drop")

    def result(self, layout: str) -> Dict[str, Any]:
        sections: List[Dict[str, Any]] = []
        order: List[str] = []
        for column in self.matcher.columns:
            name = self.section.get(column)
            if name and name not in order:
                order.append(name)
        overrides: Dict[str, Dict[str, Any]] = {}
        triple = lambda marks: tuple(sorted(marks.items()))  # noqa: E731
        for name in order:
            members = [column for column in self.matcher.columns if self.section.get(column) == name]
            with_marks = [triple(self.marks[column]) for column in members if column in self.marks]
            section: Dict[str, Any] = {"name": name, "questions": members}
            common = Counter(with_marks).most_common(1)[0][0] if with_marks else None
            if common:
                section["marks"] = dict(common)
            for column in members:
                if column in self.marks and triple(self.marks[column]) != common:
                    overrides.setdefault(column, {})["marks"] = dict(self.marks[column])
            sections.append(section)
        loose = [column for column in self.matcher.columns if column not in self.section and column in self.marks]
        default_marks = None
        if loose:
            common = Counter(triple(self.marks[column]) for column in loose).most_common(1)[0][0]
            default_marks = dict(common)
            for column in loose:
                if triple(self.marks[column]) != common:
                    overrides.setdefault(column, {})["marks"] = dict(self.marks[column])
        for column, mode in self.bonus.items():
            overrides.setdefault(column, {})["bonus"] = mode
        for column in self.drop:
            overrides.setdefault(column, {})["drop"] = True
        ordered_overrides = {column: overrides[column] for column in self.matcher.columns if column in overrides}
        sets = {}
        for name, body in self.sets.items():
            answers = body["answers"]
            sets[name] = {"answers": {column: answers[column] for column in self.matcher.columns if column in answers}}
        count = sum(len(body["answers"]) for body in sets.values())
        if not count:
            self.warn("No answers were found in the file")
        return {
            "sets": sets,
            "sections": sections,
            "overrides": ordered_overrides,
            "marks": default_marks,
            # Per question, the override fields ("marks", "bonus", "drop") its row
            # gives: merging into a config replaces those and keeps the others.
            "stated": {column: sorted(self.stated[column]) for column in self.matcher.columns if column in self.stated},
            "warnings": list(self.warnings),
            "layout": layout,
            "count": count,
        }


def _row_cells(row: List[str], roles: Mapping[int, Tuple[str, Optional[str]]]) -> Dict[str, str]:
    cells: Dict[str, str] = {}
    for position, (role, _name) in roles.items():
        if position < len(row) and role not in cells:
            cells[role] = row[position]
    return cells


def _resolve(collector: _Collector, labels: Iterable[str]) -> Dict[str, Optional[str]]:
    return collector.matcher.resolve_all(labels)


def _import_by_rows(rows: List[List[str]], header_index: int, roles: Dict[int, Tuple[str, Optional[str]]],
                    collector: _Collector) -> str:
    """Template / long / two-column-with-header layouts (one row per question)."""
    question_col = next(position for position, (role, _name) in roles.items() if role == "question")
    set_col = next((position for position, (role, _name) in roles.items() if role == "set"), None)
    answer_cols = [(position, None) for position, (role, _name) in roles.items() if role == "answer"]
    answer_cols += [(position, name) for position, (role, name) in roles.items() if role == "set_answer"]
    header = rows[header_index]
    if not answer_cols:
        # Unrecognised headers next to a question column: each becomes an answer column.
        unknown = [position for position, cell in enumerate(header) if cell and position not in roles]
        if len(unknown) == 1:
            answer_cols = [(unknown[0], None)]
        else:
            answer_cols = [(position, _set_name(header[position])) for position in unknown]
    if not answer_cols:
        raise KeyImportError("No answer column was found (expected a column named Answer).")
    if len(answer_cols) > 1 and any(name is None for _position, name in answer_cols):
        answer_cols = [(position, name or "A") for position, name in answer_cols]
    body = rows[header_index + 1:]
    labels = [row[question_col] for row in body if question_col < len(row)]
    resolved = _resolve(collector, labels)
    layout = "long" if set_col is not None else ("template" if any(r in ("correct", "section", "bonus", "drop", "options") for r, _ in roles.values()) else "two-column")
    for offset, row in enumerate(body):
        where = f"Row {header_index + offset + 2}"
        label = row[question_col].strip() if question_col < len(row) else ""
        if not label and not any(row):
            continue
        column = resolved.get(label)
        if column is None:
            if label:
                collector.warn(f"{where}: '{label}' does not match any question in this template")
            continue
        for position, set_name in answer_cols:
            value = row[position] if position < len(row) else ""
            if set_col is not None:
                set_name = _set_name(row[set_col]) if set_col < len(row) and row[set_col].strip() else "A"
            collector.answer(set_name or "A", column, value, where)
        collector.details(column, _row_cells(row, roles), where)
    return layout


def _import_wide(rows: List[List[str]], header_index: int, roles: Dict[int, Tuple[str, Optional[str]]],
                 collector: _Collector) -> str:
    header = rows[header_index]
    set_col = next((position for position, (role, _name) in roles.items() if role == "set"), None)
    question_positions = [position for position, cell in enumerate(header) if cell and position not in roles]
    resolved = _resolve(collector, [header[position] for position in question_positions])
    for position in question_positions:
        if resolved.get(header[position].strip()) is None:
            collector.warn(f"Column '{header[position]}' does not match any question in this template")
    body = [row for row in rows[header_index + 1:] if any(row)]
    if set_col is None and len(body) > 1:
        collector.warn(f"{len(body)} answer rows but no Set column; they were named A, B, C ...")
    for offset, row in enumerate(body):
        where = f"Row {header_index + offset + 2}"
        if set_col is not None and set_col < len(row) and row[set_col].strip():
            set_name = _set_name(row[set_col])
        else:
            set_name = chr(ord("A") + offset) if offset < 26 else f"Set {offset + 1}"
        for position in question_positions:
            column = resolved.get(header[position].strip())
            if column is not None and position < len(row):
                collector.answer(set_name, column, row[position], where)
    return "wide"


def _import_headerless(rows: List[List[str]], collector: _Collector) -> str:
    """Two columns (question, answer) without a recognisable header, or one row of answers."""
    body = [row for row in rows if any(row)]
    if not body:
        raise KeyImportError("The file has no data.")
    matcher = collector.matcher
    first_cells = [row[0] for row in body]
    resolved = _resolve(collector, first_cells)
    if len(body[0]) >= 2 and sum(1 for cell in first_cells if resolved.get(cell.strip())) >= max(1, len(body) // 2):
        start = 0
        if resolved.get(first_cells[0].strip()) is None:
            start = 1  # an unrecognised header row such as "Item, Correct"
        for offset, row in enumerate(body[start:], start=start):
            where = f"Row {offset + 1}"
            column = resolved.get(row[0].strip())
            if column is None:
                if row[0].strip():
                    collector.warn(f"{where}: '{row[0]}' does not match any question in this template")
                continue
            collector.answer("A", column, row[1] if len(row) > 1 else "", where)
        return "two-column"
    if len(body) == 1 or (len(body) <= 26 and all(len(row) >= len(matcher.columns) * 0.5 for row in body)):
        # Answers only, in question order: one row per set.
        for offset, row in enumerate(body):
            set_name = chr(ord("A") + offset)
            for position, value in enumerate(row[: len(matcher.columns)]):
                collector.answer(set_name, matcher.columns[position], value, f"Row {offset + 1}")
        if len(body) > 1:
            collector.warn(f"{len(body)} rows of answers without question labels; read as sets A, B, C ...")
        else:
            collector.warn("The file has no question labels; answers were read in template question order")
        return "answers-only"
    raise KeyImportError(
        "The answer key layout was not recognised. Use the CRATOR template, or columns Question and Answer."
    )


def import_key(
    path_or_bytes: Union[str, Path, bytes, bytearray],
    filename: Optional[str] = None,
    questions_meta: Optional[Sequence[Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    """Read an answer key file.

    Returns ``{"sets": {name: {"answers": {...}}}, "sections": [...],
    "overrides": {...}, "marks": {...} | None, "stated": {column: [...]},
    "warnings": [...],
    "layout": "template" | "long" | "wide" | "two-column" | "answers-only",
    "count": answers}``. Answers use canonical config syntax; ``sections`` and
    ``overrides`` use the config shapes and can be merged into a config.
    ``stated`` lists, per question, the override fields its row gives a value
    for (``marks``, ``bonus``, ``drop``; "no" counts): only those replace a
    config's own.
    Raises :class:`KeyImportError` when the file cannot be read at all.
    """
    matcher = QuestionMatcher(list(questions_meta or []))
    if not matcher.columns:
        raise KeyImportError("The template has no question columns to match an answer key against.")
    rows = _pick_table(_load_tables(path_or_bytes, filename))
    collector = _Collector(matcher)
    header = _find_header(rows, matcher)
    if header is None:
        layout = _import_headerless(rows, collector)
    else:
        index, roles = header
        kinds = {role for role, _name in roles.values()}
        if "question" in kinds:
            layout = _import_by_rows(rows, index, roles, collector)
        else:
            layout = _import_wide(rows, index, roles, collector)
    return collector.result(layout)


# ---------------------------------------------------------------------------
# Master sheet
# ---------------------------------------------------------------------------


def key_from_sheet(
    sheet_values: Mapping[str, Any], questions_meta: Sequence[Mapping[str, Any]]
) -> Dict[str, Any]:
    """Build a key set from a scanned master answer sheet.

    ``sheet_values`` is a sheet's ``values`` dict (a whole sheet dict with a
    ``values`` key is accepted too). Multi-marked questions become
    multi-correct keys ("AC"); blank or unreadable questions are reported.
    Returns ``{"answers": {...}, "warnings": [...], "blank": [...],
    "multi": [...], "invalid": [...]}``.
    """
    if isinstance(sheet_values.get("values"), Mapping):
        sheet_values = sheet_values["values"]
    answers: Dict[str, Any] = {}
    blank: List[str] = []
    multi: List[str] = []
    invalid: List[str] = []
    for question in questions_meta:
        column = str(question["column"])
        raw = str(sheet_values.get(column, "") or "").strip()
        if is_numeric_question(question):
            if not raw or all(char in "? " for char in raw):
                blank.append(column)
                continue
            number = parse_number(raw) if "*" not in raw and "?" not in raw else None
            if number is None:
                invalid.append(column)
                continue
            answers[column] = {"value": number, "tol": 0.0}
            continue
        space = OptionSpace(question.get("options") or ())
        tokens = space.split(raw)
        if tokens is None:
            invalid.append(column)
        elif not tokens:
            blank.append(column)
        else:
            answers[column] = space.join(tokens)
            if len(set(tokens)) > 1:
                multi.append(column)
    warnings = []
    if blank:
        warnings.append(f"{len(blank)} question(s) are blank on the master sheet: {', '.join(blank[:10])}"
                        + (" ..." if len(blank) > 10 else ""))
    if multi:
        warnings.append(f"{len(multi)} question(s) have several marks and became multi-correct answers: "
                        f"{', '.join(multi[:10])}" + (" ..." if len(multi) > 10 else ""))
    if invalid:
        warnings.append(f"{len(invalid)} question(s) could not be read: {', '.join(invalid[:10])}"
                        + (" ..." if len(invalid) > 10 else ""))
    return {"answers": answers, "warnings": warnings, "blank": blank, "multi": multi, "invalid": invalid}
