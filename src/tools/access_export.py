from __future__ import annotations

import csv
import os
import re
import shutil
import sys
import tempfile
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple


TABLE_NAME = "FRMDATA"
# The database is a Jet 4 ``.mdb`` (Access 2002-2003 format), not an ``.accdb`` (owner, 23 November 2026: "Our ERP wants
# mdb file for Access and not accdb"). Every way below makes that format; a file that is not one is never published.
ACCESS_SUFFIX = ".mdb"
ACCESS_2002_FORMAT = 10  # Access.Application NewCurrentDatabase: acNewDatabaseFormatAccess2002 (Jet 4 .mdb)
JET4_ENGINE_TYPE = 5  # ACE OLEDB "Jet OLEDB:Engine Type": 5 = Jet 4.0 (.mdb)
INSTALL_MESSAGE = (
    "MS Access export skipped. Install Microsoft Access or Microsoft Access "
    "Database Engine to create the .mdb output."
)
MACOS_INSTALL_MESSAGE = (
    "Microsoft Access export needs CRATOR's bundled Java runtime and Access "
    "helper. Reinstall the complete macOS CRATOR app."
)


@dataclass
class AccessExportResult:
    ok: bool
    csv_path: Path
    accdb_path: Path
    message: str
    rows_exported: int = 0
    warning_path: Optional[Path] = None


class AccessExportDependencyError(RuntimeError):
    pass


def jet_version(path: Path) -> Optional[int]:
    """The Jet/ACE version byte of an Access database file (``1``: Jet 4, an Access 2000-2003 ``.mdb``), or None when
    the file is not a Jet database (an ``.accdb`` says "Standard ACE DB")."""
    try:
        with Path(path).open("rb") as handle:
            head = handle.read(0x15)
    except OSError:
        return None
    if len(head) < 0x15 or head[4:19] != b"Standard Jet DB":
        return None
    return head[0x14]


def _require_jet4(path: Path, way: str) -> None:
    """Refuse a database that is not a Jet 4 ``.mdb`` (it would not be what the ERP reads), whatever made it."""
    version = jet_version(path)
    if version != 1:
        raise RuntimeError(f"{way} did not create an Access 2002-2003 (.mdb) database (header version {version}).")


def _read_headers(csv_path: Path) -> List[str]:
    with csv_path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        try:
            headers = next(reader)
        except StopIteration as exc:
            raise ValueError(f"CSV is empty: {csv_path}") from exc

    cleaned = [str(header).strip() for header in headers]
    if not any(cleaned):
        raise ValueError(f"CSV has no header row: {csv_path}")
    return cleaned


def _access_field_name(name: str, used: set[str]) -> str:
    # Access field names have a 64 character limit and do not like these chars.
    base = re.sub(r"[\[\]\.!`]", "_", str(name).strip()) or "Field"
    base = re.sub(r"[\x00-\x1f]", "", base).strip() or "Field"
    base = base[:64]

    candidate = base
    index = 2
    while candidate.lower() in used:
        suffix = f"_{index}"
        candidate = f"{base[:64 - len(suffix)]}{suffix}"
        index += 1
    used.add(candidate.lower())
    return candidate


def _field_mapping(headers: Iterable[str]) -> Dict[str, str]:
    used: set[str] = set()
    return {header: _access_field_name(header, used) for header in headers}


def _write_warning(
    csv_path: Path,
    accdb_path: Path,
    message: str,
    warning_path: Optional[Path] = None,
) -> Path:
    # Beside the database it stands for (beside the CSV when both share a folder and a name, as before).
    path = warning_path or accdb_path.with_name(f"{accdb_path.stem}_ACCESS_EXPORT_WARNING.txt")
    recovery = (
        "Reinstall the complete macOS CRATOR app, then run CRATOR again."
        if sys.platform == "darwin"
        else "Install Microsoft Access or Microsoft Access Database Engine, then run CRATOR again."
    )
    path.write_text(
        "\n".join(
            [
                "CRATOR could not create the Microsoft Access output.",
                "",
                f"CSV output: {csv_path}",
                f"Expected Access output: {accdb_path}",
                "",
                message,
                "",
                recovery,
            ]
        ),
        encoding="utf-8",
    )
    return path


def _import_pywin32() -> Tuple[object, object]:
    try:
        import pythoncom  # type: ignore
        import win32com.client  # type: ignore
    except Exception as exc:
        raise AccessExportDependencyError(INSTALL_MESSAGE) from exc
    return pythoncom, win32com.client


def _sql_identifier(name: str) -> str:
    return f"[{name.replace(']', ']]')}]"


def _sql_text(value: object) -> str:
    if value is None:
        value = ""
    return "'" + str(value).replace("'", "''") + "'"


def _schema_column_name(name: str) -> str:
    escaped = name.replace('"', '""')
    return f'"{escaped}"' if any(char.isspace() for char in name) else escaped


def _write_text_isam_import_files(
    csv_path: Path,
    import_dir: Path,
    import_file_name: str,
    headers: List[str],
    mapping: Dict[str, str],
) -> Path:
    import_csv_path = import_dir / import_file_name
    with csv_path.open("r", newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        with import_csv_path.open("w", newline="", encoding="utf-8") as dest:
            writer = csv.DictWriter(dest, fieldnames=[mapping[header] for header in headers])
            writer.writeheader()
            for row in reader:
                writer.writerow(
                    {
                        mapping[header]: "" if row.get(header) is None else str(row.get(header, ""))
                        for header in headers
                    }
                )

    schema_lines = [
        f"[{import_file_name}]",
        "ColNameHeader=True",
        "Format=CSVDelimited",
        "MaxScanRows=0",
        "CharacterSet=65001",  # UTF-8: the import file is written in UTF-8 (ANSI misread every non-English letter)
    ]
    for index, header in enumerate(headers, start=1):
        schema_lines.append(f"Col{index}={_schema_column_name(mapping[header])} LongChar")
    (import_dir / "schema.ini").write_text("\n".join(schema_lines) + "\n", encoding="ascii")
    return import_csv_path


def _create_access_database_with_text_isam(
    csv_path: Path,
    temp_accdb_path: Path,
    table_name: str,
    headers: List[str],
    mapping: Dict[str, str],
) -> int:
    pythoncom, win32_client = _import_pywin32()
    access = None
    db = None
    rows_exported = 0
    import_dir: Optional[Path] = None

    pythoncom.CoInitialize()
    try:
        try:
            access = win32_client.DispatchEx("Access.Application")
        except Exception as exc:
            raise AccessExportDependencyError(INSTALL_MESSAGE) from exc

        access.Visible = False
        try:
            access.DisplayAlerts = False
        except Exception:
            pass

        access.NewCurrentDatabase(str(temp_accdb_path), ACCESS_2002_FORMAT)
        db = access.CurrentDb()

        import_dir = Path(tempfile.mkdtemp(prefix="crator_access_import_"))
        import_file_name = "import.csv"
        _write_text_isam_import_files(csv_path, import_dir, import_file_name, headers, mapping)
        import_table_ref = import_file_name.replace(".", "#")
        db.Execute(
            "SELECT * INTO "
            f"{_sql_identifier(table_name)} "
            "FROM "
            f"[Text;FMT=Delimited;HDR=Yes;DATABASE={import_dir};].[{import_table_ref}]",
            128,  # DAO dbFailOnError
        )
        db.TableDefs.Refresh()
        count_recordset = db.OpenRecordset(
            f"SELECT COUNT(*) AS RowCount FROM {_sql_identifier(table_name)}"
        )
        try:
            rows_exported = int(count_recordset.Fields("RowCount").Value)
        finally:
            count_recordset.Close()

        return rows_exported
    finally:
        if db is not None:
            try:
                db.Close()
            except Exception:
                pass
        if access is not None:
            try:
                access.CloseCurrentDatabase()
            except Exception:
                pass
            try:
                access.Quit()
            except Exception:
                pass
        if import_dir is not None:
            shutil.rmtree(import_dir, ignore_errors=True)
        pythoncom.CoUninitialize()


def _create_access_database_with_access_rows(
    csv_path: Path,
    temp_accdb_path: Path,
    table_name: str,
    headers: List[str],
    mapping: Dict[str, str],
) -> int:
    pythoncom, win32_client = _import_pywin32()
    access = None
    db = None
    recordset = None
    rows_exported = 0

    pythoncom.CoInitialize()
    try:
        try:
            access = win32_client.DispatchEx("Access.Application")
        except Exception as exc:
            raise AccessExportDependencyError(INSTALL_MESSAGE) from exc

        access.Visible = False
        try:
            access.DisplayAlerts = False
        except Exception:
            pass

        access.NewCurrentDatabase(str(temp_accdb_path), ACCESS_2002_FORMAT)
        db = access.CurrentDb()

        table_def = db.CreateTableDef(table_name)
        for header in headers:
            field = table_def.CreateField(mapping[header], 12)  # 12 = DAO dbMemo / Long Text
            try:
                field.AllowZeroLength = True
            except Exception:
                pass
            table_def.Fields.Append(field)
        db.TableDefs.Append(table_def)
        db.TableDefs.Refresh()

        workspace = access.DBEngine.Workspaces(0)
        recordset = db.OpenRecordset(table_name)
        transaction_open = False
        try:
            workspace.BeginTrans()
            transaction_open = True
            with csv_path.open("r", newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                for row in reader:
                    recordset.AddNew()
                    for header in headers:
                        value = row.get(header, "")
                        recordset.Fields(mapping[header]).Value = "" if value is None else str(value)
                    recordset.Update()
                    rows_exported += 1
            workspace.CommitTrans()
            transaction_open = False
        except Exception:
            if transaction_open:
                try:
                    workspace.Rollback()
                except Exception:
                    pass
            raise

        return rows_exported
    finally:
        if recordset is not None:
            try:
                recordset.Close()
            except Exception:
                pass
        if db is not None:
            try:
                db.Close()
            except Exception:
                pass
        if access is not None:
            try:
                access.CloseCurrentDatabase()
            except Exception:
                pass
            try:
                access.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()


def _create_access_database_with_adox(
    csv_path: Path,
    temp_accdb_path: Path,
    table_name: str,
    headers: List[str],
    mapping: Dict[str, str],
) -> int:
    pythoncom, win32_client = _import_pywin32()
    catalog = None
    connection = None
    rows_exported = 0

    pythoncom.CoInitialize()
    try:
        provider_errors: List[str] = []
        for provider in ("Microsoft.ACE.OLEDB.16.0", "Microsoft.ACE.OLEDB.12.0"):
            try:
                catalog = win32_client.Dispatch("ADOX.Catalog")
                connection_string = (f"Provider={provider};Data Source={temp_accdb_path};"
                                     f"Jet OLEDB:Engine Type={JET4_ENGINE_TYPE};")
                catalog.Create(connection_string)
                connection = catalog.ActiveConnection
                break
            except Exception as exc:
                provider_errors.append(f"{provider}: {exc}")
                catalog = None
                connection = None
                try:
                    if temp_accdb_path.exists():
                        temp_accdb_path.unlink()
                except OSError:
                    pass

        if connection is None:
            raise AccessExportDependencyError(
                f"{INSTALL_MESSAGE} ACE provider errors: {'; '.join(provider_errors)}"
            )

        field_sql = ", ".join(
            f"{_sql_identifier(mapping[header])} LONGTEXT" for header in headers
        )
        connection.Execute(f"CREATE TABLE {_sql_identifier(table_name)} ({field_sql})")

        columns_sql = ", ".join(_sql_identifier(mapping[header]) for header in headers)
        with csv_path.open("r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                values_sql = ", ".join(_sql_text(row.get(header, "")) for header in headers)
                connection.Execute(
                    f"INSERT INTO {_sql_identifier(table_name)} ({columns_sql}) VALUES ({values_sql})"
                )
                rows_exported += 1

        return rows_exported
    finally:
        if connection is not None:
            try:
                connection.Close()
            except Exception:
                pass
        pythoncom.CoUninitialize()


def _create_access_database(
    csv_path: Path,
    temp_accdb_path: Path,
    table_name: str,
    headers: List[str],
    mapping: Dict[str, str],
    cancel_event: Optional[threading.Event] = None,
) -> int:
    if cancel_event is not None and cancel_event.is_set():
        raise InterruptedError("Access export was cancelled")
    if sys.platform == "darwin":
        # Jackcess is isolated under macos/ so the Windows COM/ACE stack and
        # its PyInstaller build remain unchanged.
        from macos.access_export import create_access_database

        return create_access_database(
            csv_path=csv_path,
            temp_accdb_path=temp_accdb_path,
            table_name=table_name,
            headers=headers,
            mapping=mapping,
            cancel_event=cancel_event,
        )

    def jet4(way: str, create) -> int:
        rows = create(
            csv_path=csv_path,
            temp_accdb_path=temp_accdb_path,
            table_name=table_name,
            headers=headers,
            mapping=mapping,
        )
        _require_jet4(temp_accdb_path, way)
        return rows

    try:
        return jet4("Access", _create_access_database_with_text_isam)
    except Exception as access_error:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("Access export was cancelled") from access_error
        try:
            if temp_accdb_path.exists():
                temp_accdb_path.unlink()
        except OSError:
            pass
        try:
            return jet4("Access", _create_access_database_with_access_rows)
        except Exception as rows_error:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("Access export was cancelled") from rows_error
            try:
                if temp_accdb_path.exists():
                    temp_accdb_path.unlink()
            except OSError:
                pass
            try:
                return jet4("The Access Database Engine", _create_access_database_with_adox)
            except AccessExportDependencyError as adox_error:
                raise AccessExportDependencyError(
                    f"{access_error} {rows_error} {adox_error}"
                ) from adox_error


def export_csv_to_access(
    csv_path: Path | str,
    accdb_path: Optional[Path | str] = None,
    table_name: str = TABLE_NAME,
    cancel_event: Optional[threading.Event] = None,
) -> AccessExportResult:
    csv_path = Path(csv_path).resolve()
    accdb_path = Path(accdb_path).resolve() if accdb_path else csv_path.with_suffix(ACCESS_SUFFIX)
    temp_accdb_path = accdb_path.with_name(f".{accdb_path.stem}.{uuid.uuid4().hex}.tmp{ACCESS_SUFFIX}")

    try:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("Access export was cancelled")
        if not csv_path.exists():
            raise FileNotFoundError(f"CSV output not found: {csv_path}")
        headers = _read_headers(csv_path)
        mapping = _field_mapping(headers)

        if temp_accdb_path.exists():
            temp_accdb_path.unlink()

        rows_exported = _create_access_database(
            csv_path=csv_path,
            temp_accdb_path=temp_accdb_path,
            table_name=table_name,
            headers=headers,
            mapping=mapping,
            cancel_event=cancel_event,
        )
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("Access export was cancelled")

        # The temporary database lives beside the destination so ``os.replace``
        # can atomically publish it without first deleting a known-good output.
        # If replacement fails (for example because Access still has the file
        # open on Windows), the previous database therefore remains intact.
        os.replace(temp_accdb_path, accdb_path)

        warning_path = accdb_path.with_name(f"{accdb_path.stem}_ACCESS_EXPORT_WARNING.txt")
        if warning_path.exists():
            warning_path.unlink()

        return AccessExportResult(
            ok=True,
            csv_path=csv_path,
            accdb_path=accdb_path,
            rows_exported=rows_exported,
            message=f"Access database created: {accdb_path}",
        )
    except InterruptedError:
        try:
            if temp_accdb_path.exists():
                temp_accdb_path.unlink()
        except OSError:
            pass
        raise
    except Exception as exc:
        try:
            if temp_accdb_path.exists():
                temp_accdb_path.unlink()
        except OSError:
            pass

        message = str(exc) or INSTALL_MESSAGE
        if isinstance(exc, AccessExportDependencyError):
            message = MACOS_INSTALL_MESSAGE if sys.platform == "darwin" else INSTALL_MESSAGE
        try:
            warning_path = _write_warning(csv_path, accdb_path, message)
        except Exception:
            warning_path = None
        return AccessExportResult(
            ok=False,
            csv_path=csv_path,
            accdb_path=accdb_path,
            warning_path=warning_path,
            message=message,
        )
