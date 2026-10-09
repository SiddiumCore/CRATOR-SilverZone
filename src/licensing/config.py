"""Release endpoints are filled only after the owner's domain is ready."""

import os
import sys

from src.runtime_paths import is_packaged

API_BASE = None
SITE_BASE = None


def api_base():
    return API_BASE if is_packaged() else os.environ.get("CRATOR_LICENCE_API", API_BASE)


def site_base():
    return SITE_BASE if is_packaged() else os.environ.get("CRATOR_SITE", SITE_BASE)
