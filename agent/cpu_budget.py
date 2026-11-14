"""Shared CPU budgeting for OMR, Gemini cropping, JPG work, and Windows."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class CpuBudget:
    logical_processors: int
    system_reserve: int
    gemini_crop_reserve: int
    jpg_worker_reserve: int
    max_omr_threads: int
    recommended_omr_threads: int
    jpg_max_workers: int
    offline_handwriting_reserve: int = 0

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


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

    # JPG compression currently executes at most four concurrent workers.
    requested_jpg = min(4, logical) if jpg_enabled else 0
    jpg_reserve = min(requested_jpg, max(0, remaining - 1))
    remaining -= jpg_reserve

    # Gemini HTTP concurrency is independent and spends most of its lifetime
    # waiting on the network. One or two workers of headroom are enough for the
    # short marker-alignment, crop, and JPEG-encoding bursts.
    requested_gemini = (2 if logical >= 12 else 1) if gemini_enabled else 0
    gemini_reserve = min(requested_gemini, max(0, remaining - 1))
    remaining -= gemini_reserve

    # Offline handwriting (PP-OCR, ~20 ms of CPU per text line) is real CPU
    # work: one reader process keeps up with ~700 four-field sheets/min, so a
    # quarter of the machine (2..8 processes) keeps pace with the OMR workers.
    requested_offline = min(8, max(2, round(logical * 0.25))) if offline_handwriting else 0
    offline_reserve = min(requested_offline, max(0, remaining - 1))
    remaining -= offline_reserve

    max_omr = max(1, remaining)
    # The generic runner splits workers into processes x threads (ADR-012), so
    # throughput keeps rising past 8 workers: on 28 logical processors, 400
    # sheets ran at 3,470/min with 8, 4,288 with 16, 4,508 with 20 and 4,363
    # with 24. Recommend ~65% of the OMR budget, between 8 and 20; small
    # machines keep their previous recommendation.
    recommended = max(1, min(max_omr, max(8, min(20, round(max_omr * 0.65)))))
    return CpuBudget(
        logical_processors=logical,
        system_reserve=system_reserve,
        gemini_crop_reserve=gemini_reserve,
        jpg_worker_reserve=jpg_reserve,
        max_omr_threads=max_omr,
        recommended_omr_threads=recommended,
        jpg_max_workers=min(4, logical),
        offline_handwriting_reserve=max(1, offline_reserve) if offline_handwriting else 0,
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
