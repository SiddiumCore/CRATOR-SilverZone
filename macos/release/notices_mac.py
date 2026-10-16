"""Open-source notice and compiled-code gates for the Mac payload.

The shared tools (tools/notices) map every file of the Windows payload to the component it came
from and refuse a release with an unmapped file, a missing or changed licence text, a font outside
the allow-list or uncompiled CRATOR code. A Mac payload ships different native libraries (the
macOS builds of Python, OpenSSL, OpenCV's and Pillow's bundled libraries) plus the Java runtime and
Jackcess helper for Access export, so it has its own reviewed notice bundle,
``macos/release/legal_third_party`` (written with ``--refresh-notices``, then reviewed and kept).

This module adapts the shared Mapper without changing it: the Mac site-packages folder, the
executable names ``CRATOR``/``CRATORRunner``, the ``macos`` package as CRATOR's own code, and two
Mac-only component kinds (the Java runtime and the Maven libraries inside the helper JAR).
"""

from __future__ import annotations

import io
import json
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath

import tools.notices.build_notices as shared
from tools.notices.build_notices import Mapper, Payload, check_complete, normalize, slash, write_json
from tools.notices.gates import COMPILED_KINDS, check_compiled, check_fonts

MACOS = Path(__file__).resolve().parents[1]
NOTICES = MACOS / "release" / "legal_third_party"
JAR = "CRATOR_Files/access/crator-access-export.jar"
RUNTIME = "CRATOR_Files/access/runtime/"
JAR_NOTICE = re.compile(r"META-INF/(?:[^/]*/)*(LICENSE|NOTICE|DEPENDENCIES)[^/]*$", re.IGNORECASE)


def own_mac_module(name: str) -> bool:
    return name == "macos" or name.startswith("macos.")


class MacMapper(Mapper):
    """The shared mapper with the macOS conda layout and the Mac-only payload parts."""

    def __init__(self, environment, report, payload_root: Path, java_legal: Path, repo=shared.ROOT):
        self.payload_root = Path(payload_root)
        self.java_legal = Path(java_legal)
        self.extra_files: dict[str, dict[str, Path | bytes]] = {}
        super().__init__(environment, report, repo)

    def _environment(self):
        self.site = self.env / f"lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
        super()._environment()
        self._java_component()
        self._jar_components()
        self._mac_upstream()

    def _mac_upstream(self):
        """Pinned upstream notices for Mac-only versions (macos/release/notice_sources_mac.json)."""
        import hashlib

        sources = json.loads((MACOS / "release/notice_sources_mac.json").read_text(encoding="utf-8"))["upstream"]
        for key, entries in sources.items():
            if key not in self.components:
                continue
            files = {}
            for entry in entries:
                path = MACOS / "release/notice_upstream" / key / entry["file"]
                if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
                    raise ValueError(f"Pinned Mac upstream notice changed: {key}/{entry['file']}")
                files[entry["file"]] = path
            self.extra_files[key] = files

    def _java_component(self):
        release = (self.payload_root / RUNTIME / "release").read_text(encoding="utf-8")
        version = re.search(r'^JAVA_RUNTIME_VERSION="([^"]+)"', release, re.MULTILINE)
        vendor = re.search(r'^IMPLEMENTOR="([^"]+)"', release, re.MULTILINE)
        self.java = self.component(
            "Eclipse Temurin OpenJDK runtime", version[1] if version else "17", "java",
            "GPL-2.0-only WITH Classpath-exception-2.0", "https://adoptium.net",
            vendor=vendor[1] if vendor else "Eclipse Adoptium",
        )
        legal = self.java_legal  # the jlink runtime's legal/ folder (the app ships these texts in its notices)
        files = {}
        for path in sorted(legal.rglob("*")):
            if path.is_file():
                files["legal/" + path.relative_to(legal).as_posix()] = path
        if not files:
            raise ValueError("The Java runtime has no legal notices")
        self.extra_files[self.java] = files

    def _jar_components(self):
        """Jackcess and its libraries, shaded into the helper JAR, each with the JAR's merged notices."""
        jar = self.payload_root / JAR
        self.jar_keys = set()
        with zipfile.ZipFile(jar) as archive:
            notices = {name.split("/", 1)[1]: archive.read(name) for name in archive.namelist()
                       if JAR_NOTICE.search(name) and not name.endswith("/")}
            if not notices:
                raise ValueError("The Access helper JAR carries no LICENSE/NOTICE files")
            for name in archive.namelist():
                if not name.endswith("/pom.properties"):
                    continue
                values = dict(line.split("=", 1) for line in archive.read(name).decode("utf-8").splitlines()
                              if "=" in line and not line.startswith("#"))
                group, artifact, version = values.get("groupId"), values.get("artifactId"), values.get("version")
                if not (group and artifact and version) or artifact == "crator-access-export":
                    continue
                key = self.component(f"{group}:{artifact}", version, "maven", "Apache-2.0",
                                     f"https://central.sonatype.com/artifact/{group}/{artifact}/{version}")
                self.jar_keys.add(key)
                self.extra_files[key] = {f"jar/{n}": data for n, data in notices.items()}
        if not self.jar_keys:
            raise ValueError("No Maven libraries found inside the Access helper JAR")

    def source_owner(self, source):
        """As the shared lookup, also through symbolic links: macOS conda libraries such as lib/libz.1.dylib
        are links to versioned files, and the shared index holds resolved paths."""
        owners = super().source_owner(source)
        if owners or not source:
            return owners
        path = Path(slash(source).replace("${sys.prefix}", slash(self.env)))
        try:
            return self.source_owners.get(slash(path.resolve()).lower(), set())
        except OSError:
            return set()

    def compiled_origins(self):
        """As the shared method, with the Mac site-packages prefix and the macos package as own code."""
        origins = {self.own, self.python, self.nuitka}
        site_prefix = "${sys.prefix}/" + slash(self.site.relative_to(self.env)) + "/"
        versions = {normalize(m.get("name")): m.get("version") for m in self.report.findall("distributions/distribution")}
        for module in self.report.findall("module"):
            name = module.get("name", "")
            source = slash(module.get("source_path", ""))
            distribution = module.get("distribution")
            if distribution:
                item = self.pip.get(normalize(distribution))
                if not item or versions.get(normalize(distribution)) != self.components[item[0]]["version"]:
                    raise ValueError(f"Compiled distribution/environment version mismatch: {distribution}")
                origins.add(item[0])
            elif source.startswith(site_prefix):
                if name.endswith(("-preLoad", "-postLoad")):
                    origins.add(self.nuitka)
                    continue
                owners = self.source_owner(source) or self.top_levels.get(name.split(".")[0], set())
                if not owners:
                    self.unmapped.append({"path": f"compiled:{name}", "reason": "No RECORD/top_level owner"})
                origins.update(owners)
            elif source.startswith("${sys.prefix}/"):
                origins.add(self.python)
            elif source.startswith("${cwd}/"):
                own = (name in {"main", "__main__", "agent", "src", "CRATOR", "CRATORRunner"}
                       or name.startswith(("agent.", "src.", "multidist-")) or own_mac_module(name))
                origins.add(self.own if own else self.nuitka)
            else:
                self.unmapped.append({"path": f"compiled:{name}", "reason": f"Unknown module source: {source}"})
        self.compiled = origins
        return origins

    def map(self, payload, *, omit_reportlab_fonts=False):
        super().map(payload, omit_reportlab_fonts=omit_reportlab_fonts)
        remaining = []
        for item in self.unmapped:
            name = item["path"]
            if name in {"CRATOR", "CRATORRunner"}:
                owners = set(self.compiled)
            elif name.startswith(RUNTIME):
                owners = {self.java}
            elif name == JAR:
                owners = {self.own, *self.jar_keys}
            else:
                owners = set()
            if owners:
                for key in owners:
                    self.paths[key].add(name)
            else:
                remaining.append(item)
        self.unmapped = remaining
        return self


def _upstream_files(original):
    def files(mapper, component):
        extra = getattr(mapper, "extra_files", {}).get(component["id"])
        if extra is None:
            return original(mapper, component)
        result = {}
        for name, source in extra.items():
            if isinstance(source, bytes):
                result[name] = _BytesFile(source, name)
            else:
                result[name] = source
        return result
    return files


class _BytesFile:
    """A notice that lives inside the JAR, readable like a Path by the shared refresh/check code."""

    def __init__(self, data: bytes, name: str):
        self.data, self.name = data, PurePosixPath(name).name

    def read_bytes(self):
        return self.data

    def is_relative_to(self, _other):
        return False

    def __str__(self):
        return f"crator-access-export.jar!/{self.name}"

    def __fspath__(self):
        return str(self)


def _text_metadata(data: bytes):
    """Package metadata with every header as text.

    The macOS pandas 2.3.3 wheel puts its whole licence text (with non-ASCII characters) in the
    License header; Python's email parser returns that as an ``email.header.Header`` object, and
    the shared mapper's ``len(licence)`` then fails. As text it is simply "See upstream files".
    """
    from email.header import Header

    message = shared_message_from_bytes(data)
    for name, value in list(message.items()):
        if isinstance(value, Header):
            message.replace_header(name, str(value))
    return message


from email import message_from_bytes as shared_message_from_bytes  # noqa: E402


def check_compiled_mac(report: Path) -> dict:
    import xml.etree.ElementTree as ET

    modules = [m for m in ET.parse(report).getroot().findall("module") if own_mac_module(m.get("name", ""))]
    bad = [f"{m.get('name')}: {m.get('kind')}" for m in modules if m.get("kind") not in COMPILED_KINDS]
    required = {"macos", "macos.launcher", "macos.platform", "macos.self_test", "macos.access_export.backend"}
    missing = required - {m.get("name") for m in modules}
    if bad or missing:
        raise ValueError("Mac code is not compiled: " + "; ".join(bad + sorted(missing)))
    return {"macModules": len(modules), "passed": True}


def check_distribution_notices(payload_root: Path, report: Path, evidence: Path, *, java_legal: Path,
                               refresh_bundle=False, refresh=None):
    """Map every payload file, check fonts and compiled code, then check (or rewrite) the Mac notices."""
    if refresh is not None:
        refresh_bundle = refresh
    payload = Payload(payload_root)
    original = shared.upstream_files
    shared.upstream_files = _upstream_files(original)
    shared.message_from_bytes = _text_metadata
    try:
        compiled = check_compiled(report, payload.original)
        compiled_mac = check_compiled_mac(report)
        mapper = MacMapper(Path(sys.prefix), report, payload_root, java_legal).map(payload)
        write_json(evidence / "notice-mapping.json", {
            "components": mapper.index(), "unmapped": mapper.unmapped,
            "compiled": compiled, "compiledMac": compiled_mac,
        })
        if refresh_bundle:
            # The notice folder being replaced cannot map yet (the first Mac build ships the Windows bundle).
            mapper.unmapped = [u for u in mapper.unmapped if not u["path"].startswith("CRATOR_Files/legal/third_party/")]
            for key in list(mapper.paths):
                mapper.paths[key] = {p for p in mapper.paths[key] if not p.startswith("CRATOR_Files/legal/third_party/")}
                if not mapper.paths[key]:
                    del mapper.paths[key]
        if mapper.unmapped:
            raise ValueError(f"{len(mapper.unmapped)} shipped files have no known origin; see notice-mapping.json")
        check_fonts(payload.original, mapper.fonts)
        if refresh_bundle:
            import json

            import shutil

            # Seed with the reviewed shared bundle: its pinned upstream notices (fetched once, SHA-256 pinned
            # in tools/notices/sources.json) are reused for the same component versions; nothing is downloaded.
            if NOTICES.exists():
                shutil.rmtree(NOTICES)
            shutil.copytree(shared.ROOT / "legal/third_party", NOTICES)
            shared.refresh(mapper, NOTICES)
            kept = {component.get("bundleDirectory", component["id"])
                    for component in json.loads((NOTICES / "index.json").read_text(encoding="utf-8"))["components"]}
            for folder in NOTICES.iterdir():
                if folder.is_dir() and folder.name not in kept:
                    shutil.rmtree(folder)  # a Windows-only component (pywin32, Visual C++ runtime, …)
            # Origins of the Mac-only notices: describe where they come from, never this Mac's paths.
            index_path = NOTICES / "index.json"
            index = json.loads(index_path.read_text(encoding="utf-8"))
            for component in index["components"]:
                for name, source in component.get("sources", {}).items():
                    if component["kind"] == "java":
                        source["origin"] = "jlink runtime " + name
                    elif component["kind"] == "maven":
                        source["origin"] = "crator-access-export.jar!/META-INF/" + name.removeprefix("jar/")
            write_json(index_path, index)
            print(f"Rewrote {NOTICES}: review it, then build again so the app ships it.", flush=True)
        check_complete(mapper, NOTICES)
        delivered = payload_root / "CRATOR_Files/legal/third_party"
        if not refresh_bundle:
            # The copy inside the app must be the reviewed Mac bundle, too.
            check_complete(mapper, delivered)
        return {"components": len(mapper.index()), "files": len(payload.original)}
    finally:
        shared.upstream_files = original
        shared.message_from_bytes = shared_message_from_bytes
        payload.close()
