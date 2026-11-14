"""Where the result files' columns go (owner, 10 November 2026: "If i want to reorder the file path column or
the error column how can i do that? so that next time the csv or other files be in that order?").

The result files (CSV, Excel, Access) hold the template's columns and CRATOR's own (``FIXED``). By default
``File`` comes first, then the template's columns, then ``Error``, ``Status``, ``Review Notes``, ``Folder``,
``File Path`` and, for a template with handwriting or boxed-character zones, ``Handwriting To Check``
(``default_layout``). The Results screen's **Column order** can put any of them anywhere; the order is kept
for the batch (``run.json`` ``resultLayout``) and, when asked, for its template (``crator.resultLayout``), so
the next batches follow it.

A layout is a list whose items are a template column's name or ``{"fixed": key}`` for one of CRATOR's
columns: a template column may itself be called "Error" or "Status", so CRATOR's are never stored by name.
The layout decides where CRATOR's columns stand among the template's; the template's columns fill their
places in their own order (``run.json`` ``columns``, ``crator.columns``), so an order changed elsewhere
(the drawer's Layers) keeps CRATOR's columns where they were.

Any column can also have another title in the files (``resultTitles``, the same day: "all the output
columns are reorganisable and also renamable"): the header changes, the column's name inside CRATOR does
not. The drawer edits the same three things for the template (web/src/lib/resultColumns.ts follows these
rules).

Any column can also be left out of the result files (``resultHidden``, owner, 14 November 2026: CSV, Excel and Access
alike; ``visible``): it keeps its place in the order and inside CRATOR it stays. Standard library only.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Union

# CRATOR's own columns, by key, in their default order (in-house edition: with Error and Handwriting To Check).
FIXED: Dict[str, str] = {
    "file": "File",
    "error": "Error",
    "status": "Status",
    "notes": "Review Notes",
    "folder": "Folder",
    "path": "File Path",
    "check": "Handwriting To Check",
    # SilverZone (owner, 11 November 2026): the printed values a student corrected by hand, for a template with
    # printed details (src/generic/printed_check.py).
    "correction": "Correction",
}
LEAD = ("file",)  # before the template's columns by default; the rest come after them
# CRATOR's columns a batch has only sometimes: Handwriting To Check (handwriting or boxed-character columns) and
# Correction (printed details). Where a function takes ``check``, True / False stands for Handwriting To Check
# alone (the callers before Correction), or it is the set of these a batch has.
OPTIONAL = ("check", "correction")


def _optional(check: Any) -> set:
    if isinstance(check, bool):
        return {"check"} if check else set()
    return {str(key) for key in check or ()}

Item = Union[str, Dict[str, str]]


def fixed_key(item: Any) -> Optional[str]:
    """``"error"`` for ``{"fixed": "error"}``; None for a template column (or anything else)."""
    if isinstance(item, dict) and item.get("fixed") in FIXED:
        return str(item["fixed"])
    return None


def fixed_keys(check: Any) -> List[str]:
    """CRATOR's columns of a batch, in their default order (``check``: it has Handwriting To Check, or the set of
    ``OPTIONAL`` columns it has)."""
    present = _optional(check)
    return [key for key in FIXED if key not in OPTIONAL or key in present]


def default_layout(columns: Sequence[str], check: bool) -> List[Item]:
    keys = fixed_keys(check)
    return ([{"fixed": key} for key in keys if key in LEAD] + [str(column) for column in columns]
            + [{"fixed": key} for key in keys if key not in LEAD])


def clean_layout(raw: Any) -> List[Item]:
    """A stored layout as names and ``{"fixed": key}``, each once; anything else is dropped."""
    if not isinstance(raw, list):
        return []
    names, keys, kept = set(), set(), []
    for item in raw:
        if isinstance(item, str):
            if item and item not in names:
                names.add(item)
                kept.append(item)
        else:
            key = fixed_key(item)
            if key and key not in keys:
                keys.add(key)
                kept.append({"fixed": key})
    return kept


def resolve(raw: Any, columns: Sequence[str], check: bool) -> List[Item]:
    """The result files' columns in order: the saved layout ``raw`` (None or [] for the default) laid over
    today's template columns ``columns`` (in their order) and CRATOR's columns (``check``: with Handwriting
    To Check). A template column the layout does not name (added or renamed since) goes after the last one
    it names (after everything it names when it names none); one of CRATOR's columns it does not name goes
    last (File first), as by default."""
    columns = [str(column) for column in columns]
    layout = clean_layout(raw)
    if not layout:
        return default_layout(columns, check)
    present = set(columns)
    wanted = set(fixed_keys(check))
    entries: List[Item] = [item for item in layout if (isinstance(item, str) and item in present) or fixed_key(item) in wanted]
    slots = [index for index, item in enumerate(entries) if isinstance(item, str)]
    extra = len(columns) - len(slots)
    if extra > 0:
        at = slots[-1] + 1 if slots else len(entries)
        entries[at:at] = [""] * extra  # places for the template's columns not named
    names = iter(columns)
    entries = [next(names) if isinstance(item, str) else item for item in entries]
    # CRATOR's columns the layout does not name (Handwriting To Check once the template has handwriting):
    # File first, the others last, in their default order.
    named = {fixed_key(item) for item in entries}
    missing = [key for key in fixed_keys(check) if key not in named]
    lead = [{"fixed": key} for key in missing if key in LEAD]
    rest = [{"fixed": key} for key in missing if key not in LEAD]
    return lead + entries + rest


def is_default(raw: Any, columns: Sequence[str], check: bool) -> bool:
    return resolve(raw, columns, check) == default_layout(columns, check)


# ----------------------------------------------------------------------------------------- titles
# A column can be given another title in the result files (owner, 10 November 2026: "all the output
# columns are reorganisable and also renamable"): only the files' header changes; inside CRATOR the
# column keeps its name (the readings, corrections, AI instructions and earlier batches use it).
# Stored as ``resultTitles``: {"columns": {name: title}, "fixed": {key: title}}.

TITLE_LIMIT = 64  # Access's longest column name
TITLE_REFUSED = '.!`[]"'  # characters an Access column name cannot hold (and " for the CSV readers)


def title_problem(title: str) -> Optional[str]:
    """Why ``title`` cannot be a column title, or None."""
    if len(title) > TITLE_LIMIT:
        return f"A column title can have at most {TITLE_LIMIT} characters."
    if any(char in TITLE_REFUSED or ord(char) < 32 for char in title):
        return "A column title cannot contain . ! ` [ ] or \" (Access does not accept them)."
    return None


def clean_titles(raw: Any) -> Dict[str, Dict[str, str]]:
    """``resultTitles`` as stored: one line, spaces collapsed; a blank title, one that is the column's own
    name, or one that breaks ``title_problem`` is dropped. {} when nothing is renamed."""
    kept: Dict[str, Dict[str, str]] = {}
    if not isinstance(raw, dict):
        return kept
    for part in ("columns", "fixed"):
        titles = raw.get(part)
        if not isinstance(titles, dict):
            continue
        for name, title in titles.items():
            if part == "fixed" and name not in FIXED:
                continue
            text = " ".join(str(title or "").split())
            own = FIXED[name] if part == "fixed" else str(name)
            if text and text != own and title_problem(text) is None:
                kept.setdefault(part, {})[str(name)] = text
    return kept


def title(item: Item, titles: Optional[Dict[str, Dict[str, str]]] = None) -> str:
    """A column's title in the result files: its new title, else its name (CRATOR's: the usual title)."""
    titles = titles or {}
    key = fixed_key(item)
    if key:
        return (titles.get("fixed") or {}).get(key) or FIXED[key]
    return (titles.get("columns") or {}).get(str(item)) or str(item)


def header(layout: Sequence[Item], titles: Optional[Dict[str, Dict[str, str]]] = None) -> List[str]:
    """Column titles in order: a template column's name, the usual title of one of CRATOR's columns, or
    the title either was given."""
    return [title(item, titles) for item in layout]


def title_clashes(layout: Sequence[Item], titles: Dict[str, Dict[str, str]]) -> List[str]:
    """Titles a renamed column would share with another column (letter case aside: Access tells no
    difference). Clashes between names the template already had are not reported here."""
    renamed = {("fixed", key) for key in (titles.get("fixed") or {})} | {("column", name) for name in (titles.get("columns") or {})}
    seen: Dict[str, List[bool]] = {}
    for item in layout:
        key = fixed_key(item)
        mine = ("fixed", key) if key else ("column", str(item))
        seen.setdefault(title(item, titles).casefold(), []).append(mine in renamed)
    return sorted({text for text, flags in seen.items() if len(flags) > 1 and any(flags)})


def titles_for(raw: Any, columns: Sequence[str]) -> Dict[str, Dict[str, str]]:
    """Titles kept for these columns only (a template keeps those of its own columns)."""
    titles = clean_titles(raw)
    names = set(str(column) for column in columns)
    if "columns" in titles:
        titles["columns"] = {name: text for name, text in titles["columns"].items() if name in names}
        if not titles["columns"]:
            titles.pop("columns")
    return titles


def for_template(raw: Any, columns: Sequence[str]) -> List[Item]:
    """What a template keeps (``crator.resultLayout``): the layout without names that are not its columns;
    [] when it is the default order with and without Handwriting To Check (nothing to keep)."""
    names = set(str(column) for column in columns)
    layout = [item for item in clean_layout(raw) if not isinstance(item, str) or item in names]
    # Nothing to keep when it is the default order whichever of CRATOR's optional columns a batch has.
    if all(is_default(layout, columns, keys) for keys in ((), ("check",), ("correction",), ("check", "correction"))):
        return []
    return layout


# ----------------------------------------------------------------------------------------- left out
# A column can be left out of the result files (owner, 14 November 2026: "columns can be disabled in the column order
# ... so that they don't appear in the excel"; he chose all three files, CSV, Excel and Access, so they always match).
# Inside CRATOR nothing changes: the Results screen still shows the column, grading and the review still use it.
# Stored as ``resultHidden``: {"columns": [name, ...], "fixed": [key, ...]}, beside ``resultLayout`` (not inside it:
# an older CRATOR drops layout items it does not know, which would move the columns), so a version without this
# feature writes every column and keeps the order and titles. A hidden column keeps its place in the order.

def clean_hidden(raw: Any) -> Dict[str, List[str]]:
    """``resultHidden`` as stored: names and CRATOR's keys, each once, in the order given; {} when nothing is left out."""
    kept: Dict[str, List[str]] = {}
    if not isinstance(raw, dict):
        return kept
    for part in ("columns", "fixed"):
        values = raw.get(part)
        if not isinstance(values, list):
            continue
        seen: List[str] = []
        for value in values:
            if not isinstance(value, str) or not value or value in seen:
                continue
            if part == "fixed" and value not in FIXED:
                continue
            seen.append(value)
        if seen:
            kept[part] = seen
    return kept


def hidden_for(raw: Any, columns: Sequence[str]) -> Dict[str, List[str]]:
    """The columns left out, for these columns only: a name that is no longer a column drops out (a template keeps
    those of its own columns; a column added later is written)."""
    hidden = clean_hidden(raw)
    names = set(str(column) for column in columns)
    if "columns" in hidden:
        hidden["columns"] = [name for name in hidden["columns"] if name in names]
        if not hidden["columns"]:
            hidden.pop("columns")
    return hidden


def is_hidden(item: Item, hidden: Optional[Dict[str, List[str]]]) -> bool:
    """Whether this column of a layout is left out of the result files."""
    if not hidden:
        return False
    key = fixed_key(item)
    if key:
        return key in (hidden.get("fixed") or ())
    return str(item) in (hidden.get("columns") or ())


def visible(layout: Sequence[Item], hidden: Optional[Dict[str, List[str]]]) -> List[Item]:
    """The layout's columns that the result files write (the layout itself when nothing is left out)."""
    if not hidden:
        return list(layout)
    return [item for item in layout if not is_hidden(item, hidden)]
