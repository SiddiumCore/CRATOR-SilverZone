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
