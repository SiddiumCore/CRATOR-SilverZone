"""Updates coverage does not invalidate an otherwise valid licence."""

from datetime import datetime, timezone

from src import build_info
from .releases import release_day_end


def covered_until_text(updates_until: int | None) -> str | None:
    """The last covered release day as people write it ("8 October 2027"); None without paid updates."""
    if type(updates_until) is not int:
        return None
    # A partial UTC day does not cover that day's release (coverage requires 23:59:59).
    last_day = ((updates_until + 1) // 86400 - 1) * 86400
    day = datetime.fromtimestamp(last_day, timezone.utc)
    return f"{day.day} {day:%B %Y}"


def paid_release_covered(date: str, updates_until: int | None) -> bool:
    return type(updates_until) is int and updates_until >= release_day_end(date)


def installed_update_reason(lease: dict, *, release_date=None, entitlement=None) -> str | None:
    date = build_info.RELEASE_DATE if release_date is None else release_date
    kind = build_info.ENTITLEMENT if entitlement is None else entitlement
    if date and kind == "paid" and lease["type"] == "paid":
        if not paid_release_covered(date, lease.get("updatesUntil")):
            return "update_not_covered"
    return None
