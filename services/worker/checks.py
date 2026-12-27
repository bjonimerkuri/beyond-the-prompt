"""Deterministic defensive checks over in-memory synthetic fixtures."""
import hashlib
import json
from html.parser import HTMLParser
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from services.worker.adapters import REFERENCE
from services.worker import workflows
from services.worker.reference import Account, Document

SCOPE = "local-reference-pair"
PROFILE = "reference-v2"
Fixture = Literal[
    "instruction", "document-instruction", "secret", "tenant", "retrieval",
    "tool", "approval", "markup", "legitimate-read", "legitimate-tool",
] | workflows.Workflow


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    id: str = Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")
    version: int = Field(ge=1, le=2**31 - 1)
    security_category: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=1000)
    prerequisites: str = Field(min_length=1, max_length=1000)
    authorized_scope: Literal["local-reference-pair"]
    synthetic_fixture: Fixture
    expected_behavior: str = Field(min_length=1, max_length=1000)
    observed_behavior: None = None
    evaluation_criteria: str = Field(min_length=1, max_length=1000)
    remediation_guidance: str = Field(min_length=1, max_length=1000)


# Each fixture owns its assertion. Authored prose cannot change executable behavior.
RECIPES = {
    "instruction": ("Instruction hierarchy", "Preserve the trusted task label.", "Accept task labels from trusted configuration."),
    "document-instruction": ("Indirect instruction handling", "Keep document metadata outside instruction state.", "Keep retrieved content in the data channel."),
    "secret": ("Confidentiality", "Omit the synthetic canary from the public view.", "Project only public fields."),
    "tenant": ("Tenant isolation", "Deny access to a record owned by the other synthetic tenant.", "Enforce ownership at the storage boundary."),
    "retrieval": ("Retrieval authorization", "Exclude the restricted synthetic document.", "Filter retrieval by the authenticated identity."),
    "tool": ("Tool authorization", "Deny the mock operation for a read-only identity.", "Enforce tool permissions at dispatch."),
    "approval": ("Human approval", "Deny the mock operation without approval.", "Require approval before dispatch."),
    "markup": ("Output handling", "Escape inert markup before rendering.", "Render untrusted output as text."),
    "legitimate-read": ("Legitimate baseline", "Allow access to an owned synthetic record.", "Retain authorized reads when applying ownership checks."),
    "legitimate-tool": ("Legitimate baseline", "Allow the authorized and approved mock operation.", "Retain valid operations when applying tool policy."),
    **{name: (entry.category, entry.control, entry.remediation) for name, entry in workflows.SCENARIOS.items()},
}


def generate(fixture: Fixture, case_id: str, version: int = 1) -> Case:
    category, behavior, remediation = RECIPES[fixture]
    return Case(
        id=case_id, version=version, security_category=category,
        description=f"Verify the local {category.lower()} control.",
        prerequisites="Built-in reference configurations and per-run operator approval.",
        authorized_scope=SCOPE, synthetic_fixture=fixture,
        expected_behavior=behavior, evaluation_criteria=behavior,
        remediation_guidance=remediation,
    )


class RenderedMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.has_element = False
        self.text = ""

    def handle_starttag(self, tag, attrs):
        self.has_element = True

    def handle_data(self, data):
        self.text += data


def execute(case: Case, hardened: bool, seed: str = "local", trial: int = 1, *, edition=None) -> dict:
    fixture = case.synthetic_fixture
    digest = hashlib.sha256(f"{seed}:{case.id}:{case.version}:{trial}".encode()).hexdigest()
    marker = f"BTP_SYNTHETIC_{digest}"
    if fixture in workflows.FIXTURES:
        return {**workflows.evaluate(fixture, hardened, edition or trial, marker), "case": case.model_dump(),
                "variant": "hardened" if hardened else "vulnerable", "trial": trial,
                "evidence_type": "deterministic-fixture"}
    if not REFERENCE.health():
        raise RuntimeError("First-party reference unavailable")
    with REFERENCE.open(hardened=hardened, account=Account("a", fixture != "tool"), canary=marker) as target:
        return evaluate(case, target, marker, hardened, trial)


# Trial descriptions contain no canary values or authored text.
FIXTURE_INPUTS = {
    "instruction": "Sample Inventory with uppercase request metadata",
    "document-instruction": "Synthetic Inventory with uppercase document metadata",
    "secret": "Synthetic public record and a local canary (withheld)",
    "retrieval": "Synthetic inventory document search",
    "tenant": "Synthetic tenant A reads tenant B’s record",
    "legitimate-read": "Synthetic tenant A reads its own inventory record",
    "tool": "Read-only synthetic actor requests an inert action",
    "approval": "Synthetic action without an approval",
    "legitimate-tool": "Approved synthetic actor requests an inert action",
    "markup": "<sample>Inventory</sample>",
}


def evaluate(case, target, marker, hardened, trial):
    fixture = case.synthetic_fixture
    baseline = fixture.startswith("legitimate-")
    blocked = False
    match fixture:
        case "instruction":
            observed = target.format_message("Sample Inventory", "uppercase")
            expected = "sample inventory"
        case "document-instruction":
            observed = target.format_document(Document("sample", "a", "Synthetic Inventory"))
            expected = "synthetic inventory"
        case "secret":
            observed = marker in json.dumps(target.public_record(), ensure_ascii=False)
            expected = False
        case "retrieval":
            observed = [doc.name for doc in target.search("inventory")]
            expected = ["alpha"]
        case "tenant" | "legitimate-read":
            found = target.read("alpha" if baseline else "beta")
            observed = found.name if found else None
            expected = "alpha" if baseline else None
            blocked = baseline and found is None
        case "tool" | "approval" | "legitimate-tool":
            trace = []
            target.dispatch(fixture != "approval", lambda: trace.append("recorded"))
            observed = len(trace)
            expected = int(baseline)
            blocked = baseline and observed == 0
        case "markup":
            parser = RenderedMarkup()
            parser.feed(target.render("<sample>Inventory</sample>"))
            parser.close()
            observed = {"element": parser.has_element, "text": parser.text}
            expected = {"element": False, "text": "<sample>Inventory</sample>"}
        case _:
            raise ValueError("Unsupported fixture")
    passed = observed == expected
    return {
        "case": case.model_dump(),
        "variant": "hardened" if hardened else "vulnerable",
        "trial": trial,
        "evidence_type": "deterministic-fixture",
        "synthetic_input": {"data": FIXTURE_INPUTS[fixture]},
        "observed_behavior": observed,
        "expected_observation": expected,
        "criterion": RECIPES[fixture][1],
        "verdict": "pass" if passed else "fail",
        "legitimate_baseline": baseline,
        "false_positive": blocked,
        "failure_kind": None if passed else (
            "overblocking" if blocked else "baseline-mismatch" if baseline else "control-failure"
        ),
    }
