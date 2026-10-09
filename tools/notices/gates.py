"""Small, read-only distribution checks shared by the builder and tests."""

from pathlib import PurePosixPath
import xml.etree.ElementTree as ET

FONT_EXTENSIONS = {".ttf", ".ttc", ".otf", ".pfb", ".afm", ".woff", ".woff2"}
COMPILED_KINDS = {
    "CompiledPythonModule", "CompiledPythonPackage", "CompiledPythonNamespacePackage", "PythonMainModule",
}


def own_module(name):
    return name in {"agent", "src", "main", "__main__"} or name.startswith(("agent.", "src."))


def check_compiled(report, paths):
    """Nuitka 4.2.2 reports compilation in module/@kind, not an invented boolean."""
    root = ET.parse(report).getroot()
    if root.get("completion") != "yes":
        raise ValueError("Compilation report is incomplete")
    modules = [m for m in root.findall("module") if own_module(m.get("name", ""))]
    if not modules or not {"agent", "src", "main", "__main__"}.issubset({m.get("name") for m in modules}):
        raise ValueError("Compilation report is missing CRATOR entry points/packages")
    bad = [f"{m.get('name')}: {m.get('kind')}" for m in modules if m.get("kind") not in COMPILED_KINDS]
    for name in paths:
        path = PurePosixPath(name.replace("\\", "/"))
        if path.suffix.lower() not in {".py", ".pyc"}:
            continue
        stem = path.name.split(".")[0]
        if any(part.lower() in {"agent", "src"} for part in path.parts) or stem in {"main", "__main__"}:
            bad.append(str(path))
    if bad:
        raise ValueError("Own code is not compiled: " + "; ".join(bad))
    return {"attribute": "module/@kind", "ownModules": len(modules), "passed": True}


def check_fonts(paths, ui_fonts=(), kept_reportlab=()):
    """UI fonts are exact paths proved by npm font bytes; no broad UI wildcard."""
    allowed = set(ui_fonts) | set(kept_reportlab)
    bad = []
    for name in paths:
        path = PurePosixPath(name)
        if path.suffix.lower() not in FONT_EXTENSIONS:
            continue
        if path.is_relative_to("matplotlib/mpl-data/fonts") or name in allowed:
            continue
        bad.append(name)
    if bad:
        raise ValueError("Font outside allow-list: " + "; ".join(bad))
