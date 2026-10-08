"""A local clock can advance expiry, but cannot move it behind signed time."""

DAY = 86400


def observe_signed_time(state: dict, payload: dict) -> None:
    """Call only after verifying a lease, ticket or seal's signature and identity."""
    state["lastSeen"] = payload["serverTime"]


def effective_now(pc_clock: int, last_seen: int, issued: int) -> tuple[int, str | None]:
    reason = "clock_behind" if pc_clock < last_seen - DAY else None
    return max(pc_clock, last_seen, issued), reason
