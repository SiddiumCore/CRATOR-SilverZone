"""

 CRATOR

"""

import argparse
import json
import os
import sys
from pathlib import Path

# Heavy modules (OpenCV, pandas, the OMR engine) are imported inside the
# functions below. Worker processes spawned by the generic runner re-import
# this module, so keeping its top level light makes each worker start fast.

MIN_THREADS = 1
MAX_THREADS = max(1, os.cpu_count() or 1)
EXPORT_FORMATS = ("csv", "xlsx", "accdb")


def _logger():
    from src.logger import logger

    return logger


def normalize_num_threads(value):
    try:
        num_threads = int(value)
    except (TypeError, ValueError):
        _logger().warning(f"Invalid --numThreads value '{value}', using 4")
        return 4

    if num_threads < MIN_THREADS:
        _logger().warning(f"--numThreads must be at least {MIN_THREADS}; using {MIN_THREADS}")
        return MIN_THREADS
    if num_threads > MAX_THREADS:
        _logger().warning(f"--numThreads must be at most {MAX_THREADS}; using {MAX_THREADS}")
        return MAX_THREADS
    return num_threads


def normalize_info_threads(value):
    from src.utils.ai_rate import AI_DEFAULT_AT_ONCE, clamp_at_once

    try:
        int(value)
    except (TypeError, ValueError):
        _logger().warning(f"Invalid --infoThreads value '{value}', using {AI_DEFAULT_AT_ONCE}")
    return clamp_at_once(value)


def normalize_formats(value):
    requested = [item.strip().lower() for item in str(value or "csv,xlsx").split(",") if item.strip()]
    formats = [item for item in requested if item in EXPORT_FORMATS]
    if "csv" not in formats:
        formats.insert(0, "csv")
    return formats


def build_argument_parser():
    # construct the argument parse and parse the arguments
    argparser = argparse.ArgumentParser()

    argparser.add_argument(
        "-i",
        "--inputDir",
        default=["inputs"],
        # https://docs.python.org/3/library/argparse.html#nargs
        nargs="*",
        required=False,
        type=str,
        dest="input_paths",
        help="Specify an input directory.",
    )

    argparser.add_argument(
        "-d",
        "--debug",
        required=False,
        dest="debug",
        action="store_false",
        help="Enables debugging mode for showing detailed errors",
    )

    argparser.add_argument(
        "-o",
        "--outputDir",
        default="outputs",
        required=False,
        dest="output_dir",
        help="Specify an output directory.",
    )

    argparser.add_argument(
        "-a",
        "--autoAlign",
        required=False,
        dest="autoAlign",
        action="store_true",
        help="(experimental) Enables automatic template alignment - \
        use if the scans show slight misalignments.",
    )

    argparser.add_argument(
        "-l",
        "--setLayout",
        required=False,
        dest="setLayout",
        action="store_true",
        help="Set up OMR template layout - modify your json file and \
        run again until the template is set.",
    )

    argparser.add_argument(
        "-t",
        "--numThreads",
        required=False,
        type=int,
        default=4,
        dest="num_threads",
        help=f"Number of OMR workers (default: 4, range: 1-{MAX_THREADS})",
    )

    argparser.add_argument(
        "--extractContactInfo",
        required=False,
        dest="extract_contact_info",
        action="store_true",
        help="Extract contact information from the configured sheet crop with Gemini.",
    )

    argparser.add_argument(
        "--contactInfoOnly",
        required=False,
        dest="contact_info_only",
        action="store_true",
        help="(legacy) Extract the Silverzone contact band only; skip OMR.",
    )

    argparser.add_argument(
        "--handwritingOnly",
        required=False,
        dest="handwriting_only",
        action="store_true",
        help="Read the template's handwriting zones (AI and offline) only; skip bubble reading.",
    )

    argparser.add_argument(
        "--hwEngine",
        required=False,
        dest="hw_engine",
        default="template",
        choices=("template", "local"),
        help="--handwritingOnly: which reader reads the zones: template (each zone's own engine, default) "
        "or local (offline: every zone it can read; no AI).",
    )

    argparser.add_argument(
        "--hwStage",
        required=False,
        dest="hw_stage",
        default=None,
        help="Generic run: also leave how each sheet was straightened in this folder for the handwriting "
        "reader of the same run (--hwCropsFrom), so it does not straighten the sheets again.",
    )

    argparser.add_argument(
        "--hwCropsFrom",
        required=False,
        dest="hw_crops_from",
        default=None,
        help="--handwritingOnly: use how the bubble reading of the same run straightened each sheet "
        "(--hwStage); sheets without that are straightened as usual.",
    )

    argparser.add_argument(
        "--hwRecord",
        required=False,
        dest="hw_record",
        default=None,
        help="--handwritingOnly, reading a processed batch again: its run record (sheets.jsonl); the "
        "straightening saved there is reused for every scan unchanged since.",
    )

    argparser.add_argument(
        "--infoThreads",
        required=False,
        type=int,
        default=8,
        dest="info_threads",
        help="AI requests at once (default: 8, range: 1-268, about 7,000 requests a minute at the top; src/utils/ai_rate.py).",
    )

    argparser.add_argument(
        "--hwProcesses",
        required=False,
        type=int,
        default=None,
        dest="hw_processes",
        help="Offline handwriting reader processes (default: CPU count - 2, max 12; 0 = in-process).",
    )

    argparser.add_argument(
        "--skipAccessExport",
        required=False,
        dest="skip_access_export",
        action="store_true",
        help="Defer Access creation to the coordinating CRATOR agent.",
    )

    argparser.add_argument(
        "--generic",
        required=False,
        dest="generic",
        action="store_true",
        help="Use the generic-template runner (automatic for CRATOR templates).",
    )

    argparser.add_argument(
        "--formats",
        required=False,
        dest="formats",
        default="csv,xlsx",
        help="Generic runner output formats: comma list of csv, xlsx, accdb.",
    )

    argparser.add_argument(
        "--skipExport",
        required=False,
        dest="skip_export",
        action="store_true",
        help="Generic runner: write the run record only; the agent builds files later.",
    )

    argparser.add_argument(
        "--resourceConfig",
        required=False,
        dest="resource_config",
        default=None,
        help="Tuning config used when the template folder has no config.json.",
    )

    argparser.add_argument(
        "--template",
        "--template-main",
        "--templateMain",
        required=False,
        dest="template_path",
        default=str(Path("templates") / "main" / "template.json"),
        help="Path to the primary CRATOR template JSON.",
    )

    argparser.add_argument(
        "--template-default",
        "--templateDefault",
        required=False,
        dest="template_path_default",
        default=str(Path("templates") / "default" / "template.json"),
        help="Path to the default/no-marker template JSON (legacy runs only).",
    )

    argparser.add_argument(
        "--template-name",
        "--templateName",
        required=False,
        dest="template_name",
        default="Main",
        help="Name written to the Template Used column in legacy single-template mode.",
    )
    return argparser


def parse_args(argv=None):
    argparser = build_argument_parser()
    (
        args,
        unknown,
    ) = argparser.parse_known_args(argv)

    args = vars(args)

    if len(unknown) > 0:
        _logger().warning(f"\nError: Unknown arguments: {unknown}", unknown)
        argparser.print_help()
        sys.exit(11)
    args["num_threads"] = normalize_num_threads(args.get("num_threads", 4))
    args["info_threads"] = normalize_info_threads(args.get("info_threads", 8))
    args["formats"] = normalize_formats(args.get("formats"))
    return args


def template_is_generic(template_path):
    if not template_path:
        return False
    try:
        with open(template_path, "r", encoding="utf-8") as handle:
            return "crator" in json.load(handle)
    except (OSError, ValueError, TypeError):
        return False


def entry_point_for_args(args):
    try:
        _run_for_args(args)
    finally:
        if args.get("hw_stage") and not args.get("handwriting_only"):
            # However the bubble reading ended, the handwriting reader of the
            # same run stops waiting for boxes (src/generic/handwriting.py).
            from src.generic.handwriting import mark_stage_done

            mark_stage_done(Path(args["hw_stage"]))


def _run_for_args(args):
    if args["debug"] is True:
        # Disable tracebacks
        sys.tracebacklimit = 0
    # Legacy callers (and the OMRChecker test-suite) omit template_path and let
    # the engine find template.json in the input tree.
    use_generic = (args.get("generic") or template_is_generic(args.get("template_path"))) and not args.get("setLayout")
    for root in args["input_paths"]:
        if args.get("handwriting_only"):
            from src.generic.handwriting import run_handwriting_extraction

            run_handwriting_extraction(
                input_dir=Path(root),
                output_dir=Path(args["output_dir"]),
                template_path=Path(args["template_path"]),
                info_threads=normalize_info_threads(args.get("info_threads", 8)),
                resource_config=Path(args["resource_config"]) if args.get("resource_config") else None,
                local_processes=max(0, min(16, int(args["hw_processes"]))) if args.get("hw_processes") is not None else None,
                engine=args.get("hw_engine") or "template",
                crops_from=Path(args["hw_crops_from"]) if args.get("hw_crops_from") else None,
                record_path=Path(args["hw_record"]) if args.get("hw_record") else None,
            )
        elif args.get("contact_info_only"):
            from src.standalone_contact import run_standalone_contact_extraction

            run_standalone_contact_extraction(
                input_dir=Path(root),
                output_dir=Path(args["output_dir"]),
                main_template_path=Path(args["template_path"]),
                default_template_path=Path(args["template_path_default"]),
                info_threads=normalize_info_threads(args.get("info_threads", 8)),
                skip_access_export=bool(args.get("skip_access_export")),
            )
        elif use_generic:
            from src.generic.runner import run_generic

            formats = list(args.get("formats") or ["csv", "xlsx"])
            if args.get("skip_access_export") and "accdb" in formats:
                formats.remove("accdb")
            run_generic(
                Path(root),
                Path(args["output_dir"]),
                Path(args["template_path"]),
                num_threads=normalize_num_threads(args.get("num_threads", 4)),
                resource_config=Path(args["resource_config"]) if args.get("resource_config") else None,
                export_formats=formats,
                skip_export=bool(args.get("skip_export")),
                hw_stage=Path(args["hw_stage"]) if args.get("hw_stage") else None,
            )
        else:
            if args.get("hw_stage"):  # only the generic runner cuts boxes: the handwriting reader must not wait
                from src.generic.handwriting import mark_stage_done

                mark_stage_done(Path(args["hw_stage"]))
            from src.entry import entry_point

            entry_point(
                Path(root),
                args,
                num_threads=normalize_num_threads(args.get("num_threads", 4)),
            )


if __name__ == "__main__":
    # Must run before anything else so packaged (frozen) worker processes
    # started by the generic runner's process pool dispatch correctly.
    import multiprocessing

    multiprocessing.freeze_support()
    from src.utils.power import keep_full_speed

    keep_full_speed()  # a batch the user waits for is not background work (src/utils/power.py)
    if len(sys.argv) >= 2 and sys.argv[1] == "--self-test":
        # Release smoke test: everything a frozen build can be missing (src/utils/self_test.py)
        from src.utils.self_test import main as self_test

        sys.exit(self_test("runner", sys.argv[2:]))
    args = parse_args()
    entry_point_for_args(args)
