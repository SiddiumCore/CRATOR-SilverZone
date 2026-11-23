# CRATOR macOS Access exporter

This directory provides the macOS-only replacement for Windows COM/ACE Access
creation. It writes a Jet 4 `.mdb` (Access 2000 format; `.accdb` before 23 November 2026)
directly through Jackcess, a pure-Java library;
Microsoft Access, Wine, ODBC, and native database drivers are not required.
Nothing here changes the existing Windows backend.

## Contract

- The low-level Python adapter is
  `create_access_database(csv_path, temp_accdb_path, table_name, headers, mapping) -> int`.
- `headers` and `mapping` come from the existing caller. The backend validates
  them but never sanitizes, renames, reorders, or infers field names.
- The helper creates Access 2000 (Jet 4 `.mdb`) format and makes every field `MEMO`, the
  Jackcess name for Access **Long Text**. `AllowZeroLength` is enabled.
- CSV values are parsed as UTF-8 text (optional UTF-8 BOM), including quoted
  commas, quotes, CR/LF multiline fields, Unicode, empty strings, and leading
  zeroes. No value passes through numeric/date type inference.
- The low-level adapter refuses to overwrite its target. The shared exporter
  should continue supplying a unique adjacent temporary `.mdb`, then perform
  its existing atomic replacement. The standalone convenience wrapper in
  `backend.py` provides the same safety on its own.
- Java is launched as an argument array with `shell=False` behavior. A
  Base64/TSV control file carries field names, so shell metacharacters and tabs
  in names do not alter the command.

## Pinned build and runtime

The shaded helper pins these Maven artifacts:

| Component | Version | Runtime role |
| --- | --- | --- |
| `com.healthmarketscience.jackcess:jackcess` | `4.0.11` | `.accdb` reader/writer |
| `org.apache.commons:commons-lang3` | `3.18.0` (Jackcess dependency) | Jackcess runtime |
| `commons-logging:commons-logging` | `1.2` (Jackcess dependency) | Jackcess runtime |

The helper is compiled for Java 11 bytecode. `macos/build_app.sh` uses the
installed Homebrew `openjdk@17` tools to derive a minimal runtime with `jlink`,
then preserves its complete `legal/` tree. Record the exact JDK version in each
release validation report. `fetch_runtime.sh` is an optional, checksum-pinned
Temurin runtime for direct backend testing; it is not the runtime source used by
the current application build.

Expected packaged layout (either architecture):

```text
CRATOR.app/Contents/
  MacOS/CRATOR
  Resources/
    lib/crator-access-export.jar
    runtime/...
  Frameworks/
    runtime/bin/java
    runtime/lib/...
```

The runtime resolver also understands source/PyInstaller layouts, `jre/`, and
`Resources/runtime/`. Explicit diagnostic overrides are
`CRATOR_JAVA`, `CRATOR_JAVA_HOME`, and `CRATOR_ACCESS_EXPORT_JAR`. A packaged
runtime is preferred to a system Java installation. Every Java candidate is
actually probed, because `/usr/bin/java` can be Apple's no-runtime placeholder.

Build the helper, and optionally fetch the separate test runtime:

```bash
bash macos/access_export/build_helper.sh
bash macos/access_export/fetch_runtime.sh
```

`build_helper.sh` requires Maven and a JDK 11 or newer. The app build creates its
own trimmed runtime under `macos/build/runtime`. `fetch_runtime.sh` refuses to
overwrite its optional test runtime; move an old generated runtime deliberately
before changing that pinned test asset.

## Verification

Unit tests mock Java/JAR discovery and process execution. When both a usable
Java runtime and built helper are present, the final test automatically performs
a real round trip: it creates an `.accdb`, reopens it with Jackcess, checks the
table and Long Text schema, and compares every stored string against the CSV.

```bash
python3 -m pytest -q macos/tests/test_access_export.py
```

The helper's `verify` mode is also available through
`verify_access_database(...)` for packaging smoke tests.

## Redistribution and licenses

- Jackcess 4.0.11, Apache Commons Lang 3.18.0, and Commons Logging 1.2 are
  Apache License 2.0 software. The Maven shade configuration consolidates their
  notice resources and embeds this directory's `LICENSE-APACHE-2.0.txt` and
  `THIRD_PARTY_NOTICES.md` under `META-INF/crator-access-export-licenses/`.
- OpenJDK is distributed under GPLv2 with the Classpath Exception. Package the
  generated runtime's `legal/` tree intact and include its nested code in
  signing/notarizing. The optional downloaded Temurin test runtime carries the
  same licensing family and retains its own license/notice files.
- `THIRD_PARTY_NOTICES.md` records the authoritative project and license links.
  Preserve it beside release build instructions. Do not use `minimizeJar`, as
  it can discard resources/classes Jackcess loads indirectly.
