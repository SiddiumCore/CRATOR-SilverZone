"""Release endpoints are filled only after the owner's domain is ready."""

import os
import sys

API_BASE = None
SITE_BASE = None


def api_base():
    return API_BASE if getattr(sys, "frozen", False) else os.environ.get("CRATOR_LICENCE_API", API_BASE)


def site_base():
    return SITE_BASE if getattr(sys, "frozen", False) else os.environ.get("CRATOR_SITE", SITE_BASE)
