"""Excel workbook of evaluation results (xlsxwriter).

Sheets: Results, Responses, Question Analysis, Summary, Answer Key, Settings.

Every sheet is written strictly row by row and never uses ``merge_range`` or
``add_table``, so the workbook can switch to xlsxwriter's ``constant_memory``
mode for very large runs (grouped header cells use "centre across selection"
instead of merged cells). The file is written to a temporary name and then
atomically moved into place.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

from src.scoring.config import format_number, scheme_summary
from src.scoring.engine import FLAG_TEXT, ranked_students

_LARGE_CELL_COUNT = 600_000  # switch to constant_memory above this many response cells

PALETTE = {
    "ink": "#111827",
    "muted": "#6B7280",
    "line": "#E5E7EB",
    "head": "#1E3A8A",
    "head_soft": "#DBEAFE",
    "zebra": "#F9FAFB",
}
VERDICT_STYLE = {
    "correct": ("#DCFCE7", "#166534"),
    "wrong": ("#FEE2E2", "#991B1B"),
    "invalid": ("#FEE2E2", "#991B1B"),
    "blank": ("#F3F4F6", "#6B7280"),
    "multi": ("#FEF3C7", "#92400E"),
    "partial": ("#DBEAFE", "#1E40AF"),
    "bonus": ("#DBEAFE", "#1E40AF"),
    "dropped": ("#FFFFFF", "#9CA3AF"),
    "ignored": ("#FFFFFF", "#9CA3AF"),
}
STUDENT_FLAG_TEXT = {
    "review": "OMR review pending",
    "absent": "Absent / unreadable",
    "unknown_set": "Unknown or unkeyed set (not scored)",
    "default_set": "Set unreadable or not marked (default set used)",
    "grace": "Grace marks",
}


class _Formats:
    """All cell formats of the workbook, created once."""

    def __init__(self, workbook: Any, decimals: bool) -> None:
        add = workbook.add_format
        border = {"border": 1, "border_color": PALETTE["line"]}
        self.title = add({"bold": True, "font_size": 16, "font_color": PALETTE["head"]})
        self.subtitle = add({"font_color": PALETTE["muted"]})
        self.section = add({"bold": True, "font_size": 12, "font_color": PALETTE["ink"], "bottom": 2,
                            "bottom_color": PALETTE["head"]})
        self.group = add({"bold": True, "font_color": PALETTE["head"], "bg_color": PALETTE["head_soft"],
                          "center_across": True, **border})
        self.group_blank = add({"bg_color": "#FFFFFF", **border})
        self.header = add({"bold": True, "font_color": "#FFFFFF", "bg_color": PALETTE["head"], "text_wrap": True,
                           "valign": "vcenter", "align": "center", "border": 1, "border_color": "#1E40AF"})
        self.header_left = add({"bold": True, "font_color": "#FFFFFF", "bg_color": PALETTE["head"],
                                "text_wrap": True, "valign": "vcenter", "border": 1, "border_color": "#1E40AF"})
        self.text = add({"num_format": "@", **border})
        self.text_center = add({"num_format": "@", "align": "center", **border})
        self.integer = add({"num_format": "0", "align": "center", **border})
        # Ranks: whole numbers, or halves with fractional ranking (2.5 must not show as 3).
        self.rank = add({"num_format": "General", "align": "center", **border})
        self.marks = add({"num_format": "0.00" if decimals else "0", "align": "center", **border})
        self.marks_bold = add({"num_format": "0.00" if decimals else "0", "align": "center", "bold": True, **border})
        self.two = add({"num_format": "0.00", "align": "center", **border})
        self.three = add({"num_format": "0.000", "align": "center", **border})
        self.share = add({"num_format": "0.0%", "align": "center", **border})
        self.share_key = add({"num_format": "0.0%", "align": "center", "bold": True, "bg_color": "#DCFCE7",
                              "font_color": "#166534", **border})
        self.label = add({"bold": True, "font_color": PALETTE["ink"], **border})
        self.value = add({"align": "left", **border})
        self.value_two = add({"num_format": "0.00", "align": "left", **border})
        self.wrap = add({"text_wrap": True, "valign": "top", **border})
        self.muted = add({"font_color": PALETTE["muted"], "italic": True})
        self.pass_fill = add({"bg_color": "#DCFCE7", "font_color": "#166534", "bold": True})
        self.fail_fill = add({"bg_color": "#FEE2E2", "font_color": "#991B1B", "bold": True})
        self.verdict: Dict[str, Any] = {}
        for verdict, (fill, font) in VERDICT_STYLE.items():
            style = {"num_format": "@", "align": "center", "bg_color": fill, "font_color": font, **border}
            if verdict in ("dropped", "ignored"):
                style["italic"] = True
            self.verdict[verdict] = add(style)


def _write_value(sheet: Any, row: int, col: int, value: Any, fmt: Any) -> None:
    if value is None or (isinstance(value, float) and value != value):
        sheet.write_blank(row, col, None, fmt)
    elif isinstance(value, bool):
        sheet.write_string(row, col, "Yes" if value else "No", fmt)
    elif isinstance(value, (int, float)):
        sheet.write_number(row, col, float(value), fmt)
    else:
        sheet.write_string(row, col, str(value), fmt)


def _flags_text(flags: Sequence[str]) -> str:
    return "; ".join(STUDENT_FLAG_TEXT.get(flag, flag) for flag in flags)


def _decimals(result: Mapping[str, Any]) -> bool:
    """True when any mark written with the marks format has a fraction.

    Section marks and question maxima count too: whole totals can still have
    halves inside (1.5 + 0.5), which a "0" format would show as 2 and 1.
    """

    def fractional(value: Any) -> bool:
        return isinstance(value, float) and value != int(value)

    for student in result.get("students") or []:
        if fractional(student.get("total")) or fractional(student.get("max")):
            return True
        for body in (student.get("sections") or {}).values():
            if fractional(body.get("marks")) or fractional(body.get("max")):
                return True
    return any(fractional(item.get("max")) for item in result.get("items") or [])


def _section_layout(result: Mapping[str, Any]) -> List[str]:
    return [section["name"] for section in result.get("sections") or []]


def counted_columns(result: Mapping[str, Any]) -> List[Tuple[str, str]]:
    """The answer counts shown per student: Correct, Wrong, Blank, then Multiple marks and Invalid
    whenever any evaluated student has one. Those answers are penalised but used to appear in no
    column, so the counts and the marks could not be re-added by hand (inspection S1, 24 Oct 2026).
    """
    verdicts = (result.get("summary") or {}).get("verdicts") or {}
    extra = [(label, key) for label, key in (("Multiple marks", "multi"), ("Invalid", "invalid")) if verdicts.get(key)]
    return [("Correct", "correct"), ("Wrong", "wrong"), ("Blank", "blank"), *extra]


def _write_results_sheet(workbook: Any, fmt: _Formats, result: Mapping[str, Any]) -> None:
    config = result["config"]
    sheet = workbook.add_worksheet("Results")
    students = ranked_students(result)
    group_by = config["ranking"].get("groupBy")
    student_columns = list(config.get("studentColumns") or [])
    sections = _section_layout(result)
    multi_section = len(sections) > 1
    has_grades = bool(config["grading"]["bands"])
    has_pass = bool(result["summary"]["pass"]["enabled"])

    columns: List[Dict[str, Any]] = [{"title": "Rank", "width": 7, "fmt": fmt.rank, "get": lambda s: s.get("rank")}]
    if group_by:
        if group_by not in student_columns:
            columns.append({"title": f"{group_by}", "width": 12, "fmt": fmt.text_center, "get": lambda s: s.get("group")})
        columns.append({"title": "Group Rank", "width": 8, "fmt": fmt.rank, "get": lambda s: s.get("groupRank")})
    frozen = len(columns) + min(2, len(student_columns))  # keep the frozen block narrow
    for name in student_columns:
        columns.append({"title": name, "width": max(10, min(28, len(name) + 4)), "fmt": fmt.text,
                        "get": (lambda key: lambda s: s["values"].get(key, ""))(name)})
    columns.append({"title": "File", "width": 18, "fmt": fmt.text, "get": lambda s: s.get("file")})
    columns.append({"title": "Set", "width": 6, "fmt": fmt.text_center, "get": lambda s: s.get("set") or s.get("setValue")})
    identity_end = len(columns)
    groups: List[tuple] = []
    for name in sections:
        start = len(columns)
        for label, key in counted_columns(result):
            columns.append({"title": label, "width": 8, "fmt": fmt.integer,
                            "get": (lambda sec, field: lambda s: (s["sections"].get(sec) or {}).get(field))(name, key)})
        if multi_section:
            columns.append({"title": "Marks", "width": 8, "fmt": fmt.marks,
                            "get": (lambda sec: lambda s: (s["sections"].get(sec) or {}).get("marks"))(name)})
        groups.append((name if multi_section else "Responses", start, len(columns) - 1))
    columns.append({"title": "Total", "width": 8, "fmt": fmt.marks_bold, "get": lambda s: s.get("total")})
    columns.append({"title": "Max", "width": 7, "fmt": fmt.marks, "get": lambda s: s.get("max")})
    columns.append({"title": "Percent", "width": 9, "fmt": fmt.two, "get": lambda s: s.get("percent")})
    columns.append({"title": "Percentile", "width": 10, "fmt": fmt.two, "get": lambda s: s.get("percentile")})
    if has_grades:
        columns.append({"title": "Grade", "width": 7, "fmt": fmt.text_center, "get": lambda s: s.get("grade")})
    result_col = None
    if has_pass:
        result_col = len(columns)
        columns.append({"title": "Result", "width": 8, "fmt": fmt.text_center,
                        "get": lambda s: None if s.get("pass") is None else ("Pass" if s["pass"] else "Fail")})
    columns.append({"title": "Flags", "width": 28, "fmt": fmt.text, "get": lambda s: _flags_text(s.get("flags") or [])})

    sheet.set_row(0, 18)
    sheet.set_row(1, 30)
    group_of = {}
    for name, start, end in groups:
        for col in range(start, end + 1):
            group_of[col] = (name, start)
    for col in range(len(columns)):
        name, start = group_of.get(col, (None, None))
        if name is None:
            sheet.write_blank(0, col, None, fmt.group_blank)
        elif col == start:
            sheet.write_string(0, col, name, fmt.group)  # centred across the blank group cells
        else:
            sheet.write_blank(0, col, None, fmt.group)
    for col, column in enumerate(columns):
        sheet.write_string(1, col, column["title"], fmt.header if col >= identity_end or col == 0 else fmt.header_left)
        sheet.set_column(col, col, column["width"])
    for offset, student in enumerate(students):
        row = offset + 2
        for col, column in enumerate(columns):
            _write_value(sheet, row, col, column["get"](student), column["fmt"])
    last = len(students) + 1
    sheet.freeze_panes(2, frozen)
    sheet.autofilter(1, 0, max(last, 1), len(columns) - 1)
    if result_col is not None and students:
        sheet.conditional_format(2, result_col, last, result_col,
                                 {"type": "cell", "criteria": "==", "value": '"Pass"', "format": fmt.pass_fill})
        sheet.conditional_format(2, result_col, last, result_col,
                                 {"type": "cell", "criteria": "==", "value": '"Fail"', "format": fmt.fail_fill})


def _write_responses_sheet(workbook: Any, fmt: _Formats, result: Mapping[str, Any]) -> None:
    config = result["config"]
    sheet = workbook.add_worksheet("Responses")
    students = ranked_students(result)
    student_columns = list(config.get("studentColumns") or [])[:3]
    questions = list(config.get("questions") or [])
    lead = ["Rank", *student_columns, "File", "Set", "Total"]
    legend = [("Correct", "correct"), ("Wrong", "wrong"), ("Blank", "blank"), ("Multiple marks", "multi"),
              ("Partial / bonus", "partial"), ("Not scored", "dropped")]
    sheet.write_string(0, 0, "Legend", fmt.label)
    for offset, (label, verdict) in enumerate(legend, start=1):
        sheet.write_string(0, offset, label, fmt.verdict[verdict])
    for col, title in enumerate(lead):
        sheet.write_string(1, col, title, fmt.header)
    for offset, question in enumerate(questions):
        sheet.write_string(1, len(lead) + offset, question, fmt.header)
    sheet.set_column(0, 0, 8)
    for offset in range(1, len(lead)):
        sheet.set_column(offset, offset, 14 if offset <= len(student_columns) + 1 else 7)
    sheet.set_column(1, max(1, len(legend)), 14)
    if questions:
        sheet.set_column(len(lead), len(lead) + len(questions) - 1, 5.5)
    verdict_fmt = fmt.verdict
    for offset, student in enumerate(students):
        row = offset + 2
        values = [student.get("rank"), *[student["values"].get(name, "") for name in student_columns],
                  student.get("file"), student.get("set") or student.get("setValue"), student.get("total")]
        for col, value in enumerate(values):
            _write_value(sheet, row, col, value, fmt.marks_bold if col == len(lead) - 1 else
                         (fmt.rank if col == 0 else fmt.text))
        records = student.get("questions") or {}
        base = len(lead)
        for offset_q, question in enumerate(questions):
            record = records.get(question)
            if record is None:
                sheet.write_blank(row, base + offset_q, None, verdict_fmt["dropped"])
                continue
            style = verdict_fmt.get(record["v"], fmt.text_center)
            if record["r"]:
                sheet.write_string(row, base + offset_q, record["r"], style)
            else:
                sheet.write_blank(row, base + offset_q, None, style)
    sheet.freeze_panes(2, len(lead))
    if students:
        sheet.autofilter(1, 0, len(students) + 1, len(lead) + len(questions) - 1)


def _write_analysis_sheet(workbook: Any, fmt: _Formats, result: Mapping[str, Any]) -> None:
    sheet = workbook.add_worksheet("Question Analysis")
    items = result.get("items") or []
    options: List[str] = []
    for item in items:
        for option in item.get("options") or {}:
            if option not in options:
                options.append(option)
    titles = ["Question", "Section", "Key", "Max", "Difficulty (p)", "Discrimination (D)", "Point-biserial",
              "Upper 27% p", "Lower 27% p", *[f"{option} %" for option in options], "Blank %", "Multi %", "Flags"]
    sheet.set_row(0, 32)
    for col, title in enumerate(titles):
        sheet.write_string(0, col, title, fmt.header)
    widths = [10, 12, 9, 6, 11, 13, 11, 10, 10, *([7] * len(options)), 8, 8, 46]
    for col, width in enumerate(widths):
        sheet.set_column(col, col, width)
    first_option = 9
    for row, item in enumerate(items, start=1):
        key_options = set(item.get("keyOptions") or [])
        values =[item["question"], item.get("section"), item.get("key") or "", item.get("max"), item.get("p"),
                  item.get("D"), item.get("pbis"), item.get("pUpper"), item.get("pLower")]
        formats = [fmt.text, fmt.text, fmt.text_center, fmt.marks, fmt.three, fmt.three, fmt.three, fmt.three, fmt.three]
        for col, (value, cell_fmt) in enumerate(zip(values, formats)):
            _write_value(sheet, row, col, value, cell_fmt)
        shares = item.get("options") or {}
        for offset, option in enumerate(options):
            share = shares.get(option)
            _write_value(sheet, row, first_option + offset, share,
                         fmt.share_key if option in key_options and share is not None else fmt.share)
        base = first_option + len(options)
        _write_value(sheet, row, base, item.get("blank"), fmt.share)
        _write_value(sheet, row, base + 1, item.get("multi"), fmt.share)
        flags = "; ".join(FLAG_TEXT.get(flag, flag) for flag in item.get("flags") or [])
        if item.get("nonfunctional"):
            flags = flags.replace(FLAG_TEXT["nonfunctional_distractor"],
                                  f"{FLAG_TEXT['nonfunctional_distractor']} ({', '.join(item['nonfunctional'])})")
        _write_value(sheet, row, base + 2, flags, fmt.text)
    last = len(items)
    if last:
        sheet.conditional_format(1, 4, last, 4, {"type": "data_bar", "bar_color": "#93C5FD", "bar_solid": True,
                                                 "min_type": "num", "min_value": 0, "max_type": "num", "max_value": 1})
        sheet.conditional_format(1, 5, last, 5, {"type": "3_color_scale", "min_type": "num", "min_value": -0.5,
                                                 "mid_type": "num", "mid_value": 0.2, "max_type": "num",
                                                 "max_value": 0.6, "min_color": "#F87171", "mid_color": "#FEF9C3",
                                                 "max_color": "#4ADE80"})
        sheet.conditional_format(1, 6, last, 6, {"type": "3_color_scale", "min_type": "num", "min_value": -0.3,
                                                 "mid_type": "num", "mid_value": 0.15, "max_type": "num",
                                                 "max_value": 0.5, "min_color": "#F87171", "mid_color": "#FEF9C3",
                                                 "max_color": "#4ADE80"})
        sheet.autofilter(0, 0, last, len(titles) - 1)
    sheet.freeze_panes(1, 1)


def _write_summary_sheet(workbook: Any, fmt: _Formats, result: Mapping[str, Any],
                         run_summary: Mapping[str, Any], generated: str) -> None:
    sheet = workbook.add_worksheet("Summary")
    summary = result["summary"]
    stats = summary["stats"]
    reliability = summary["reliability"]
    counts = summary["counts"]
    sheet.set_column(0, 0, 30)
    sheet.set_column(1, 1, 16)
    sheet.set_column(2, 8, 12)
    row = 0
    sheet.write_string(row, 0, str(summary.get("name") or "Evaluation"), fmt.title)
    row += 1
    subtitle = " · ".join(part for part in (str(run_summary.get("templateName") or ""), generated) if part)
    sheet.write_string(row, 0, subtitle, fmt.subtitle)
    row += 2

    def block(title: str, pairs: Sequence[tuple]) -> None:
        nonlocal row
        sheet.write_string(row, 0, title, fmt.section)
        sheet.write_blank(row, 1, None, fmt.section)
        row += 1
        for label, value in pairs:
            sheet.write_string(row, 0, label, fmt.label)
            _write_value(sheet, row, 1, value, fmt.value_two if isinstance(value, float) else fmt.value)
            row += 1
        row += 1

    block("Sheets", [
        ("Sheets in run", counts["sheets"]),
        ("Students evaluated", counts["evaluated"]),
        ("Absent / unreadable", counts["absent"]),
        ("Unknown set (not scored)", counts["unknownSet"]),
        ("Excluded (OMR errors)", counts["excluded"]),
        ("Still needing OMR review", counts["review"]),
    ])
    ci = stats.get("ci95")
    block("Scores", [
        ("Maximum marks", summary.get("maxMarks")),
        ("Mean", stats.get("mean")),
        ("Median", stats.get("median")),
        ("Mode(s)", ", ".join(format_number(value) for value in stats.get("modes") or []) or "none"),
        ("Standard deviation (population)", stats.get("sd")),
        ("Standard deviation (sample)", stats.get("sdSample")),
        ("Variance (population)", stats.get("variance")),
        ("Lowest", stats.get("min")),
        ("Highest", stats.get("max")),
        ("Range", stats.get("range")),
        ("Lower quartile (Q1)", stats.get("q1")),
        ("Upper quartile (Q3)", stats.get("q3")),
        ("Interquartile range", stats.get("iqr")),
        ("Skewness", stats.get("skewness")),
        ("Excess kurtosis", stats.get("kurtosis")),
        ("95% confidence interval of the mean", f"{format_number(ci[0])} to {format_number(ci[1])}" if ci else None),
        ("Mean percent", stats.get("meanPercent")),
    ])
    pass_info = summary["pass"]
    if pass_info["enabled"]:
        block("Pass / fail", [
            ("Pass mark (percent)", pass_info.get("percent")),
            ("Passed", pass_info.get("count")),
            ("Failed", pass_info.get("failCount")),
            ("Pass rate (%)", pass_info.get("rate")),
        ])
    block("Reliability", [
        ("KR-20", reliability.get("kr20")),
        ("Cronbach's alpha", reliability.get("alpha")),
        ("Standard error of measurement", reliability.get("sem")),
        ("Items used", reliability.get("items")),
    ])

    grades = result.get("grades") or {}
    if grades.get("bands"):
        sheet.write_string(row, 0, "Grade distribution", fmt.section)
        row += 1
        for col, title in enumerate(("Grade", "From %", "Students", "Share")):
            sheet.write_string(row, col, title, fmt.header)
        row += 1
        for band in grades["bands"]:
            _write_value(sheet, row, 0, band["grade"], fmt.label)
            _write_value(sheet, row, 1, band["min"], fmt.two)
            _write_value(sheet, row, 2, grades["counts"].get(band["grade"], 0), fmt.integer)
            _write_value(sheet, row, 3, grades["shares"].get(band["grade"]), fmt.share)
            row += 1
        row += 1

    sheet.write_string(row, 0, "Sections", fmt.section)
    row += 1
    titles = ("Section", "Questions", "Max", "Mean", "Median", "SD", "Lowest", "Highest", "Mean %")
    for col, title in enumerate(titles):
        sheet.write_string(row, col, title, fmt.header)
    row += 1
    for section in result.get("sections") or []:
        values = (section["name"], section["count"], section["maxMarks"], section["mean"], section["median"],
                  section["sd"], section["min"], section["max"], section["meanPercent"])
        for col, value in enumerate(values):
            _write_value(sheet, row, col, value, fmt.label if col == 0 else (fmt.integer if col == 1 else fmt.two))
        row += 1
    row += 1

    sheet.write_string(row, 0, "Percentage bands", fmt.section)
    row += 1
    for col, title in enumerate(("Band", "Students")):
        sheet.write_string(row, col, title, fmt.header)
    row += 1
    for band in summary.get("percentBands") or []:
        _write_value(sheet, row, 0, f"{band['label']} %", fmt.label)
        _write_value(sheet, row, 1, band["count"], fmt.integer)
        row += 1
    row += 1
    warnings = result.get("warnings") or []
    if warnings or summary.get("excluded"):
        sheet.write_string(row, 0, "Notes", fmt.section)
        row += 1
        for message in warnings:
            sheet.write_string(row, 0, message, fmt.muted)
            row += 1
        for item in summary.get("excluded") or []:
            sheet.write_string(row, 0, f"Excluded: {item['file'] or item['id']} ({item['reason']})", fmt.muted)
            row += 1


def _write_key_sheet(workbook: Any, fmt: _Formats, result: Mapping[str, Any]) -> None:
    config = result["config"]
    sheet = workbook.add_worksheet("Answer Key")
    sets = config.get("sets") or {}
    section_of = {column: section["name"] for section in config.get("sections") or [] for column in section["questions"]}
    implicit = next((section["name"] for section in result.get("sections") or []
                     if section["name"] not in {s["name"] for s in config.get("sections") or []}), "")
    marks_of = {section["name"]: section["marks"] for section in config.get("sections") or []}
    mapped_sets = [name for name, body in sets.items() if body.get("map")]
    titles = ["Question", "Section", *[f"Set {name}" for name in sets], *[f"Set {name} = question" for name in mapped_sets],
              "Correct", "Wrong", "Blank", "Multiple marks", "Bonus", "Drop", "Weight"]
    for col, title in enumerate(titles):
        sheet.write_string(0, col, title, fmt.header)
    sheet.set_column(0, 1, 14)
    sheet.set_column(2, 2 + len(sets) + len(mapped_sets) - 1, 12)
    sheet.set_column(2 + len(sets) + len(mapped_sets), len(titles) - 1, 10)
    overrides = config.get("overrides") or {}
    for row, column in enumerate(config.get("questions") or [], start=1):
        section = section_of.get(column, implicit)
        marks = dict(marks_of.get(section, config["marks"]))
        override = overrides.get(column) or {}
        marks.update(override.get("marks") or {})
        values: List[Any] = [column, section]
        for body in sets.values():
            spec = (body.get("answers") or {}).get(column)
            values.append(_spec_text(spec))
        for name in mapped_sets:
            values.append(sets[name]["map"].get(column, column))
        multi = marks.get("multi", "wrong")
        values += [marks.get("correct"), marks.get("wrong"), marks.get("blank"),
                   multi if isinstance(multi, str) else float(multi), override.get("bonus") or "",
                   "yes" if override.get("drop") else "", override.get("weight", 1.0)]
        for col, value in enumerate(values):
            cell_fmt = fmt.text if col < 2 else (fmt.text_center if col < 2 + len(sets) + len(mapped_sets) else fmt.two)
            if isinstance(value, str) and col >= 2 + len(sets) + len(mapped_sets):
                cell_fmt = fmt.text_center
            _write_value(sheet, row, col, value, cell_fmt)
    sheet.freeze_panes(1, 1)


def _spec_text(spec: Any) -> str:
    if spec is None:
        return ""
    if isinstance(spec, str):
        return spec
    from src.scoring.config import parse_answer

    key = parse_answer(spec, {"kind": "numeric", "options": []})
    return key.display if key is not None else ""


def _write_settings_sheet(workbook: Any, fmt: _Formats, result: Mapping[str, Any]) -> None:
    sheet = workbook.add_worksheet("Settings")
    sheet.set_column(0, 0, 32)
    sheet.set_column(1, 1, 100)
    sheet.write_string(0, 0, "Marking scheme", fmt.title)
    row = 2
    for label, text in scheme_summary(result["config"]):
        sheet.write_string(row, 0, label, fmt.label)
        sheet.write_string(row, 1, text, fmt.wrap)
        row += 1


def write_results_xlsx(
    path: Union[str, Path],
    result: Mapping[str, Any],
    run_summary: Optional[Mapping[str, Any]] = None,
    constant_memory: Optional[bool] = None,
) -> Path:
    """Write the evaluation workbook to ``path`` (atomically) and return it.

    ``constant_memory`` defaults to automatic: on for runs with more than
    600,000 response cells, keeping memory flat for very large batches.
    """
    import xlsxwriter

    path = Path(path)
    run_summary = run_summary or {}
    cells = len(result.get("students") or []) * max(1, len(result["config"].get("questions") or []))
    if constant_memory is None:
        constant_memory = cells > _LARGE_CELL_COUNT
    temp = path.with_name(f"{path.stem}.tmp-{os.getpid()}.xlsx")
    workbook = xlsxwriter.Workbook(
        str(temp),
        {
            "constant_memory": bool(constant_memory),
            "strings_to_numbers": False,
            "strings_to_formulas": False,
            "strings_to_urls": False,
        },
    )
    generated = str(run_summary.get("evaluatedAt") or datetime.now().strftime("%d %b %Y, %H:%M"))
    try:
        workbook.set_properties({"title": f"{result['summary'].get('name', 'Evaluation')} - results",
                                 "subject": "CRATOR evaluation", "author": "CRATOR"})
        fmt = _Formats(workbook, _decimals(result))
        _write_results_sheet(workbook, fmt, result)
        _write_responses_sheet(workbook, fmt, result)
        _write_analysis_sheet(workbook, fmt, result)
        _write_summary_sheet(workbook, fmt, result, run_summary, generated)
        _write_key_sheet(workbook, fmt, result)
        _write_settings_sheet(workbook, fmt, result)
        from src.licensing.marks import mark_workbook

        mark_workbook(workbook)
        workbook.close()
        os.replace(temp, path)
    except BaseException:
        try:
            workbook.close()
        except Exception:
            pass
        try:
            temp.unlink()
        except OSError:
            pass
        raise
    return path
