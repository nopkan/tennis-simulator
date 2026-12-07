from game_sandbox.rules import Rules


def test_duplicate_shots_and_results_are_ignored():
    rules = Rules()
    assert rules.on_shot("s1", 100.0, [])
    assert not rules.on_shot("s1", 100.0, [])
    assert rules.on_result("s1", "in", 1)
    assert not rules.on_result("s1", "in", 1)
    snap = rules.snapshot()
    assert snap["shots"] == 1 and snap["score"] == 1 and snap["results"] == {"in": 1}


def test_reset():
    rules = Rules()
    rules.on_shot("s1", 90.0, [])
    rules.reset()
    assert rules.snapshot()["shots"] == 0
