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
    assert budget.recommended_omr_threads == 8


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
