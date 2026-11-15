"""Deterministic origin, notice-drift, font and compiled-code failure tests."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

from tools.notices.build_notices import (
    Mapper, Payload, check_complete, compact_bundle, notice_file, readable_bundle, refresh, upstream_files, write_json,
)
from tools.notices.gates import check_compiled, check_fonts


@pytest.fixture
def mapped(tmp_path):
    env = tmp_path / "env"
    site = env / "Lib/site-packages"
    dist = site / "widget-1.0.dist-info"
    dist.mkdir(parents=True)
    (dist / "METADATA").write_text("Name: widget\nVersion: 1.0\nLicense-File: LICENSE\n")
    (dist / "RECORD").write_text("widget/data.txt,,\nwidget/__init__.py,,\n")
    (dist / "LICENSE").write_text("Upstream test licence\n")
    nuitka = site / "nuitka-4.2.2.dist-info"
    nuitka.mkdir()
    (nuitka / "METADATA").write_text("Name: Nuitka\nVersion: 4.2.2\n")
    conda = env / "conda-meta"
    conda.mkdir()
    write_json(conda / "python.json", {"name": "python", "version": "3.10.22", "files": []})
    repo = tmp_path / "repo"
    write_json(repo / "web/package-lock.json", {"packages": {"": {"dependencies": {}}}})
    write_json(repo / "tools/notices/sources.json", {})
    report = tmp_path / "report.xml"
    report.write_text('<report completion="yes" nuitka_version="4.2.2"/>')
    payload = tmp_path / "payload"
    (payload / "widget").mkdir(parents=True)
    (payload / "widget/data.txt").write_text("test data")
    mapper = Mapper(env, report, repo).map(Payload(payload))
    notices = tmp_path / "notices"
    licence = notices / "widget-1.0/dist-info/LICENSE"
    licence.parent.mkdir(parents=True)
    licence.write_text("Upstream test licence\n")
    component = mapper.index()[0]
    component["files"] = ["dist-info/LICENSE"]
    component["sources"] = {"dist-info/LICENSE": {"sha256": hashlib.sha256(licence.read_bytes()).hexdigest()}}
    write_json(notices / "index.json", {"components": [component]})
    return mapper, notices, payload


def test_mapper_known_file_and_notice_pass(mapped):
    mapper, notices, _ = mapped
    assert not mapper.unmapped
    assert mapper.paths["widget-1.0"] == {"widget/data.txt"}
    check_complete(mapper, notices)
    # Nuitka's runtime exception supplements the underlying AGPL text.
    folder = mapper.pip["nuitka"][1]
    for name in ["LICENSE.txt", "LICENSE-RUNTIME.txt", "NOTICE.txt"]:
        (folder / name).write_text("Exact upstream " + name)
    files = upstream_files(mapper, {"id": mapper.nuitka, "kind": "pip", "name": "Nuitka"})
    assert {path.name for path in files.values()} == {"LICENSE.txt", "LICENSE-RUNTIME.txt", "NOTICE.txt"}


def test_metadata_with_non_ascii_values_is_read_as_text(mapped, tmp_path):
    # FINDINGS F8: a non-ASCII License (as in a macOS pandas wheel) came back as an email Header and len() failed.
    dist = tmp_path / "env/Lib/site-packages/gadget-2.0.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_bytes("Name: gadget\nVersion: 2.0\nLicense: BSD – © Ünïcode authors\n".encode("utf-8"))
    (dist / "RECORD").write_text("")
    mapper = Mapper(tmp_path / "env", tmp_path / "report.xml", tmp_path / "repo")
    licence = mapper.components["gadget-2.0"]["licence"]
    assert isinstance(licence, str) and "BSD" in licence


def test_compact_notices_preserve_upstream_names_bytes_and_fail_on_damage(mapped):
    mapper, notices, payload = mapped
    destination = payload / "CRATOR_Files/legal/third_party"
    prefix = "versions/2.0.0-0000000-20261009T000000Z/CRATOR_Files/legal/third_party"
    compact_bundle(notices, destination, prefix)
    component = json.loads((destination / "index.json").read_text())["components"][0]
    assert component["files"] == ["dist-info/LICENSE"]
    assert notice_file(destination, component, component["files"][0]).read_bytes() == (
        notices / "widget-1.0/dist-info/LICENSE"
    ).read_bytes()
    mapper.map(Payload(payload))
    assert not mapper.unmapped
    check_complete(mapper, destination)
    notice_file(destination, component, component["files"][0]).unlink()
    with pytest.raises(ValueError, match="Missing/changed upstream notice"):
        check_complete(mapper, destination)


def test_reviewed_bundle_fits_zip_budgets_without_changing_notices(tmp_path):
    from src.release_paths import audit_zip_paths

    source = Path(__file__).resolve().parents[1] / "legal/third_party"
    prefix = "versions/2.0.0-0000000-20261009T000000Z/CRATOR_Files/legal/third_party"
    destination = tmp_path / "bundle"
    compact_bundle(source, destination, prefix)
    original = json.loads((source / "index.json").read_text())
    compact = json.loads((destination / "index.json").read_text())
    for before, after in zip(original["components"], compact["components"]):
        assert before["id"] == after["id"] and before["files"] == after["files"]
        for name in before["files"]:
            assert notice_file(source, before, name).read_bytes() == notice_file(destination, after, name).read_bytes()
            assert before["sources"][name]["sha256"] == after["sources"][name]["sha256"]
            assert {key: value for key, value in after["sources"][name].items() if key != "bundleFile"} == before["sources"][name]
    archive = tmp_path / "notices.zip"
    with zipfile.ZipFile(archive, "w") as package:
        for file in destination.rglob("*"):
            if file.is_file():
                package.write(file, prefix + "/" + file.relative_to(destination).as_posix())
    audit_zip_paths(archive)
    assert "original document supplied in third_party/" in readable_bundle(destination)


def test_unlisted_file_in_compact_notice_folder_is_unmapped(mapped):
    mapper, notices, payload = mapped
    destination = payload / "CRATOR_Files/legal/third_party"
    compact_bundle(notices, destination, "CRATOR_Files/legal/third_party")
    (destination / "widget-1.0/unlisted.txt").write_text("Unknown origin")
    mapper.map(Payload(payload))
    with pytest.raises(ValueError, match="Unmapped shipped files.*unlisted"):
        check_complete(mapper, destination)


def test_mapper_unmapped_file_fails(mapped):
    mapper, notices, payload = mapped
    (payload / "unowned.dll").write_bytes(b"unknown")
    mapper.map(Payload(payload))
    with pytest.raises(ValueError, match="Unmapped shipped files.*unowned.dll"):
        check_complete(mapper, notices)
    archive = payload.parent / "synthetic.zip"
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("versions/TEST/widget/data.txt", "test data")
        package.writestr("foreign.dll", "unknown")
    zipped = Payload(archive)
    try:
        mapper.map(zipped)
        assert any(item["path"] == "@bootstrap/foreign.dll" for item in mapper.unmapped)
    finally:
        zipped.close()


def test_mapper_version_mismatch_fails(mapped):
    mapper, notices, _ = mapped
    index = json.loads((notices / "index.json").read_text())
    index["components"][0]["version"] = "0.9"
    write_json(notices / "index.json", index)
    with pytest.raises(ValueError, match="Notice version mismatch"):
        check_complete(mapper, notices)


def test_mapper_missing_notice_folder_fails(mapped):
    mapper, notices, _ = mapped
    (notices / "widget-1.0").rename(notices / "hidden-widget")
    with pytest.raises(ValueError, match="Missing committed notice folder"):
        check_complete(mapper, notices)


def test_mapper_notice_tamper_fails(mapped):
    mapper, notices, _ = mapped
    (notices / "widget-1.0/dist-info/LICENSE").write_text("wrong")
    with pytest.raises(ValueError, match="Missing/changed upstream notice"):
        check_complete(mapper, notices)
    upstream = notices / "widget-1.0/upstream/LICENSE"
    upstream.parent.mkdir()
    upstream.write_bytes(b"Changed upstream text")
    write_json(mapper.repo / "tools/notices/sources.json", {"upstream": {"widget-1.0": [
        {"file": "upstream/LICENSE", "url": "https://publisher.invalid/tag/LICENSE", "sha256": "0" * 64},
    ]}})
    with pytest.raises(ValueError, match="Upstream notice hash changed"):
        refresh(mapper, notices)


def test_a_pinned_notice_inside_a_published_package_is_fetched_from_that_member(mapped, tmp_path):
    """DirectML's terms are a file inside Microsoft's NuGet package (a ZIP): --fetch reads that member, not the package."""
    mapper, notices, _ = mapped
    package = tmp_path / "Example.TEST.1.0.nupkg"
    terms = b"TEST licence terms\r\n"
    with zipfile.ZipFile(package, "w") as archive:
        archive.writestr("LICENSE.txt", terms)
        archive.writestr("lib/other.bin", b"not a notice")
    write_json(mapper.repo / "tools/notices/sources.json", {"upstream": {"widget-1.0": [
        {"file": "upstream/TEST-LICENSE.txt", "url": package.as_uri(), "member": "LICENSE.txt",
         "sha256": hashlib.sha256(terms).hexdigest()},
    ]}})
    refresh(mapper, notices, fetch=True)
    assert (notices / "widget-1.0/upstream/TEST-LICENSE.txt").read_bytes() == terms
    component = json.loads((notices / "index.json").read_text())["components"][0]
    assert component["sources"]["upstream/TEST-LICENSE.txt"]["member"] == "LICENSE.txt"
    check_complete(mapper, notices)


@pytest.mark.parametrize("name", ["DarkGardenMK.pfb", "Vera.ttf", "training.otf", "unknown.woff2", "glyphs.ttc", "test.afm"])
def test_font_allow_list_rejects_other_fonts(name):
    with pytest.raises(ValueError, match="Font outside allow-list"):
        check_fonts(["CRATOR_Files/ui/assets/" + name])


def test_font_allow_list_accepts_only_named_ui_fonts_and_matplotlib():
    geist = "CRATOR_Files/ui/assets/geist-approved.woff2"
    check_fonts([geist, "matplotlib/mpl-data/fonts/ttf/DejaVuSans.ttf", "CRATOR.exe"], [geist])
    with pytest.raises(ValueError, match="Font outside allow-list"):
        check_fonts(["reportlab/fonts/Vera.ttf"])


def compilation_report(tmp_path, kind="CompiledPythonModule", *, completion="yes", omit=""):
    report = tmp_path / "compiled.xml"
    modules = [("__main__", "PythonMainModule"), ("main", "CompiledPythonModule"),
               ("agent", "CompiledPythonPackage"), ("src", "CompiledPythonNamespacePackage"), ("src.worker", kind)]
    report.write_text(f'<report completion="{completion}">' +
                      "".join(f'<module name="{name}" kind="{value}"/>' for name, value in modules if name != omit) +
                      '</report>')
    return report


def test_compiled_report_uses_real_kind_attribute(tmp_path):
    assert check_compiled(compilation_report(tmp_path), ["CRATOR.exe"])["ownModules"] == 5


@pytest.mark.parametrize("kind", ["UncompiledPythonModule", "UncompiledPythonPackage", "PythonExtensionModule", ""])
def test_compiled_report_rejects_uncompiled_own_code(tmp_path, kind):
    with pytest.raises(ValueError, match="Own code is not compiled"):
        check_compiled(compilation_report(tmp_path, kind), [])


@pytest.mark.parametrize("name", ["agent/app.py", "hidden/src/foo.pyc", "main.py", "__pycache__/__main__.cpython-310.pyc"])
def test_compiled_report_rejects_own_source_anywhere(tmp_path, name):
    with pytest.raises(ValueError, match="Own code is not compiled"):
        check_compiled(compilation_report(tmp_path), [name])


def test_compiled_report_requires_complete_report_and_roots(tmp_path):
    with pytest.raises(ValueError, match="incomplete"):
        check_compiled(compilation_report(tmp_path, completion="no"), [])
    with pytest.raises(ValueError, match="missing"):
        check_compiled(compilation_report(tmp_path, omit="main"), [])


def test_reports_and_design_print_without_reportlab_fonts(tmp_path):
    # A fresh interpreter avoids previously registered font objects. Hide the
    # installed folder virtually; no files in the shared environment are moved.
    script = r'''
import builtins, io, os, sys
from pathlib import Path
import reportlab
fonts = (Path(reportlab.__file__).parent / "fonts").resolve()
font_reads = []
def hidden(path):
    try:
        return Path(path).resolve().is_relative_to(fonts)
    except (TypeError, ValueError, OSError):
        return False
for name in ["exists", "isfile", "isdir"]:
    original = getattr(os.path, name)
    setattr(os.path, name, lambda path, original=original: False if hidden(path) else original(path))
for module in [builtins, io]:
    original = module.open
    def guarded(path, *args, original=original, **kwargs):
        if hidden(path):
            font_reads.append(str(path))
            raise AssertionError("Read of hidden ReportLab font: " + str(path))
        return original(path, *args, **kwargs)
    module.open = guarded
from reportlab import rl_config
rl_config.T1SearchPath = []
rl_config.TTFSearchPath = []
from test_scoring_pdf import _dataset
from src.scoring.report_pdf import write_analysis_pdf, write_student_reports_pdf
from src.design.presets import standard_exam_100, jee_pattern
from src.design.print_jobs import PrintJob
from src.utils.self_test import check_report_graphics
out = Path(sys.argv[1])
result = _dataset(6)
write_analysis_pdf(out / "analysis.pdf", result, {})
write_student_reports_pdf(out / "students.pdf", result, {})
for index, design in enumerate([standard_exam_100(), jee_pattern()]):
    PrintJob(design, out / f"design-{index}.pdf", rows=[{"Roll": "00000001"}]).run()
check_report_graphics("agent")
import pypdfium2
for path in out.glob("*.pdf"):
    with pypdfium2.PdfDocument(path) as document:
        assert len(document) > 0
assert len(list(out.glob("*.pdf"))) == 4
assert not font_reads, font_reads
'''
    env = dict(__import__("os").environ)
    env["PYTHONPATH"] = str(Path(__file__).parent) + __import__("os").pathsep + str(Path(__file__).resolve().parents[1])
    result = subprocess.run([sys.executable, "-c", script, str(tmp_path)], env=env, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
