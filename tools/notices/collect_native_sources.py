"""One-time publisher-file discovery for the pinned cryptography native notices.

This maintenance helper is never run by the release builder. It reads tagged
publisher repository trees and saves exact licence bytes plus hashes. The
cryptography Cargo.lock establishes these dependency versions; the wheel's
Rust panic paths establish the Rust standard-library source revision.
"""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
DEPENDENCIES = [
    ("asn1-0.24.1", "alex/rust-asn1", ["v0.24.1", "0.24.1"]),
    ("base64-0.23.0", "marshallpierce/rust-base64", ["v0.23.0", "0.23.0"]),
    ("bitflags-2.13.1", "bitflags/bitflags", ["2.13.1", "v2.13.1"]),
    ("cfg-if-1.0.4", "rust-lang/cfg-if", ["1.0.4", "v1.0.4"]),
    ("foreign-types-0.3.2", "sfackler/foreign-types", ["foreign-types-v0.3.2", "v0.3.2", "0.3.2"]),
    ("itoa-1.0.18", "dtolnay/itoa", ["1.0.18", "v1.0.18"]),
    ("libc-0.2.189", "rust-lang/libc", ["0.2.189", "v0.2.189"]),
    ("once_cell-1.21.4", "matklad/once_cell", ["v1.21.4", "1.21.4"]),
    ("openssl-0.10.81", "sfackler/rust-openssl", ["openssl-v0.10.81", "v0.10.81", "0.10.81"]),
    ("pem-4.0.0", "jcreekmore/pem-rs", ["v4.0.0", "4.0.0"]),
    ("portable-atomic-1.14.0", "taiki-e/portable-atomic", ["v1.14.0", "1.14.0"]),
    ("pyo3-0.29.2", "PyO3/pyo3", ["v0.29.2", "0.29.2"]),
    ("self_cell-1.3.0", "Voultapher/self_cell", ["v1.3.0", "1.3.0"]),
    ("rust-stdlib", "rust-lang/rust", ["48a229ceaefd4985c50990b14116b6d856af0985"]),
]


def get(url):
    with urllib.request.urlopen(url, timeout=20) as response:
        return response.read()


def collect(item):
    name, repo, refs = item
    for ref in refs:
        try:
            tree_url = f"https://api.github.com/repos/{repo}/git/trees/{ref}?recursive=1" if repo == "sfackler/rust-openssl" else (
                f"https://api.github.com/repos/{repo}/git/trees/{ref}"
            )
            tree = json.loads(get(tree_url))["tree"]
        except OSError:
            continue
        entries = []
        for file in tree:
            path = file["path"]
            basename = Path(path).name.lower()
            if file["type"] != "blob" or not basename.startswith(("license", "licence", "notice", "copyright")):
                continue
            url = f"https://raw.githubusercontent.com/{repo}/{ref}/{path}"
            data = get(url)
            target = ROOT / "legal/third_party/cryptography-50.0.2/native/rust" / name / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            entries.append({"file": target.relative_to(ROOT / "legal/third_party/cryptography-50.0.2").as_posix(),
                            "url": url, "sha256": hashlib.sha256(data).hexdigest()})
        if entries:
            print(f"{name}: {len(entries)} publisher notice files", flush=True)
            return entries
    raise ValueError(f"Publisher tag/notice unavailable: {name}")


if __name__ == "__main__":
    config_path = ROOT / "tools/notices/sources.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(collect, DEPENDENCIES))
    entries = config["upstream"]["cryptography-50.0.2"]
    by_file = {entry["file"]: entry for entry in entries}
    for result in results:
        by_file.update({entry["file"]: entry for entry in result})
    config["upstream"]["cryptography-50.0.2"] = list(by_file.values())
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8", newline="\n")
