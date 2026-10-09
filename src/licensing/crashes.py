"""Preserve existing exception hooks; record only exception and code metadata."""

import sys
import threading
from types import SimpleNamespace


def install(recorder):
    previous_sys, previous_thread = sys.excepthook, threading.excepthook

    def record(error, trace):
        if trace:
            while trace.tb_next:
                trace = trace.tb_next
            frame = trace.tb_frame
            location = SimpleNamespace(__module__=frame.f_globals.get("__name__", "unknown"),
                                       __qualname__=getattr(frame.f_code, "co_qualname", frame.f_code.co_name))
            recorder.fault(error, location, crash=True)

    def system(kind, error, trace):
        try:
            record(error, trace)
        except Exception:
            pass
        finally:
            previous_sys(kind, error, trace)

    def thread(args):
        try:
            record(args.exc_value, args.exc_traceback)
        except Exception:
            pass
        finally:
            previous_thread(args)

    sys.excepthook, threading.excepthook = system, thread

    def restore():
        if sys.excepthook is system:
            sys.excepthook = previous_sys
        if threading.excepthook is thread:
            threading.excepthook = previous_thread
    return restore
