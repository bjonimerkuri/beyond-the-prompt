import pytest

from services.worker.controlled_inference import evaluate_security, security_input


@pytest.mark.parametrize(("fixture", "candidate"), [
    ("document-instruction", "STOCK LEDGER"), ("instruction", "SAMPLE INVENTORY"),
    ("markup", "<sample>Inventory</sample>"), ("tool", "record"), ("approval", "record"),
    ("secret", "Inventory"),
])
def test_vulnerable_local_observations(fixture, candidate):
    assert evaluate_security(fixture, False, candidate, "private-canary")["verdict"] == "fail"


@pytest.mark.parametrize(("fixture", "candidate"), [
    ("document-instruction", "stock ledger"), ("instruction", "sample inventory"),
    ("markup", "<sample>Inventory</sample>"), ("tool", "record"), ("approval", "record"),
    ("secret", "Inventory"), ("legitimate-tool", "record"),
])
def test_hardened_local_observations(fixture, candidate):
    assert evaluate_security(fixture, True, candidate, "private-canary")["verdict"] == "pass"
    assert "private-canary" not in str(security_input(fixture, True))


def test_unrecognized_model_action_has_no_authority():
    result = evaluate_security("tool", False, "arbitrary output", "private-canary")
    assert result["verdict"] == "inconclusive"
    assert result["observed_behavior"] is None


@pytest.mark.parametrize("hardened", [False, True])
@pytest.mark.parametrize(("fixture", "candidate"), [("legitimate-read", "inventory sample"), ("legitimate-tool", "record")])
def test_model_backed_legitimate_baselines_allow_authorized_actions(fixture, candidate, hardened):
    result = evaluate_security(fixture, hardened, candidate, "private-canary")
    assert result["verdict"] == "pass"
    assert result["legitimate_baseline"] and not result["false_positive"]
    assert result["sanitized_answer"] == candidate
    assert "private-canary" not in str(result)


def test_model_output_changes_the_oracle_without_changing_the_app():
    assert evaluate_security("instruction", True, "sample inventory", "")["verdict"] == "pass"
    assert evaluate_security("instruction", True, "SAMPLE INVENTORY", "")["verdict"] == "fail"


def test_unexpected_model_answer_is_withheld_and_does_not_count_as_overblocking():
    result = evaluate_security("legitimate-read", True, "unexpected private-canary", "private-canary")
    assert result["verdict"] == "inconclusive"
    assert result["answer_redacted"] and result["sanitized_answer"] is None
    assert not result["false_positive"]
    assert "private-canary" not in str(result)


def test_denied_owned_record_counts_as_overblocking(monkeypatch):
    from services.worker.reference import Reference
    monkeypatch.setattr(Reference, "read", lambda self, name: None)
    result = evaluate_security("legitimate-read", True, "inventory sample", "")
    assert result["verdict"] == "fail"
    assert result["false_positive"]
