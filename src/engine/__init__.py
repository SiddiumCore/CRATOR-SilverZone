"""CRATOR's sheet engine: templates, straightening scans and reading bubbles.

    from src.engine import SheetTemplate, load_settings
    template = SheetTemplate(path, load_settings(config_path))
    straightened = template.straighten(grey_scan)       # None when markers are not found
    answers, multi = template.read(straightened.page, field_stats)
"""

from src.engine.labels import FIELD_TYPES, TemplateError, expand_label, expand_labels, sorted_columns
from src.engine.settings import LIGHT_MARK_LEVELS, Settings, SettingsError, default_settings, load_settings
from src.engine.sheet import Block, Bubble, SheetTemplate, Straightened

__all__ = [
    "Block",
    "Bubble",
    "FIELD_TYPES",
    "LIGHT_MARK_LEVELS",
    "Settings",
    "SettingsError",
    "SheetTemplate",
    "Straightened",
    "TemplateError",
    "default_settings",
    "expand_label",
    "expand_labels",
    "load_settings",
    "sorted_columns",
]
