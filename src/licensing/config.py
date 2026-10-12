"""Production endpoints (owner's domain eleway.in, chosen 12 October 2026). Never change API_BASE after a release:
installed copies keep using the address they were built with."""

import os
import sys

from src.runtime_paths import is_packaged

API_BASE = "https://crator-api.eleway.in"
SITE_BASE = "https://crator.eleway.in"


def api_base():
    # Development and test runs never fall back to the production licence server: only CRATOR_LICENCE_API, or none.
    return API_BASE if is_packaged() else (os.environ.get("CRATOR_LICENCE_API") or None)


def site_base():
    # Same rule as api_base: development and test runs use only CRATOR_SITE, never the production website.
    return SITE_BASE if is_packaged() else (os.environ.get("CRATOR_SITE") or None)
