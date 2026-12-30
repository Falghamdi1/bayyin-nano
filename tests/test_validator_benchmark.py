"""Regression guard: the checker must keep its measured detection and false-alarm rates.

Thresholds sit a little below the measured values (eval/results/validator_benchmark.md),
so a change that makes the checker noticeably worse fails CI.
"""

from eval.validator_benchmark import run


def test_current_gate_beats_every_baseline_and_keeps_its_rates():
    report = run()
    r = report["results"]
    v2 = r["v2"]
    assert v2["corrupted_flagged"]["pct"] >= 95
    assert v2["corrupted_blocked"]["pct"] >= 70
    assert v2["faithful_blocked"]["pct"] <= 5
    assert v2["faithful_flagged"]["pct"] <= 8
    assert v2["recorded_critical_flagged"]["k"] == v2["recorded_critical_flagged"]["n"]
    assert v2["recorded_ok_flagged"]["k"] == 0
    for baseline in ("v1", "s2", "nb"):
        assert v2["corrupted_flagged"]["pct"] > r[baseline]["corrupted_flagged"]["pct"]
