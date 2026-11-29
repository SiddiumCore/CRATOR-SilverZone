"""CRATOR's command line: reads a folder of scanned sheets with a template.

The CRATOR agent starts this for every run (bubble reading, handwriting
reading); it can also be run by hand:

    python main.py -i <scans> -o <results> --template <template.json> [-t 8]

Heavy modules (OpenCV, pandas, the engine) are imported inside the functions:
worker processes of the runner re-import this module, so its top level stays
light and each worker starts fast.
"""

import argparse
import os
import sys
from pathlib import Path

MIN_THREADS = 1
MAX_THREADS = max(1, os.cpu_count() or 1)
EXPORT_FORMATS = ("csv", "xlsx", "accdb")
# Templates used when --template is not given: the app's default sheet, and the
# The olympiad template with the contact band crop for --contactInfoOnly.
DEFAULT_TEMPLATE = Path("templates") / "library" / "olympiad-50"
CONTACT_TEMPLATE = Path("templates") / "main"


def runtime_template(relative):
    from src.runtime_paths import is_packaged, resource_root

    return resource_root() / relative if is_packaged() else relative


def runner_preflight(*, paths=None, executable=None, enforced=None, verifier=None):
    from src.build_info import BUILD_ID, licensing_enforced
    from src.runtime_paths import RuntimePaths

    paths = paths or RuntimePaths()
    paths.prepare()
    enforced = licensing_enforced() if enforced is None else enforced
    if not paths.packaged or not enforced:
        return
    from agent.version import APP_VERSION
    from src.licensing.integrity import verify_runner
    from src.licensing.messages import message

    # The runner checks only its own executable (milliseconds). The agent already checks the whole
    # payload in the background at start-up; repeating that here cost ~0.5 s on every batch.
    result = (verifier or verify_runner)(
        paths.payload, executable or sys.executable, version=APP_VERSION, build=BUILD_ID,
    )
    if not result.ok:
        print("CRATOR: " + message("tampered"), file=sys.stderr)
        raise SystemExit(29)
    from src.generic.model_assets import ModelFileError, validate_encrypted_models

    try:
        validate_encrypted_models()
    except ModelFileError as error:
        print("CRATOR: " + str(error), file=sys.stderr)
        raise SystemExit(30) from None


def _logger():
    from src.log import logger

    return logger


def normalize_num_threads(value):
    """Worker count within 1..CPU count (4 when the value is not a number)."""
    try:
        count = int(value)
    except (TypeError, ValueError):
        _logger().warning(f"Invalid --numThreads value '{value}', using 4")
        return 4
    if count < MIN_THREADS:
        _logger().warning(f"--numThreads must be at least {MIN_THREADS}; using {MIN_THREADS}")
        return MIN_THREADS
    if count > MAX_THREADS:
        _logger().warning(f"--numThreads must be at most {MAX_THREADS}; using {MAX_THREADS}")
        return MAX_THREADS
    return count


def normalize_info_threads(value):
    from src.utils.ai_rate import AI_DEFAULT_AT_ONCE, clamp_at_once

    try:
        int(value)
    except (TypeError, ValueError):
        _logger().warning(f"Invalid --infoThreads value '{value}', using {AI_DEFAULT_AT_ONCE}")
    return clamp_at_once(value)


def normalize_formats(value):
    """Requested result files, always including CSV."""
    requested = [item.strip().lower() for item in str(value or "csv,xlsx").split(",") if item.strip()]
    requested = ["accdb" if item == "mdb" else item for item in requested]  # the Access kind (its file is .mdb)
    formats = [item for item in requested if item in EXPORT_FORMATS]
    if "csv" not in formats:
        formats.insert(0, "csv")
    return formats


# (flags, settings) for every option, in help order.
_OPTIONS = [
    (("--ticket",), dict(dest="ticket_path", help="Signed demo batch permission file.")),
    (("-i", "--inputDir"), dict(dest="input_paths", nargs="*", default=["inputs"], help="Folder(s) of scanned sheets to read.")),
    (("-o", "--outputDir"), dict(dest="output_dir", default="outputs", help="Folder for the results.")),
    (("--template", "--template-main", "--templateMain"), dict(
        dest="template_path", default=None,
        help="The template folder, template.json or template.locked to read the sheets with "
             "(default: the built-in Olympiad, 50 questions template; with --contactInfoOnly, templates/main).")),
    (("-t", "--numThreads"), dict(dest="num_threads", type=int, default=4, help=f"Sheet-reading workers (default 4, 1 to {MAX_THREADS}).")),
    (("--formats",), dict(dest="formats", default="csv,xlsx", help="Result files: a comma list of csv, xlsx, accdb (the Access database, written as .mdb; mdb is the same).")),
    (("--skipExport",), dict(dest="skip_export", action="store_true", help="Write the run record only; the agent builds the result files later.")),
    (("--resultFiles",), dict(dest="result_files", default=None, choices=("shared",), help="shared: the result files go to the CSV, Excel and Access folders of the folder above --outputDir's parent (--outputDir is <output folder>/Batches/<batch>).")),
    (("--resourceConfig",), dict(dest="resource_config", default=None, help="Reading settings (config.json) used when the template folder has none.")),
    (("--generic",), dict(dest="generic", action="store_true", help="Accepted for compatibility; every template is read by the generic runner.")),
    (("--handwritingOnly",), dict(dest="handwriting_only", action="store_true", help="Read only the template's handwriting boxes (AI and offline).")),
    (("--hwEngine",), dict(dest="hw_engine", default="template", choices=("template", "local", "ai-unsure", "ai-batch", "ai-batch-checks"), help="With --handwritingOnly: template (each box's own reader, default), local (everything offline), the explicit Results-only ai-unsure pass, ai-batch (pack a Google batch into --aiBatchDir), or ai-batch-checks (pack only the correction windows: a run that read its boxes with AI while reading).")),
    (("--aiBatchDir",), dict(dest="ai_batch_dir", default=None, help="With --hwEngine ai-batch: the folder the batch's requests and manifest are written to.")),
    (("--hwStage",), dict(dest="hw_stage", default=None, help="Also leave how each sheet was straightened in this folder for the handwriting reader of the same run (--hwCropsFrom).")),
    (("--hwCropsFrom",), dict(dest="hw_crops_from", default=None, help="With --handwritingOnly: use the straightening the bubble reading of the same run left here (--hwStage).")),
    (("--hwRecord",), dict(dest="hw_record", default=None, help="With --handwritingOnly, reading a processed batch again: its run record (sheets.jsonl), whose straightening is reused for every unchanged scan.")),
    (("--infoThreads",), dict(dest="info_threads", type=int, default=8, help="AI requests at once (default 8, 1 to 268: about 7,000 requests a minute at the top; src/utils/ai_rate.py).")),
    (("--hwProcesses",), dict(dest="hw_processes", type=int, default=None, help="Offline handwriting reader processes (default: CPU count - 2, at most 12; 0 = in this process).")),
    (("--hwProcessesAfter",), dict(dest="hw_processes_after", type=int, default=None, help="With --hwCropsFrom: offline reader processes in all once the bubble reading is done.")),
    (("--hwProcessesFinal",), dict(dest="hw_processes_final", type=int, default=None, help="With --hwCropsFrom: offline reader processes in all once the bubble reading and --hwWaitFor are done (ADR-059).")),
    (("--hwWaitFor",), dict(dest="hw_wait_for", default=None, help="With --hwProcessesFinal: a file whose appearance says the JPG copies are done.")),
    (("--hwDevice",), dict(dest="hw_device", default=None, choices=("auto", "off"), help="Offline handwriting on the graphics card: auto (when it can read; ADR-059) or off.")),
    (("--contactInfoOnly",), dict(
        dest="contact_info_only", action="store_true",
        help="(olympiad template) Read only the contact band of each sheet with AI, without bubbles.")),
    (("--template-default", "--templateDefault"), dict(
        dest="template_path_default", default=str(Path("templates") / "default"),
        help="(olympiad template, with --contactInfoOnly) the no-marker fallback template.")),
    (("--skipAccessExport",), dict(dest="skip_access_export", action="store_true", help="Leave the Access database to the agent.")),
    (("--sheetList",), dict(dest="sheet_list", default=None, help="Read the sheets this list names (written by the agent when the run started) instead of listing -i again.")),
    (("--runId",), dict(dest="run_id", default=None, help="The run's id, kept in run.json (default: a new one).")),
    (("--finish",), dict(dest="finish", action="store_true", help="Write the result files of the processed batch in --outputDir (its record folder), in steps with progress (src/generic/finish.py).")),
    (("--handwritingFrom",), dict(dest="handwriting_from", default=None, help="With --finish: first keep what the run's handwriting reader read (its stage folder).")),
    (("--noFiles",), dict(dest="no_files", action="store_true", help="With --finish: keep the handwriting and count the sheets, but write no result file (they wait for AI's answers).")),
    (("--waitForFiles",), dict(dest="wait_for_files", type=float, default=0.0, help="With --finish: when another writer holds the batch's result files, wait up to this many seconds for it (the run's own finish); else exit 42 at once.")),
    (("-d", "--debug"), dict(dest="debug", action="store_false", help="Show full error tracebacks.")),
    # Older command lines: accepted, no longer used.
    (("-a", "--autoAlign"), dict(dest="autoAlign", action="store_true", help=argparse.SUPPRESS)),
    (("-l", "--setLayout"), dict(dest="setLayout", action="store_true", help=argparse.SUPPRESS)),
    (("--extractContactInfo",), dict(dest="extract_contact_info", action="store_true", help=argparse.SUPPRESS)),
    (("--template-name", "--templateName"), dict(dest="template_name", default="Main", help=argparse.SUPPRESS)),
]


def build_argument_parser():
    parser = argparse.ArgumentParser(prog="CRATOR", description="Read scanned answer sheets with a CRATOR template.")
    for flags, settings in _OPTIONS:
        if settings.get("dest") == "template_path_default":
            settings = {**settings, "default": str(runtime_template(Path("templates/default")))}
        parser.add_argument(*flags, required=False, **settings)
    return parser


def parse_args(argv=None):
    parser = build_argument_parser()
    namespace, leftovers = parser.parse_known_args(argv)
    if leftovers:
        _logger().warning(f"Unknown options: {' '.join(leftovers)}")
        parser.print_help()
        sys.exit(11)
    args = vars(namespace)
    args["num_threads"] = normalize_num_threads(args.get("num_threads", 4))
    args["info_threads"] = normalize_info_threads(args.get("info_threads", 8))
    args["formats"] = normalize_formats(args.get("formats"))
    return args


LICENCE_REFUSED_EXIT = 23


FINISH_FAILED_EXIT = 41
FINISH_BUSY_EXIT = 42  # another writer holds the batch's result files (finish.files_lock): nothing was touched


def finish_for_args(args):
    """``--finish``: write the result files of a processed batch (its record folder is ``--outputDir``) in steps with
    progress (src/generic/finish.py, ADR-056). No sheet is read, so no scan licence is needed; the licence is still
    loaded (locally, as the agent has it) for a protected template's key and the demo's mark on the files. Exit 41
    when a step failed; the step and the reason are in the batch's .crator/finish.json."""
    if args.get("debug", True):
        sys.tracebacklimit = 0
    from src.build_info import licensing_enforced

    if licensing_enforced():
        from src.licensing.runtime import process_manager

        process_manager()  # local only, never the network
    from src.generic.finish import FilesBusy, failure_words, run_finish
    from src.generic.runner import emit

    formats = list(args.get("formats") or ["csv", "xlsx"])
    if args.get("skip_access_export") and "accdb" in formats:
        formats.remove("accdb")
    try:
        run_finish(Path(args["output_dir"]), formats, progress=emit,
                   handwriting_from=Path(args["handwriting_from"]) if args.get("handwriting_from") else None,
                   files=not args.get("no_files"), keep_locked=True, run_id=args.get("run_id"),
                   wait=float(args.get("wait_for_files") or 0.0))
    except FilesBusy as busy:
        print("CRATOR: " + str(busy), file=sys.stderr)
        raise SystemExit(FINISH_BUSY_EXIT) from None
    except Exception as error:
        print("CRATOR: The result files could not be written: " + failure_words(error), file=sys.stderr)
        raise SystemExit(FINISH_FAILED_EXIT) from None
    # With --noFiles the files wait for AI's answers (the Google batch writes them): never "written" here (ADR-067).
    emit("CRATOR_STAGE status=complete message=" + ("Checked; the result files are written when AI's answers are in"
                                                    if args.get("no_files") else "Result files written"))


def entry_point_for_args(args):
    from src.build_info import licensing_enforced

    if args.get("finish"):
        return finish_for_args(args)
    if licensing_enforced():
        from src.licensing.manager import LicenceManager
        from src.licensing.messages import message

        manager = LicenceManager()
        manager.load_local()  # Local only, before any sheet or template is read.
        allowed, reason = manager.can_scan()
        if allowed and args.get("contact_info_only") and manager.status()["type"] != "paid":
            allowed, reason = False, "not_allowed"
        if not allowed and manager.status()["type"] == "demo" and args.get("handwriting_only") and reason in ("demo_ended", "expired"):
            allowed = True
        if not allowed:
            # A reserved batch may use the final scans; the ticket itself is
            # checked below. Reading existing handwriting needs no new scans.
            if manager.status()["type"] == "demo" and reason == "demo_used_up":
                allowed = True
        if not allowed:
            print("CRATOR: " + message(reason or "unlicensed", manager.status().get("updatesUntil")), file=sys.stderr)
            raise SystemExit(LICENCE_REFUSED_EXIT)
    try:
        _run_for_args(args)
    except Exception as error:
        from src.engine.template_documents import TemplateLocked
        from src.licensing.demo import DemoRunError

        if isinstance(error, (TemplateLocked, DemoRunError)):
            print("CRATOR: " + str(error), file=sys.stderr)
            raise SystemExit(error.exit_code if isinstance(error, DemoRunError) else 28) from None
        raise
    finally:
        if args.get("hw_stage") and not args.get("handwriting_only"):
            # However the bubble reading ended, the handwriting reader of the
            # same run stops waiting for boxes (src/generic/handwriting.py).
            from src.generic.handwriting import mark_stage_done

            mark_stage_done(Path(args["hw_stage"]))


def _run_for_args(args):
    if args.get("debug", True):
        sys.tracebacklimit = 0  # errors as one line unless --debug
    if args.get("setLayout"):
        _logger().error("Layout checks moved to Templates > Test on sample sheets in the CRATOR app.")
        sys.exit(2)
    template = Path(args["template_path"]) if args.get("template_path") else None
    for root in args["input_paths"]:
        if args.get("handwriting_only"):
            from src.generic.handwriting import run_handwriting_extraction

            run_handwriting_extraction(
                input_dir=Path(root),
                output_dir=Path(args["output_dir"]),
                template_path=template or runtime_template(DEFAULT_TEMPLATE),
                info_threads=normalize_info_threads(args.get("info_threads", 8)),
                resource_config=Path(args["resource_config"]) if args.get("resource_config") else None,
                local_processes=max(0, min(16, int(args["hw_processes"]))) if args.get("hw_processes") is not None else None,
                engine=args.get("hw_engine") or "template",
                crops_from=Path(args["hw_crops_from"]) if args.get("hw_crops_from") else None,
                record_path=Path(args["hw_record"]) if args.get("hw_record") else None,
                ticket_path=Path(args["ticket_path"]) if args.get("ticket_path") else None,
                local_processes_after=max(0, min(16, int(args["hw_processes_after"]))) if args.get("hw_processes_after") is not None else None,
                local_processes_final=max(0, min(16, int(args["hw_processes_final"]))) if args.get("hw_processes_final") is not None else None,
                wait_for=Path(args["hw_wait_for"]) if args.get("hw_wait_for") else None,
                device=args.get("hw_device"),
                batch_dir=Path(args["ai_batch_dir"]) if args.get("ai_batch_dir") else None,
                **({"sheet_list": Path(args["sheet_list"])} if args.get("sheet_list") else {}),
            )
        elif args.get("contact_info_only"):
            from src.standalone_contact import run_standalone_contact_extraction

            run_standalone_contact_extraction(
                input_dir=Path(root),
                output_dir=Path(args["output_dir"]),
                main_template_path=template or runtime_template(CONTACT_TEMPLATE),
                default_template_path=Path(args["template_path_default"]),
                info_threads=normalize_info_threads(args.get("info_threads", 8)),
                skip_access_export=bool(args.get("skip_access_export")),
            )
        else:
            from src.generic.runner import run_generic

            formats = list(args.get("formats") or ["csv", "xlsx"])
            if args.get("skip_access_export") and "accdb" in formats:
                formats.remove("accdb")
            run_generic(
                Path(root),
                Path(args["output_dir"]),
                template or runtime_template(DEFAULT_TEMPLATE),
                num_threads=normalize_num_threads(args.get("num_threads", 4)),
                resource_config=Path(args["resource_config"]) if args.get("resource_config") else None,
                export_formats=formats,
                skip_export=bool(args.get("skip_export")),
                hw_stage=Path(args["hw_stage"]) if args.get("hw_stage") else None,
                ticket_path=Path(args["ticket_path"]) if args.get("ticket_path") else None,
                result_files=args.get("result_files"),
                sheet_list=Path(args["sheet_list"]) if args.get("sheet_list") else None,
                run_id=args.get("run_id"),
            )


def main():
    runner_preflight()
    from src.utils.power import keep_full_speed

    keep_full_speed()  # a batch the user waits for is not background work (src/utils/power.py)
    from src.generic.patient_io import set_background_process

    set_background_process()  # a worker's reads wait for a file held a moment (about 10 s) rather than fail its step
    if len(sys.argv) >= 2 and sys.argv[1] == "--self-test":
        # Release smoke test: everything a frozen build can be missing (src/utils/self_test.py)
        from src.utils.self_test import main as self_test

        sys.exit(self_test("runner", sys.argv[2:]))
    if len(sys.argv) >= 2 and sys.argv[1] == "--hwCheck":
        # Settings' graphics card check (src/generic/hw_check.py, ADR-059 item 36): generated test sheets, no scan.
        from src.generic.hw_check import check_main

        sys.exit(check_main(sys.argv[2:]))
    entry_point_for_args(parse_args())


if __name__ == "__main__":
    # Dispatch spawned children before parent preflight or command-line parsing.
    import multiprocessing

    multiprocessing.freeze_support()
    main()
