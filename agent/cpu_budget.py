"""Shared CPU budgeting for OMR, Gemini cropping, JPG work, and Windows."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class CpuBudget:
    logical_processors: int
    system_reserve: int
    gemini_crop_reserve: int
    # The JPG copies' workers beside a reading. Held back from the bubble workers, except beside a reading with offline
    # handwriting (``jpg_below_normal``): there they are not held back and run below normal priority (ADR-059 addendum
    # of 23 November 2026, ADR-054).
    jpg_worker_reserve: int
    max_omr_threads: int
    recommended_omr_threads: int
    jpg_max_workers: int
    offline_handwriting_reserve: int = 0
    jpg_below_normal: bool = False

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


# Offline reader processes beside the bubble workers on a computer of at most SPLIT_MOST logical processors: 3/8 of
# them (at least 2), and the JPG copies beside such a reading not held back (below normal priority, agent/app.py).
# With 2.5.0's workload (only the contact box read, the correction check in every bubble worker) the reader needs
# about as much processor time as the bubble workers; a quarter of the machine left it behind as soon as the bubbles
# got faster (ADR-059 addendum of 23 November 2026: on the office PC emulated, 16 processors, -7 %; 12 -16 %, 8 -53 %,
# 6 -38 %). Above SPLIT_MOST the 2.5.0 split stays: on this PC (28 processors, with efficiency cores) 10 readers read
# 2,092 sheets in 31.4-32.5 s, the 2.5.0 split's 7 in 30.0-31.8 s, and the copies below normal gave nothing.
READER_SHARE = 3 / 8
SPLIT_MOST = 16
# Maximum with offline handwriting: as many bubble workers as Balanced. More starve the reader (28 processors: Balanced
# 11 read in 28.5-30.9 s, 12 to 17 in 29.4-32.5 s) and gave nothing on 16 (8: 32.0-32.2 s, 9: 32.0-32.1 s), so Maximum
# is never slower than Balanced.
MAXIMUM_ABOVE_BALANCED = 0


def calculate_cpu_budget(
    *,
    gemini_enabled: bool,
    jpg_enabled: bool,
    logical_processors: int | None = None,
    offline_handwriting: bool = False,
) -> CpuBudget:
    logical = max(1, int(logical_processors or os.cpu_count() or 1))

    # This is worker-count headroom, not affinity or a CPU core locked away from
    # CRATOR. Windows remains free to schedule every process on every processor.
    requested_system = 1
    remaining = logical
    system_reserve = min(requested_system, max(0, remaining - 1))
    remaining -= system_reserve

    # JPG compression currently executes at most four concurrent workers. Beside a reading with offline handwriting on
    # a computer of at most SPLIT_MOST processors the copies are not held back from the bubble workers: they run below
    # normal priority (agent/app.py) and take only the processor time the reading leaves (the copies of 2,092 sheets
    # ended half way through a reading that left a third of the machine idle afterwards); one worker per four
    # processors, at most four.
    split = bool(offline_handwriting and logical <= SPLIT_MOST)
    jpg_below_normal = bool(jpg_enabled and split)
    if jpg_below_normal:
        jpg_workers = min(4, max(1, logical // 4))
        jpg_reserve = 0
    else:
        requested_jpg = min(4, logical) if jpg_enabled else 0
        jpg_reserve = min(requested_jpg, max(0, remaining - 1))
        jpg_workers = jpg_reserve
    remaining -= jpg_reserve

    # Gemini HTTP concurrency is independent and spends most of its lifetime
    # waiting on the network. One or two workers of headroom are enough for the
    # short marker-alignment, crop, and JPEG-encoding bursts.
    requested_gemini = (2 if logical >= 12 else 1) if gemini_enabled else 0
    gemini_reserve = min(requested_gemini, max(0, remaining - 1))
    remaining -= gemini_reserve

    # Offline handwriting (PP-OCR on the processor, or preparing the graphics card's lines, its checks and the guard's
    # re-reads) is real CPU work: 3/8 of the machine up to SPLIT_MOST processors; above, a quarter (2..8) as in 2.5.0.
    if not offline_handwriting:
        requested_offline = 0
    elif split:
        requested_offline = max(2, round(logical * READER_SHARE))
    else:
        requested_offline = min(8, max(2, round(logical * 0.25)))
    offline_reserve = min(requested_offline, max(0, remaining - 1))
    remaining -= offline_reserve

    max_omr = max(1, remaining)
    # The generic runner splits workers into processes x threads (ADR-012), so
    # throughput keeps rising past 8 workers: on 28 logical processors, 400
    # sheets ran at 3,470/min with 8, 4,288 with 16, 4,508 with 20 and 4,363
    # with 24. Recommend ~65% of the OMR budget, between 8 and 20; small
    # machines keep their previous recommendation.
    recommended = max(1, min(max_omr, max(8, min(20, round(max_omr * 0.65)))))
    if offline_handwriting:
        # Maximum never reads slower than Balanced: the bubble workers above Balanced starve the reader.
        max_omr = min(max_omr, recommended + MAXIMUM_ABOVE_BALANCED)
    return CpuBudget(
        logical_processors=logical,
        system_reserve=system_reserve,
        gemini_crop_reserve=gemini_reserve,
        jpg_worker_reserve=jpg_workers,
        max_omr_threads=max_omr,
        recommended_omr_threads=recommended,
        jpg_max_workers=min(4, logical),
        offline_handwriting_reserve=max(1, offline_reserve) if offline_handwriting else 0,
        jpg_below_normal=jpg_below_normal,
    )


HANDWRITING_PROCESSES_CAP = 16  # main.py's cap; 16 to 26 readers read no faster on the 28-processor test PC (ADR-059)


def handwriting_processes_final(budget: CpuBudget, num_threads: int) -> int:
    """Offline reader processes once the bubble reading and the JPG copies are both done (ADR-059): every processor
    but two (Balanced, Custom) or but one (Maximum: the run was given every worker this computer can run), at most
    HANDWRITING_PROCESSES_CAP, never fewer than the reader already had. Measured on 6 processors (emulated): 2
    readers 5.8 sheets/s, 5 readers 9.2. On a small computer Balanced and Maximum give the same workers; the run
    is then taken as Balanced."""
    maximum = int(num_threads) >= budget.max_omr_threads > budget.recommended_omr_threads
    final = budget.logical_processors - (1 if maximum else 2)
    return max(1, budget.offline_handwriting_reserve, min(HANDWRITING_PROCESSES_CAP, final))


def clamp_omr_threads(
    value: object,
    *,
    gemini_enabled: bool,
    jpg_enabled: bool,
    offline_handwriting: bool = False,
) -> tuple[int, CpuBudget]:
    budget = calculate_cpu_budget(
        gemini_enabled=gemini_enabled,
        jpg_enabled=jpg_enabled,
        offline_handwriting=offline_handwriting,
    )
    try:
        requested = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        requested = budget.recommended_omr_threads
    return max(1, min(budget.max_omr_threads, requested)), budget
