"""Build metadata; release tooling replaces the source defaults."""

import os
import sys

from src.runtime_paths import is_packaged

LICENSING = "off"
CHANNEL = "dev"
BUILD_ID = "source"
RELEASE_DATE = None
ENTITLEMENT = "free"
MODEL_KEY = None
TEST_RELEASES_BASE = None


def licensing_enforced() -> bool:
    return LICENSING == "enforce" or (
        not is_packaged() and os.environ.get("CRATOR_LICENSING") == "enforce"
    )
