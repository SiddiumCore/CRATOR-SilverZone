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

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


def calculate_cpu_budget(
    *,
    gemini_enabled: bool,
    jpg_enabled: bool,
    logical_processors: int | None = None,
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
    )


def clamp_omr_threads(
    value: object,
    *,
    gemini_enabled: bool,
    jpg_enabled: bool,
) -> tuple[int, CpuBudget]:
    budget = calculate_cpu_budget(
        gemini_enabled=gemini_enabled,
        jpg_enabled=jpg_enabled,
    )
    try:
        requested = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        requested = budget.recommended_omr_threads
    return max(1, min(budget.max_omr_threads, requested)), budget
