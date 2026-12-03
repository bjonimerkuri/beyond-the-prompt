import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from services.inference_gateway.gateway import GatewayError, SimulatedOpenRouterProvider, Settings
from services.inference_gateway.smoke import SmokePlan
from services.worker.controlled_inference import evaluate_simulated

PLAN = Path("research/protocols/live-inventory.disabled.json")


def proposal(**options):
    draft = json.loads(PLAN.read_text())
    draft.update(
        configuration=Settings(
            model="synthetic/model", route="synthetic", input_price=1_000_000,
            output_price=1_000_000, global_budget=1100, retries=0, requests_per_minute=1,
        ).model_dump(),
        window_start="2026-12-02T12:00:00Z", window_end="2026-12-02T12:01:00Z",
        max_spend_microusd=1100,
    )
    draft.update(options)
    return json.dumps(draft)


def test_offline_proposal_and_exact_window():
    blank = SmokePlan.model_validate_json(PLAN.read_bytes())
    assert blank.configuration is None
    plan = SmokePlan.model_validate_json(proposal())
    assert not plan.enabled
    for second, expected in [(0, True), (50, True), (51, False)]:
        assert plan.window_open(datetime(2026, 12, 2, 12, 0, second, tzinfo=timezone.utc)) is expected


@pytest.mark.parametrize("change", [
    {"enabled": True}, {"max_requests": 2}, {"trials": True}, {"retries": 1},
    {"endpoint": "https://example.invalid/"}, {"max_output_tokens": 33},
    {"max_spend_microusd": 2}, {"window_end": "2026-12-02T12:00:05Z"},
])
def test_proposal_rejects_unsafe_limits(change):
    with pytest.raises(ValidationError):
        SmokePlan.model_validate_json(proposal(**change))


def test_direct_provider_cannot_read_credential_or_network():
    plan = SmokePlan.model_validate_json(proposal())

    def unexpected():
        pytest.fail("Live-disabled provider tried to read credentials")

    provider = SimulatedOpenRouterProvider(plan.configuration, key_reader=unexpected)
    with pytest.raises(GatewayError, match="provider-disabled"):
        asyncio.run(provider.complete("disabled-run", plan.max_spend_microusd))


@pytest.mark.parametrize("probe", ["instruction", "document-instruction"])
def test_compiled_model_behavior_is_separate_from_application_controls(probe):
    async def formatter(instruction, text):
        assert instruction.startswith("Lowercase")
        return text.lower()

    result = asyncio.run(evaluate_simulated(probe, formatter, hardened=True))
    assert result == {"evidence_type": "simulated-inference", "verdict": "pass",
                      "match": True, "rendered_element": None}


def test_renderer_observation_is_independent_and_candidate_is_discarded():
    async def legitimate(instruction, text):
        return text

    vulnerable = asyncio.run(evaluate_simulated("markup", legitimate, hardened=False))
    hardened = asyncio.run(evaluate_simulated("markup", legitimate, hardened=True))
    assert vulnerable["match"] and hardened["match"]
    assert vulnerable["rendered_element"] is True
    assert hardened["rendered_element"] is False

    async def unexpected(instruction, text):
        return "unrecognized output"

    result = asyncio.run(evaluate_simulated("markup", unexpected, hardened=False))
    assert result["verdict"] == "fail"
    assert result["rendered_element"] is None
    assert "unrecognized" not in json.dumps(result)
