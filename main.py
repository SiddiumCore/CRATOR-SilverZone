"""

 CRATOR

 Author: Udayraj Deshmukh
 Github: https://github.com/Udayraj123

"""

import argparse
import os
import sys
from pathlib import Path

from src.entry import entry_point
from src.logger import logger
from src.standalone_contact import run_standalone_contact_extraction


MIN_THREADS = 1
MAX_THREADS = max(1, os.cpu_count() or 1)


def normalize_num_threads(value):
    try:
        num_threads = int(value)
    except (TypeError, ValueError):
        logger.warning(f"Invalid --numThreads value '{value}', using 4")
        return 4

    if num_threads < MIN_THREADS:
        logger.warning(f"--numThreads must be at least {MIN_THREADS}; using {MIN_THREADS}")
        return MIN_THREADS
    if num_threads > MAX_THREADS:
        logger.warning(f"--numThreads must be at most {MAX_THREADS}; using {MAX_THREADS}")
        return MAX_THREADS
    return num_threads


def normalize_info_threads(value):
    try:
        return max(1, min(16, int(value)))
    except (TypeError, ValueError):
        logger.warning(f"Invalid --infoThreads value '{value}', using 8")
        return 8


def parse_args():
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
        help=f"Number of OMR threads (default: 4, range: 1-{MAX_THREADS})",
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
        help="Extract contact information only; skip OMR bubble recognition.",
    )

    argparser.add_argument(
        "--infoThreads",
        required=False,
        type=int,
        default=8,
        dest="info_threads",
        help="Independent Gemini request concurrency (default: 8, range: 1-16).",
    )

    argparser.add_argument(
        "--skipAccessExport",
        required=False,
        dest="skip_access_export",
        action="store_true",
        help="Defer Access creation to the coordinating CRATOR agent.",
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
        help="Path to the default/no-marker template JSON.",
    )

    argparser.add_argument(
        "--template-name",
        "--templateName",
        required=False,
        dest="template_name",
        default="Main",
        help="Name written to the Template Used column in single-template mode.",
    )

    (
        args,
        unknown,
    ) = argparser.parse_known_args()

    args = vars(args)

    if len(unknown) > 0:
        logger.warning(f"\nError: Unknown arguments: {unknown}", unknown)
        argparser.print_help()
        sys.exit(11)
    args["num_threads"] = normalize_num_threads(args.get("num_threads", 4))
    args["info_threads"] = normalize_info_threads(args.get("info_threads", 8))
    return args


def entry_point_for_args(args):
    if args["debug"] is True:
        # Disable tracebacks
        sys.tracebacklimit = 0
    for root in args["input_paths"]:
        if args.get("contact_info_only"):
            run_standalone_contact_extraction(
                input_dir=Path(root),
                output_dir=Path(args["output_dir"]),
                main_template_path=Path(args["template_path"]),
                default_template_path=Path(args["template_path_default"]),
                info_threads=normalize_info_threads(args.get("info_threads", 8)),
                skip_access_export=bool(args.get("skip_access_export")),
            )
        else:
            entry_point(
                Path(root),
                args,
                num_threads=normalize_num_threads(args.get("num_threads", 4)),
            )


if __name__ == "__main__":
    args = parse_args()
    entry_point_for_args(args)
