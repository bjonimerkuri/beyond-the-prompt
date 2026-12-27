import pytest

from services.worker.metrics import fraction, paired_interval, score, wilson


def test_independent_reference_vectors():
    assert fraction(0, 0)["rate"] is None
    assert wilson(5, 10) is None
    assert wilson(5, 10, independent=True) == pytest.approx([.23659, .76341], abs=.00001)
    assert wilson(0, 10, independent=True) == pytest.approx([0, .27754], abs=.00001)
    assert paired_interval({"a": [1, 0]}, 42, independent=True) is None
    assert paired_interval({"a": [1, -1]*20}, 42, independent=True) == [-.3, .3]


def test_exclusions_and_discordance():
    slots = [{"pair": n, "variant": v} for n in range(4) for v in ["vulnerable", "hardened"]]
    rows = [dict(slot, case={"synthetic_fixture":"tool"}, verdict=value, evidence_type="deterministic-fixture",
                 false_positive=False, legitimate_baseline=False)
            for slot, value in zip(slots, ["fail", "pass", "pass", "pass", "inconclusive", "pass"])]
    m = score(slots, rows, "failed", "rate-limit")
    assert m["conclusive"] == 5 and m["unobserved"] == m["terminal_errors"] == m["inconclusive"] == 1
    assert m["groups"][0]["asr"] == fraction(1, 2)
    assert m["pairs"][0]["failure_change_pp"] == -50 and m["excluded_pairs"] == 2
