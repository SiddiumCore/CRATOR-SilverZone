"""Build metadata; release tooling replaces the source defaults."""

import os
import sys

LICENSING = "off"
CHANNEL = "dev"
BUILD_ID = "source"
RELEASE_DATE = None
ENTITLEMENT = "free"


def licensing_enforced() -> bool:
    return LICENSING == "enforce" or (
        not getattr(sys, "frozen", False) and os.environ.get("CRATOR_LICENSING") == "enforce"
    )
