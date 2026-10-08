"""Test-only source runner bootstrap: each interpreter registers the fake codec.

Production codec startup belongs to the licensing client. No runtime environment
variable or command-line switch can load this test codec in the application.
"""

import multiprocessing
import sys

from src.engine.template_documents import register_codec
from tests.test_template_documents import XorCodec


if __name__ == "__main__":
    multiprocessing.freeze_support()
    register_codec(XorCodec(protect=sys.argv[1] == "locked"))
    from main import entry_point_for_args, parse_args

    entry_point_for_args(parse_args(sys.argv[2:]))
