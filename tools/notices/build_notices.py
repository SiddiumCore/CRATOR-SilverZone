"""Map a ZIP/staged payload to its origins, refresh notices, or check committed notices.

Refresh is explicit; release builds use check mode, never the network. Upstream
bytes and hashes are preserved. Fetches must be listed in sources.json and come
from publisher repositories at pinned revisions. This tool never imports the
build environment's packages or executes code from the compilation report.
"""

import argparse
from collections import defaultdict
import csv
from email import message_from_bytes
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.release_paths import MAX_PAYLOAD_DIR, MAX_PAYLOAD_FILE, path_length

NOTICE_WORDS = ("license", "licence", "notice", "copying", "copyright", "authors", "ofl")


def normalize(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def slash(value):
    return str(value).replace("\\", "/")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def notice_file(notices, component, name):
    directory = component.get("bundleDirectory", component["id"])
    filename = component.get("sources", {}).get(name, {}).get("bundleFile", name)
    parts = PurePosixPath(filename).parts
    if (not directory or any(c in directory for c in "/\\:%") or directory in {".", ".."}
            or not parts or filename.startswith("/") or any(c in filename for c in "\\:%")
            or any(part in {".", ".."} for part in parts)):
        raise ValueError("Unsafe notice bundle path")
    folder = (notices / directory).resolve()
    target = (folder / filename).resolve()
    if not folder.is_relative_to(notices.resolve()) or not target.is_relative_to(folder):
        raise ValueError("Unsafe notice bundle path")
    return target


def compact_bundle(source, destination, zip_prefix):
    """Preserve reviewed bytes and names, with shorter physical paths only where needed."""
    index = json.loads((source / "index.json").read_text(encoding="utf-8"))
    used = set()
    for component in index["components"]:
        directory = component["id"]
        if path_length(f"{zip_prefix}/{directory}") > min(MAX_PAYLOAD_DIR, MAX_PAYLOAD_FILE - 33):
            directory = "c-" + digest(component["id"].encode())[:12]
        for name in component["files"]:
            original = notice_file(source, component, name)
            filename = name
            relative = PurePosixPath(directory) / filename
            if (path_length(f"{zip_prefix}/{relative}") > MAX_PAYLOAD_FILE
                    or any(path_length(f"{zip_prefix}/{parent}") > MAX_PAYLOAD_DIR for parent in relative.parents)):
                filename = "n-" + digest(name.encode())[:12] + PurePosixPath(name).suffix
            relative = PurePosixPath(directory) / filename
            if (path_length(f"{zip_prefix}/{relative}") > MAX_PAYLOAD_FILE
                    or any(path_length(f"{zip_prefix}/{parent}") > MAX_PAYLOAD_DIR for parent in relative.parents)):
                raise ValueError("Notice bundle cannot fit the release path budgets")
            if relative.as_posix().casefold() in used:
                raise ValueError("Duplicate notice bundle path")
            used.add(relative.as_posix().casefold())
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(original.read_bytes())
            if filename != name:
                component.setdefault("sources", {}).setdefault(name, {})["bundleFile"] = filename
        if directory != component["id"]:
            component["bundleDirectory"] = directory
    write_json(destination / "index.json", index)


class Payload:
    def __init__(self, path):
        self.path = Path(path)
        self.zip = zipfile.ZipFile(path) if self.path.is_file() else None
        if self.zip:
            names = [n for n in self.zip.namelist() if not n.endswith("/")]
        else:
            names = [p.relative_to(path).as_posix() for p in self.path.rglob("*") if p.is_file()]
        self.original = {}
        for name in names:
            clean = slash(name)
            if clean.startswith("versions/"):
                clean = clean.split("/", 2)[2]
            elif self.zip and any(n.startswith("versions/") for n in names):
                clean = "@bootstrap/" + clean
            if clean in self.original:
                # Bootstrap/outer manifest are separately owned, not silently dropped.
                clean = "@bootstrap/" + clean
            self.original[clean] = name

    def read(self, name):
        original = self.original[name]
        return self.zip.read(original) if self.zip else (self.path / original).read_bytes()

    def close(self):
        if self.zip:
            self.zip.close()


def production_packages(web):
    lock = json.loads((web / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    found = {}
    queue = [("", name) for name in lock[""].get("dependencies", {})]
    while queue:
        parent, name = queue.pop()
        locations = [parent + "/node_modules/" + name] if parent else []
        current = parent
        while "/node_modules/" in current:
            current = current.rsplit("/node_modules/", 1)[0]
            locations.append(current + "/node_modules/" + name)
        locations.append("node_modules/" + name)
        location = next((p.lstrip("/") for p in locations if p.lstrip("/") in lock), None)
        if location is None:
            raise ValueError(f"Unresolved production npm dependency: {name}")
        if location in found:
            continue
        item = lock[location]
        if item.get("dev"):
            raise ValueError(f"Production npm dependency marked dev: {name}")
        found[location] = dict(item, name=name)
        queue.extend((location, dep) for dep in item.get("dependencies", {}))
    return found


class Mapper:
    def __init__(self, environment, report, repo=ROOT):
        self.env = Path(environment)
        self.repo = Path(repo)
        self.site = self.env / "Lib/site-packages"
        self.report = ET.parse(report).getroot()
        if self.report.get("completion") != "yes":
            raise ValueError("Incomplete compilation report")
        self.components = {}
        self.source_owners = defaultdict(set)
        self.top_levels = defaultdict(set)
        self.pip = {}
        self.conda = {}
        self.paths = defaultdict(set)
        self.unmapped = []
        self.fonts = set()
        self.report_dest = {}
        self._environment()
        self.npm = production_packages(self.repo / "web")
        # Vite's delivered preload/polyfill helpers require notices despite the
        # compiler itself being a dev dependency. No other dev tree is inventoried.
        lock = json.loads((self.repo / "web/package-lock.json").read_text(encoding="utf-8"))["packages"]
        if "node_modules/vite" in lock:
            self.npm["node_modules/vite"] = dict(lock["node_modules/vite"], name="vite")
        for location in self.npm:
            self.npm_component(location)
        self._report_paths()

    def component(self, name, version, kind, licence="See upstream files", homepage="", **extra):
        key = f"{normalize(name)}-{version}"
        self.components.setdefault(key, dict(name=name, version=version, kind=kind, licence=licence,
                                             homepage=homepage, **extra))
        return key

    def _environment(self):
        for folder in sorted(self.site.glob("*.dist-info")):
            metadata = message_from_bytes((folder / "METADATA").read_bytes())
            # A value with non-ASCII bytes comes back as an email Header, not a str (FINDINGS F8).
            field = lambda key: str(metadata.get(key) or "")  # noqa: E731
            name, version = field("Name"), field("Version")
            links = [str(link) for link in metadata.get_all("Project-URL", [])]
            homepage = field("Home-page") or next((v.split(",", 1)[-1].strip() for v in links), "")
            licence = field("License-Expression") or field("License") or "See upstream files"
            if len(licence) > 180 or "\n" in licence:
                licence = "See upstream files"
            key = self.component(name, version, "pip", licence, homepage)
            self.pip[normalize(name)] = (key, folder, metadata)
            record = folder / "RECORD"
            if record.is_file():
                for row in csv.reader(io.StringIO(record.read_text(encoding="utf-8"))):
                    source = (self.site / row[0]).resolve()
                    self.source_owners[slash(source).lower()].add(key)
                    if row[0].endswith((".py", ".pyd")) and not row[0].startswith(".."):
                        self.top_levels[row[0].split("/", 1)[0].split(".", 1)[0]].add(key)
            top = folder / "top_level.txt"
            if top.is_file():
                for name in top.read_text().splitlines():
                    self.top_levels[name.strip()].add(key)
        for file in sorted((self.env / "conda-meta").glob("*.json")):
            metadata = json.loads(file.read_text(encoding="utf-8"))
            about_file = Path(metadata.get("link", {}).get("source", "")) / "info/about.json"
            about = json.loads(about_file.read_text(encoding="utf-8")) if about_file.is_file() else {}
            key = self.component(metadata["name"], metadata["version"], "conda", metadata.get("license", ""),
                                 about.get("home", "") or about.get("dev_url", ""), build=metadata.get("build", ""))
            self.conda[key] = metadata
            for name in metadata.get("files", []):
                self.source_owners[slash((self.env / name).resolve()).lower()].add(key)
        python = [k for k, m in self.conda.items() if m["name"] == "python"]
        if len(python) != 1:
            raise ValueError("Exactly one conda Python runtime is required")
        self.python = python[0]
        runtime = self.report.find("python")
        if runtime is not None and runtime.get("python_version") != self.components[self.python]["version"]:
            raise ValueError("Python environment/report version mismatch")
        nuitka = self.pip.get("nuitka")
        if not nuitka or self.components[nuitka[0]]["version"] != self.report.get("nuitka_version"):
            raise ValueError("Nuitka environment/report version mismatch")
        self.nuitka = nuitka[0]
        self.own = self.component("CRATOR", "own", "own", "Proprietary")
        self.model = self.component("PP-OCRv6-small-rec-onnx", "b8f84f0b80c529de40b4fbb3544b84fa7233a513",
                                    "model", "Apache-2.0",
                                    "https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec_onnx")

    def source_owner(self, source):
        source = slash(source)
        source = source.replace("${sys.prefix}", slash(self.env))
        return self.source_owners.get(source.lower(), set())

    def _report_paths(self):
        for tag, dest, source in [("data_file", "name", "source"),
                                  ("included_dll", "dest_path", "source_path"),
                                  ("included_extension", "dest_path", "source_path")]:
            for item in self.report.findall(tag):
                if item.get("ignored") == "yes":
                    continue
                name = slash(item.get(dest, ""))
                self.report_dest[name] = item.get(source, "")

    def compiled_origins(self):
        origins = {self.own, self.python, self.nuitka}
        versions = {normalize(m.get("name")): m.get("version")
                    for m in self.report.findall("distributions/distribution")}
        for module in self.report.findall("module"):
            name = module.get("name", "")
            source = slash(module.get("source_path", ""))
            distribution = module.get("distribution")
            if distribution:
                item = self.pip.get(normalize(distribution))
                if not item or versions.get(normalize(distribution)) != self.components[item[0]]["version"]:
                    raise ValueError(f"Compiled distribution/environment version mismatch: {distribution}")
                origins.add(item[0])
            elif source.startswith("${sys.prefix}/lib/site-packages/"):
                if name.endswith(("-preLoad", "-postLoad")):
                    origins.add(self.nuitka)
                    continue
                owners = self.source_owner(source)
                if not owners and name == "pywin32_system32":
                    owners = {self.pip["pywin32"][0]}
                if not owners:
                    owners = self.top_levels.get(name.split(".")[0], set())
                if not owners:
                    self.unmapped.append({"path": f"compiled:{name}", "reason": "No RECORD/top_level owner"})
                origins.update(owners)
            elif source.startswith("${sys.prefix}/"):
                origins.add(self.python)
            elif source.startswith("${cwd}/"):
                own = name in {"main", "__main__", "agent", "src"} or name.startswith(("agent.", "src.", "multidist-"))
                origins.add(self.own if own else self.nuitka)
            else:
                self.unmapped.append({"path": f"compiled:{name}", "reason": f"Unknown module source: {source}"})
        return origins

    def npm_component(self, location):
        item = self.npm[location]
        package = self.repo / "web" / location
        metadata = json.loads((package / "package.json").read_text(encoding="utf-8"))
        if metadata["version"] != item["version"]:
            raise ValueError(f"npm install/lock version mismatch: {item['name']}")
        return self.component(item["name"], item["version"], "npm", item.get("license", metadata.get("license", "")),
                              metadata.get("homepage", ""), location=location)

    def map(self, payload, *, omit_reportlab_fonts=False):
        compiled = self.compiled_origins()
        font_bytes = defaultdict(set)
        for location, item in self.npm.items():
            if item["name"] not in {"@fontsource-variable/geist", "@fontsource-variable/geist-mono"}:
                continue
            for file in (self.repo / "web" / location / "files").glob("*.woff*"):
                font_bytes[digest(file.read_bytes())].add(self.npm_component(location))
        provenance = "CRATOR_Files/ui/bundle-origins.json"
        manifest = json.loads(payload.read(provenance)) if provenance in payload.original else None
        notice_index = "CRATOR_Files/legal/third_party/index.json"
        notice_paths = None
        if notice_index in payload.original:
            notice_paths = {}
            for component in json.loads(payload.read(notice_index))["components"]:
                directory = component.get("bundleDirectory", component["id"])
                for name in component["files"]:
                    filename = component.get("sources", {}).get(name, {}).get("bundleFile", name)
                    relative = directory + "/" + filename
                    if relative in notice_paths:
                        raise ValueError("Duplicate notice bundle path")
                    notice_paths[relative] = component["id"]
        legacy = json.loads((self.repo / "tools/notices/sources.json").read_text(encoding="utf-8")).get("legacy_ui", {})
        for name in sorted(payload.original):
            if omit_reportlab_fonts and name.startswith("reportlab/fonts/"):
                continue
            owners = set()
            suffix = PurePosixPath(name).suffix.lower()
            if name in {"CRATOR.exe", "CRATORRunner.exe"}:
                owners = compiled
            elif name in {"@bootstrap/CRATOR.exe", "@bootstrap/update-manifest.json", "@bootstrap/current.json",
                          "update-manifest.json", "current.json"}:
                owners = {self.own}
            elif name.startswith("CRATOR_Files/legal/third_party/"):
                tail = name.removeprefix("CRATOR_Files/legal/third_party/")
                key = notice_paths.get(tail) if notice_paths is not None else tail.split("/", 1)[0]
                owners = {key} if key in self.components else ({self.own} if tail == "index.json" else set())
            elif name.startswith("CRATOR_Files/ui/") and suffix in {".woff", ".woff2", ".ttf", ".otf", ".ttc"}:
                owners = font_bytes.get(digest(payload.read(name)), set())
                if owners:
                    self.fonts.add(name)
            elif name.startswith("CRATOR_Files/ui/") and suffix in {".js", ".css"}:
                content_hash = digest(payload.read(name))
                entry = manifest.get("files", {}).get(name.removeprefix("CRATOR_Files/ui/")) if manifest else legacy.get(content_hash)
                if entry and (not manifest or entry["sha256"] == content_hash):
                    owners = {self.own}
                    for location, version in entry["packages"].items():
                        key = self.npm_component(location)
                        if version != self.components[key]["version"]:
                            raise ValueError(f"Shipped npm/lock version mismatch: {location}")
                        owners.add(key)
            elif name in {"CRATOR_Files/src/generic/models/ppocr/PP-OCRv6_small_rec.onnx.enc",
                          "CRATOR_Files/src/generic/models/ppocr/PP-OCRv6_small_rec.dict.txt"}:
                owners = {self.model}
            elif name.startswith("CRATOR_Files/"):
                # Only named application resource roots; new roots must be reviewed.
                roots = {"ui": self.repo / "web/dist", "templates": self.repo / "templates",
                         "legal": self.repo / "legal", "src/generic/models": self.repo / "src/generic/models",
                         "licensing": self.repo / "licensing"}
                for prefix, root in roots.items():
                    base = f"CRATOR_Files/{prefix}/"
                    if name.startswith(base):
                        relative = name.removeprefix(base)
                        source = root / relative
                        if source.name.endswith(".onnx.enc") and prefix == "src/generic/models":
                            source = source.with_suffix("")
                        if source.is_file():
                            owners = {self.own}
                if name in {"CRATOR_Files/TEST_BUILD_NEVER_PUBLISH.txt", "CRATOR_Files/integrity.json",
                              "CRATOR_Files/integrity.json.sig"}:
                    owners = {self.own}
                if name == "CRATOR_Files/legal/THIRD_PARTY_NOTICES.txt":
                    owners = {self.own}
            else:
                owners = self.source_owner(self.report_dest.get(name, ""))
                if not owners:
                    # RECORD files are also indexed at their destination. Relocated
                    # extensions/DLLs require the report, rather than basename guesses.
                    owners = self.source_owner(slash(self.site / name))
            if not owners:
                self.unmapped.append({"path": name, "reason": "No report/RECORD/conda/npm/application origin"})
            for key in owners:
                self.paths[key].add(name)
        return self

    def index(self):
        return [dict(self.components[key], id=key, shippedPaths=sorted(paths))
                for key, paths in sorted(self.paths.items()) if self.components[key]["kind"] != "own"]


def upstream_files(mapper, component):
    key = component["id"]
    files = {}
    if component["kind"] == "pip":
        _, folder, metadata = mapper.pip[normalize(component["name"])]
        for path in folder.rglob("*"):
            if path.is_file() and ("licenses" in path.relative_to(folder).parts or
                                   any(word in path.name.lower() for word in NOTICE_WORDS)):
                files["dist-info/" + path.relative_to(folder).as_posix()] = path
        for name in metadata.get_all("License-File", []):
            candidates = [folder / "licenses" / name, folder / name]
            path = next((p for p in candidates if p.is_file()), None)
            if path is None:
                raise ValueError(f"Declared License-File missing: {key}/{name}")
            files["dist-info/" + path.relative_to(folder).as_posix()] = path
        # Native publisher bundles and font-specific notices live outside dist-info.
        for source, owners in mapper.source_owners.items():
            path = Path(source)
            if key in owners and path.is_file() and any(word in path.name.lower() for word in NOTICE_WORDS):
                if ("reportlab/fonts" not in slash(path).lower() and path.is_relative_to(mapper.site)
                        and not any(part.endswith(".dist-info") for part in path.parts)):
                    files["site-packages/" + path.relative_to(mapper.site).as_posix()] = path
        if normalize(component["name"]) == "nuitka":
            files = {n: p for n, p in files.items() if p.name in {"LICENSE.txt", "LICENSE-RUNTIME.txt", "NOTICE.txt"}}
    elif component["kind"] == "conda":
        cache = Path(mapper.conda[key]["link"]["source"])
        for path in (cache / "info/licenses").rglob("*"):
            if path.is_file():
                files[path.relative_to(cache).as_posix()] = path
    elif component["kind"] == "npm":
        package = mapper.repo / "web" / component["location"]
        for path in package.iterdir():
            if path.is_file() and any(word in path.name.lower() for word in NOTICE_WORDS):
                files[path.name] = path
    return files


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def refresh(mapper, destination, *, fetch=False):
    sources = json.loads((mapper.repo / "tools/notices/sources.json").read_text(encoding="utf-8"))
    components = mapper.index()
    fetched = []
    for component in components:
        key = component["id"]
        folder = destination / key
        folder.mkdir(parents=True, exist_ok=True)
        component["files"] = []
        component["sources"] = {}
        for name, source in sorted(upstream_files(mapper, component).items()):
            data = source.read_bytes()
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            component["files"].append(name)
            component["sources"][name] = {"origin": slash(source.relative_to(mapper.env)) if source.is_relative_to(mapper.env)
                                          else slash(source), "sha256": digest(data)}
        for entry in sources.get("upstream", {}).get(key, []):
            name, url = entry["file"], entry["url"]
            target = folder / name
            if fetch:
                with urllib.request.urlopen(url, timeout=60) as response:
                    data = response.read()
                if entry.get("member"):  # a file inside a published package (DirectML's terms in its NuGet package)
                    with zipfile.ZipFile(io.BytesIO(data)) as package:
                        data = package.read(entry["member"])
            elif target.is_file():
                data = target.read_bytes()
            else:
                raise ValueError(f"Missing upstream notice; use explicit --fetch: {url}")
            if entry.get("sha256") and digest(data) != entry["sha256"]:
                raise ValueError(f"Upstream notice hash changed: {url}")
            if fetch:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            component["files"].append(name)
            component["sources"][name] = {"url": url, **({"member": entry["member"]} if entry.get("member") else {}),
                                          "sha256": digest(data), "outsideEnvironment": True}
            fetched.append({"component": key, "file": name, "url": url})
        if not component["files"]:
            raise ValueError(f"No upstream licence files: {key}")
        component["licence"] = sources.get("licence_names", {}).get(key, component["licence"])
        component["homepage"] = sources.get("homepages", {}).get(key, component["homepage"])
    write_json(destination / "index.json", {"schemaVersion": 1, "components": components})
    return fetched


def check_complete(mapper, notices):
    if mapper.unmapped:
        raise ValueError("Unmapped shipped files: " + json.dumps(mapper.unmapped))
    committed = json.loads((notices / "index.json").read_text(encoding="utf-8"))["components"]
    upstream = json.loads((mapper.repo / "tools/notices/sources.json").read_text(encoding="utf-8")).get("upstream", {})
    by_name = {normalize(c["name"]): c for c in committed}
    for shipped in mapper.index():
        component = by_name.get(normalize(shipped["name"]))
        if not component:
            raise ValueError(f"Missing committed notice folder: {shipped['id']}")
        if component["version"] != shipped["version"]:
            raise ValueError(f"Notice version mismatch: {shipped['name']}")
        if not (notices / component.get("bundleDirectory", component["id"])).is_dir():
            raise ValueError(f"Missing committed notice folder: {shipped['id']}")
        if component.get("build", "") != shipped.get("build", ""):
            raise ValueError(f"Conda build mismatch: {shipped['id']}")
        if not component.get("files"):
            raise ValueError(f"Empty committed notice folder: {shipped['id']}")
        for name in component["files"]:
            file = notice_file(notices, component, name)
            if not file.is_file() or digest(file.read_bytes()) != component["sources"][name]["sha256"]:
                raise ValueError(f"Missing/changed upstream notice: {file}")
        for entry in upstream.get(shipped["id"], []):
            if component["sources"].get(entry["file"], {}).get("sha256") != entry["sha256"]:
                raise ValueError(f"Pinned upstream notice missing/changed: {shipped['id']}/{entry['file']}")
        # Compare local upstream notice bytes as well: a repacked native wheel
        # cannot quietly change its bundled notices while retaining its version.
        for name, source in upstream_files(mapper, shipped).items():
            expected = component["sources"].get(name, {}).get("sha256")
            if expected != digest(source.read_bytes()):
                raise ValueError(f"Upstream notice changed; refresh required: {shipped['id']}/{name}")


def readable_bundle(notices):
    index = json.loads((notices / "index.json").read_text(encoding="utf-8"))
    texts = ["CRATOR open-source licences\n\nThese terms apply to the named components, not to CRATOR's own code.\n"]
    for component in index["components"]:
        texts.append(f"\n{'=' * 72}\n{component['name']} {component['version']}\n{component['homepage']}\n")
        for name in component["files"]:
            path = notice_file(notices, component, name)
            data = path.read_bytes()
            if PurePosixPath(name).suffix.lower() in {".docx", ".rtf"}:
                relative = path.relative_to(notices.resolve()).as_posix()
                texts.append(f"\n{name}: original document supplied in third_party/{relative}\n")
                continue
            try:
                value = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                value = data.decode("cp1252")
            texts.append(f"\n--- {name} ---\n{value}\n")
    return "".join(texts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--environment", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--notices", type=Path, default=ROOT / "legal/third_party")
    parser.add_argument("--output-report", type=Path, required=True)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--omit-reportlab-fonts", action="store_true")
    options = parser.parse_args()
    payload = Payload(options.payload)
    try:
        mapper = Mapper(options.environment, options.report).map(payload, omit_reportlab_fonts=options.omit_reportlab_fonts)
        report = {"components": mapper.index(), "unmapped": mapper.unmapped,
                  "files": {name: sorted(k for k, paths in mapper.paths.items() if name in paths)
                            for name in payload.original if not options.omit_reportlab_fonts or not name.startswith("reportlab/fonts/")},
                  "fetched": [], "uiFonts": sorted(mapper.fonts)}
        write_json(options.output_report, report)
        if mapper.unmapped:
            raise ValueError("Unmapped shipped files; see " + str(options.output_report))
        if options.refresh:
            report["fetched"] = refresh(mapper, options.notices, fetch=options.fetch)
        check_complete(mapper, options.notices)
        report["componentCount"] = len(mapper.index())
        report["noticeBytes"] = sum(p.stat().st_size for p in options.notices.rglob("*") if p.is_file())
        write_json(options.output_report, report)
        print(f"Mapped {len(report['files'])} files; {report['componentCount']} components; {report['noticeBytes']} notice bytes")
    finally:
        payload.close()


if __name__ == "__main__":
    main()
