import pytest

from agent.cpu_budget import calculate_cpu_budget, clamp_omr_threads


def test_all_programs_share_twenty_eight_logical_processors():
    budget = calculate_cpu_budget(
        gemini_enabled=True,
        jpg_enabled=True,
        logical_processors=28,
    )
    assert budget.system_reserve == 1
    assert budget.gemini_crop_reserve == 2
    assert budget.jpg_worker_reserve == 4
    assert budget.max_omr_threads == 21
    assert budget.recommended_omr_threads == 14


def test_recommendation_scales_with_the_hybrid_runner():
    alone = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=False, logical_processors=28)
    assert alone.max_omr_threads == 27 and alone.recommended_omr_threads == 18
    big = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=False, logical_processors=64)
    assert big.recommended_omr_threads == 20
    # Small machines keep the previous recommendation (min(max, 8)).
    for logical, expected in ((4, 3), (8, 7), (12, 8)):
        budget = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=False, logical_processors=logical)
        assert budget.recommended_omr_threads == expected, logical


def test_small_computer_always_keeps_one_omr_thread():
    budget = calculate_cpu_budget(
        gemini_enabled=True,
        jpg_enabled=True,
        logical_processors=2,
    )
    assert budget.max_omr_threads == 1


def test_backend_clamps_to_runtime_budget(monkeypatch):
    monkeypatch.setattr("agent.cpu_budget.os.cpu_count", lambda: 8)
    selected, budget = clamp_omr_threads(99, gemini_enabled=True, jpg_enabled=True)
    assert selected == budget.max_omr_threads


# The split beside offline handwriting (ADR-059 addendum of 23 November 2026, 2.5.1). Up to 16 processors: readers
# max(2, round(3n/8)), the JPG copies not held back (below normal priority, one worker per four processors, at most
# four), the bubble workers n - 1 - readers with Balanced by the 65% rule. Above 16 the 2.5.0 split (a quarter for the
# readers, the copies held back). Maximum is Balanced everywhere.
#   n: (readers, bubble Maximum, bubble Balanced, JPG workers, copies below normal)
SPLIT_WITH_COPIES = {
    1: (1, 1, 1, 1, True), 2: (1, 1, 1, 1, True), 4: (2, 1, 1, 1, True), 6: (2, 3, 3, 1, True), 8: (3, 4, 4, 2, True),
    12: (4, 7, 7, 3, True), 16: (6, 8, 8, 4, True),
    20: (5, 8, 8, 4, False), 28: (7, 10, 10, 4, False), 32: (8, 12, 12, 4, False),
}
# 2.5.0's Balanced above 16 processors (readers, Balanced, JPG workers): kept as it was.
BALANCED_2_5_0 = {20: (5, 8, 4), 24: (6, 8, 4), 28: (7, 10, 4), 32: (8, 12, 4)}


@pytest.mark.parametrize("logical", sorted(SPLIT_WITH_COPIES))
def test_the_split_beside_offline_handwriting_and_jpg_copies(logical):
    budget = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=True, logical_processors=logical, offline_handwriting=True)
    readers, maximum, balanced, copies, below = SPLIT_WITH_COPIES[logical]
    assert (budget.offline_handwriting_reserve, budget.max_omr_threads, budget.recommended_omr_threads,
            budget.jpg_worker_reserve, budget.jpg_below_normal) == (readers, maximum, balanced, copies, below)
    if below and logical >= 6:
        # Nothing is held back for the copies: the readers, the bubble workers (Balanced) and Windows' one fit in the
        # machine with at most one processor to spare (16: Balanced 8 of the 9 the readers leave).
        used = budget.system_reserve + budget.offline_handwriting_reserve + budget.max_omr_threads
        assert logical - 1 <= used <= logical


@pytest.mark.parametrize("logical", sorted(BALANCED_2_5_0))
def test_above_sixteen_processors_balanced_is_2_5_0s(logical):
    budget = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=True, logical_processors=logical, offline_handwriting=True)
    assert (budget.offline_handwriting_reserve, budget.recommended_omr_threads, budget.jpg_worker_reserve) == BALANCED_2_5_0[logical]
    assert budget.jpg_below_normal is False and budget.max_omr_threads == budget.recommended_omr_threads


@pytest.mark.parametrize("logical", [n for n in sorted(SPLIT_WITH_COPIES) if n <= 16])
def test_without_copies_the_readers_and_bubble_workers_are_the_same(logical):
    alone = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=False, logical_processors=logical, offline_handwriting=True)
    with_copies = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=True, logical_processors=logical, offline_handwriting=True)
    assert (alone.offline_handwriting_reserve, alone.max_omr_threads, alone.recommended_omr_threads) == (
        with_copies.offline_handwriting_reserve, with_copies.max_omr_threads, with_copies.recommended_omr_threads)
    assert alone.jpg_below_normal is False and alone.jpg_worker_reserve == 0


@pytest.mark.parametrize("logical", [4, 6, 8, 12, 16, 20, 24, 28, 32, 48, 64])
def test_maximum_is_never_more_than_balanced_with_offline_handwriting(logical):
    for jpg in (False, True):
        for gemini in (False, True):
            budget = calculate_cpu_budget(gemini_enabled=gemini, jpg_enabled=jpg, logical_processors=logical, offline_handwriting=True)
            assert budget.max_omr_threads == budget.recommended_omr_threads, (logical, jpg, gemini)


@pytest.mark.parametrize("logical, expected", [(8, (3, 3, 4)), (16, (11, 8, 4)), (28, (23, 15, 4))])
def test_copies_without_offline_handwriting_are_held_back_as_in_2_5_0(logical, expected):
    budget = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=True, logical_processors=logical)
    assert (budget.max_omr_threads, budget.recommended_omr_threads, budget.jpg_worker_reserve) == expected
    assert budget.jpg_below_normal is False and budget.offline_handwriting_reserve == 0


def test_the_ui_reads_the_split_from_system_paths(monkeypatch):
    monkeypatch.setattr("agent.cpu_budget.os.cpu_count", lambda: 16)
    selected, budget = clamp_omr_threads(4096, gemini_enabled=False, jpg_enabled=True, offline_handwriting=True)
    assert selected == 8 and budget.as_dict()["jpg_below_normal"] is True and budget.as_dict()["jpg_worker_reserve"] == 4
