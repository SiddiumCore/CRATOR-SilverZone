"""A stand-in for the card process (src/generic/hw_card.card_main) for tests: the real recogniser on the processor,
with knobs that make it misbehave the ways a graphics card can. Importable in a spawned process (the tests folder is
on sys.path), so it can also run as a real child process that a test kills. Like the real card process it is never
told which batches the processor checks.

setup keys (besides hw_card's "cols"):
  noise (every probability off by up to this fraction, the distribution summing to 1 again: a card's own rounding),
  seed; bad_after / bad_noise (from that batch on, off by up to bad_noise the same way: a card going wrong; with
  bad_seen_only, only on batch shapes it has answered before: wrong after its shapes were checked); bad_shift (with
  bad_after: instead of the noise, every frame of every line moves exactly this much probability from its best class
  to its second: a card off by a known amount, still summing to 1);
  nan_at (that batch, and with nan_every every batch from it, has NaN frames in its first line), inf_at, zeros_at (all
  probabilities and their sums 0), shape_at (one frame short), dtype_at (float64), mass_at (sums of 0.5), id_at (answers
  with another batch's id), garbage_at (an answer that is not a tuple);
  die_after / hang_after / error_after (batches answered before it exits, stops answering, or sends an error);
  slow_after (from then on reports 51 times its time), slow_width (with slow_after: only batches at least this wide);
  sleep (seconds each batch takes: a card that is the limit); busy, wrong_provider (refuses at start);
  output / output_why (what the card says it reads at start), full_at (the self-check moves it to the full output);
  max_seen (a list: each batch's rows), record (a list proxy; see ThreadLink).
"""

from __future__ import annotations

import multiprocessing
import os
import threading
import time

import numpy as np


def _at(setup, key, answered):
    at = setup.get(key)
    if at is None:
        return False
    return answered == at or (setup.get(key.replace("_at", "_every")) and answered >= at)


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
            conn.send(("ready", "DmlExecutionProvider", "columns", ""))
        answered = 0
        while True:
            message = conn.recv()
            if message[0] == "stop":
                return
            _kind, bid, packed, widths, rows = message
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
            whole = session.run(None, {name: x})[0][: len(widths)]
            seconds = time.perf_counter() - start
            probs = np.ascontiguousarray(whole[:, :, cols])
            mass = np.ascontiguousarray(whole.sum(axis=2, dtype=np.float32))
            if setup.get("slow_after") is not None and answered >= setup["slow_after"] and packed.shape[2] >= setup.get("slow_width", 0):
                # A card spilling into system memory: 51 times slower. The time is reported, a little of it slept
                # (the processor's own batches are too slow to sleep 51 times their time in a test).
                time.sleep(min(seconds * 50, 0.05))
                seconds = max(seconds * 51, 0.6)
            out = probs.copy()
            noise = float(setup.get("noise") or 0.0)
            shape = (rows, packed.shape[2])
            seen = shape in setup.setdefault("_seen", set())
            setup["_seen"].add(shape)
            shift = 0.0
            if setup.get("bad_after") is not None and answered >= setup["bad_after"] and (seen or not setup.get("bad_seen_only")):
                if setup.get("bad_shift"):
                    shift = float(setup["bad_shift"])
                else:
                    noise = float(setup.get("bad_noise", 0.3))
            if shift:
                order = np.argsort(out, axis=2)
                best, second = order[:, :, -1:], order[:, :, -2:-1]
                moved = np.minimum(np.take_along_axis(out, best, axis=2), np.float32(shift))
                np.put_along_axis(out, best, np.take_along_axis(out, best, axis=2) - moved, axis=2)
                np.put_along_axis(out, second, np.take_along_axis(out, second, axis=2) + moved, axis=2)
            if noise:
                # Still a softmax (as a card's own arithmetic gives): every probability shifted, none below 0, the
                # whole distribution (the reader's columns and the other classes) summing to 1 again. Only the
                # comparison with the processor can see it.
                rest = np.maximum(mass - probs.sum(axis=2), 0.0)
                out = out * (1.0 + rng.uniform(-noise, noise, out.shape)).astype(np.float32)  # relative: never below 0
                total = out.sum(axis=2) + rest
                out = (out / total[:, :, None]).astype(np.float32)
                mass = (out.sum(axis=2) + rest / total).astype(np.float32)
            if _at(setup, "nan_at", answered):
                chars = np.flatnonzero(out[0].argmax(axis=1) != 0)
                frames = chars[len(chars) // 2 - 1: len(chars) // 2 + 2] if len(chars) >= 3 else np.arange(min(3, out.shape[1]))
                out[0, frames, :] = np.nan
            if _at(setup, "inf_at", answered):
                out[0, 0, 0] = np.inf
            if _at(setup, "zeros_at", answered):
                out, mass = np.zeros_like(out), np.zeros_like(mass)
            if _at(setup, "shape_at", answered):
                out, mass = out[:, :-1], mass[:, :-1]
            if _at(setup, "dtype_at", answered):
                out = out.astype(np.float64)
            if _at(setup, "mass_at", answered):
                mass = (mass * 0.5).astype(np.float32)
            if _at(setup, "garbage_at", answered):
                conn.send("not a tuple")
                answered += 1
                continue
            answer_id = bid + 1000 if _at(setup, "id_at", answered) else bid
            conn.send(("done", answer_id, out, mass, seconds))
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
