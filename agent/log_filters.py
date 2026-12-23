"""What CRATOR.log leaves out (ADR-056).

The screens ask the agent how a run is going several times a second (the Process screen's status every 0.7 s, /health
every 3 s, the JPG copies every second). Each answer was a line of CRATOR.log, which keeps 3 files of 1 MB: about two to
three hours of a run, so the start of a long run was gone by the time anyone looked. Those answers are no longer
written when they went well; every other request, every error and every answer that failed still is.
"""

from __future__ import annotations

import logging
import re

POLLING = re.compile(
    r"^/(health"
    r"|session/[^/]+/status"
    r"|session/[^/]+/compress/status"
    r"|api/jobs/[^/]+"
    r"|api/runs/handwriting/job"
    r"|api/batches/(?:count|form)"
    r"|sessions/active)$"
)


class QuietPolling(logging.Filter):
    """Drops uvicorn's access line of a successful GET that only asks how something is going."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.name != "uvicorn.access":
            return True
        args = record.args
        if not isinstance(args, tuple) or len(args) < 5:
            return True
        _client, method, path, _version, status = args[:5]
        try:
            ok = int(status) < 400
        except (TypeError, ValueError):
            return True
        return not (method == "GET" and ok and POLLING.match(str(path).split("?", 1)[0]))
