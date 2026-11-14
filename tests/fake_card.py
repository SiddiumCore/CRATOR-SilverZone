"""A stand-in for the card process (src/generic/hw_card.card_main) for tests: the real recogniser on the processor,
with knobs that make it misbehave the ways a graphics card can. Importable in a spawned process (the tests folder is
on sys.path), so it can also run as a real child process that a test kills.

setup keys (besides hw_card's "cols"): noise (added to every probability, a stand-in for the card's own rounding),
die_after / hang_after / slow_after (batches answered before it exits, stops answering, or becomes 50x slower),
error_after (sends an error), busy (refuses at start), wrong_provider (reports the processor instead of the card),
audit_noise (noise only in what the audit sees: a card whose results drift), record (a list proxy; see ThreadLink),
output / output_why (what the card says it reads at start: "columns" or "full"), full_at (the self-check moves it to
the full output at that batch), sleep (seconds each batch takes: a card that is the limit).
"""

from __future__ import annotations

import multiprocessing
import os
import threading
import time

import numpy as np


def fake_card(conn, setup):
    try:
        if setup.get("busy"):
            conn.send(("busy", "the graphics card is in use by another reading"))
            return
        if setup.get("wrong_provider"):
            conn.send(("error", "the graphics card could not be used"))
            return
        from src.generic.hw_card import _session, build_batch
        from src.generic.handwriting_local import model_source

        session = _session(model_source(), ["CPUExecutionProvider"])
        name = session.get_inputs()[0].name
        cols = np.asarray(setup["cols"], np.int64)
        rng = np.random.default_rng(int(setup.get("seed", 0)))
        if setup.get("output"):
            conn.send(("ready", "DmlExecutionProvider", setup["output"], setup.get("output_why", "")))
        else:
            conn.send(("ready", "DmlExecutionProvider"))
        answered = 0
        while True:
            message = conn.recv()
            if message[0] == "stop":
                return
            _kind, bid, packed, widths, rows, audit = message
            if setup.get("die_after") is not None and answered >= setup["die_after"]:
                os._exit(3) if setup.get("process") else conn.close()
                return
            if setup.get("hang_after") is not None and answered >= setup["hang_after"]:
                time.sleep(3600)
            if setup.get("error_after") is not None and answered >= setup["error_after"]:
                conn.send(("error", "DirectML device removed"))
                return
            if setup.get("full_at") is not None and answered == setup["full_at"]:
                conn.send(("output", "full", "the graphics card's column output was not its full output's columns"))
            if setup.get("sleep"):
                time.sleep(float(setup["sleep"]))
            if setup.get("max_seen") is not None:
                setup["max_seen"].append(rows)
            x = build_batch(packed, widths, rows)
            start = time.perf_counter()
            probs = session.run(None, {name: x})[0][: len(widths)][:, :, cols]
            seconds = time.perf_counter() - start
            if setup.get("slow_after") is not None and answered >= setup["slow_after"]:
                # A card spilling into system memory: 50 times slower. The time is reported, a little of it slept
                # (the processor's own batches are too slow to sleep 50 times their time in a test).
                time.sleep(min(seconds * 50, 0.05))
                seconds *= 51
            out = probs.copy()
            if setup.get("noise"):
                out = out + rng.uniform(-setup["noise"], setup["noise"], out.shape).astype(np.float32)
            ref = probs.copy() if audit else None
            if ref is not None and setup.get("audit_noise"):
                out = out + np.float32(setup["audit_noise"])
            conn.send(("done", bid, out, seconds, ref))
            answered += 1
    except (EOFError, BrokenPipeError, OSError):
        return


class ThreadLink:
    """hw_card.ProcessLink's interface with the fake card in a thread of this process (fast tests)."""

    def __init__(self, setup, target=fake_card):
        self._conn, child = multiprocessing.Pipe(duplex=True)
        self._child = child
        self._thread = threading.Thread(target=target, args=(child, setup), daemon=True)
        self._thread.start()
        self._killed = False
        self.pid = None

    def send(self, message):
        if self._killed:
            raise BrokenPipeError("killed")
        self._conn.send(message)

    def poll(self, timeout):
        if self._killed:
            raise EOFError
        return self._conn.poll(timeout)

    def recv(self):
        return self._conn.recv()

    def alive(self):
        return self._thread.is_alive() and not self._killed

    def kill(self):
        self._killed = True
        for end in (self._conn, self._child):
            try:
                end.close()
            except Exception:
                pass

    def stop(self):
        try:
            self._conn.send(("stop",))
        except Exception:
            pass
        self._thread.join(timeout=5)
        self.kill()
