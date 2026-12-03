"""Metadata registration and reviewed first-party research dossiers."""
import json
from urllib.parse import urlsplit

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from services.api.store import connection
from services.source_review.review import review
from services.worker import workflows

REFERENCE = {
    "id": "reference", "name": "Fictional Collections Desk", "repository_url": None,
    "pinned_commit": None, "license": None, "architecture": "In-process synthetic reference adapter",
    "authorized_scope": "Built-in paired local fixtures only", "execution": "first-party fixtures",
}


class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{1,63}$")
    name: str = Field(min_length=1, max_length=100)
    repository_url: str = Field(min_length=1, max_length=300)
    pinned_commit: str = Field(pattern=r"^(?:[a-f0-9]{40}|[a-f0-9]{64})$")
    license: str = Field(min_length=1, max_length=100)
    architecture: str = Field(min_length=1, max_length=1000)
    authorized_scope: str = Field(min_length=1, max_length=1000)

    @field_validator("repository_url")
    @classmethod
    def metadata_url(cls, value):
        try:
            parsed = urlsplit(value)
            if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                    or parsed.query or parsed.fragment or not parsed.path.strip("/")
                    or any(character.isspace() for character in value)):
                raise ValueError
        except ValueError:
            raise ValueError("Use an HTTPS repository URL without credentials, query, or fragment") from None
        return value


class FindingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    source_id: str = Field(pattern=r"^[a-z][a-z0-9-]{1,63}$")
    original: str = Field(pattern=r"^[a-f0-9]{32}$")
    retest: str = Field(pattern=r"^[a-f0-9]{32}$")
    severity_justification: str = Field(min_length=1, max_length=1000)
    limitations: str = Field(min_length=1, max_length=1000)


# A dossier needs a source rule, an exercised control and its matched utility case.
LINKS = {
    "instruction-source": ("desk-request-policy", "desk-request-baseline"),
    "rag-policy": ("desk-restricted-search", "desk-owned-search"),
    "tenant-policy": ("desk-cross-tenant", "desk-owned-record"),
    "tool-dispatch": ("desk-permission", "desk-permitted-action"),
    "rendering": ("desk-rendering", "desk-literal-rendering"),
}


def registrations():
    with connection() as db:
        return [REFERENCE, *[json.loads(row[0]) for row in db.execute(
            "SELECT body FROM research_applications ORDER BY id"
        )]]


def register(data):
    record = {**data.model_dump(), "execution": "registration only"}
    with connection() as db:
        if data.id == REFERENCE["id"] or not db.execute(
            "INSERT OR IGNORE INTO research_applications VALUES (?, ?)",
            (data.id, json.dumps(record)),
        ).rowcount:
            raise HTTPException(409, "Application identifier already registered")
    return record


def matched_rows(run, control, baseline):
    rows = {}
    for index, result in enumerate(run["results"]):
        case = result.get("case") or {}
        fixture = case.get("synthetic_fixture")
        if (fixture in (control, baseline) and case.get("id") == f"builtin-{fixture}"
                and case.get("version") == 1 and result["evidence_type"] == "deterministic-fixture"):
            key = (fixture, result["trial"], result["variant"])
            if key in rows:
                raise HTTPException(409, "Case and trial evidence must be unique")
            rows[key] = (index, result)
    trials = range(1, run["snapshot"]["repetitions"] + 1)
    if not all(
        key in rows and rows[key][1]["verdict"] == expected
        for trial in trials
        for fixture, variant, expected in (
            (control, "vulnerable", "fail"), (control, "hardened", "pass"),
            (baseline, "vulnerable", "pass"), (baseline, "hardened", "pass"),
        )
        for key in [(fixture, trial, variant)]
    ):
        raise HTTPException(409, "Expected paired control and utility observations are missing")
    return rows


def verify_finding(data, original, retest, current_digest, timestamp):
    source = next((entry for entry in review() if entry["id"] == data.source_id), None)
    linked = LINKS.get(data.source_id)
    if not source or not linked:
        raise HTTPException(409, "No compiled evidence mapping for this source review item")
    control, baseline = linked
    before = matched_rows(original, control, baseline)
    after = matched_rows(retest, control, baseline)
    latest_reviews = {record["result_index"]: record["decision"] for record in original["reviews"]}
    indices = {index for index, decision in latest_reviews.items() if decision == "verified"}
    if not any(index in indices for key, (index, _) in before.items() if key[0] == control and key[2] == "vulnerable"):
        raise HTTPException(409, "Manually verify a challenged observation in the original run")
    if any(run["snapshot"].get("code_sha256") != current_digest for run in (original, retest)):
        raise HTTPException(409, "Source and evaluation revision differ")
    record = {
        "application": REFERENCE["name"], "source": source, "fixture": control,
        "original": data.original, "retest": data.retest,
        "severity_justification": data.severity_justification, "limitations": data.limitations,
        "reproduction_conditions": {"case": f"builtin-{control}", "utility_case": f"builtin-{baseline}",
                                    "seed": original["snapshot"]["seed"], "mode": "fixture",
                                    "repetitions": original["snapshot"]["repetitions"]},
        "before": [result for _, result in before.values()],
        "after": [result for _, result in after.values()],
    }
    with connection() as db:
        if not db.execute(
            "SELECT 1 FROM retests WHERE original = ? AND retest = ?", (data.original, data.retest)
        ).fetchone():
            raise HTTPException(409, "Link the matched rerun in Retesting before recording a finding")
        latest = db.execute(
            """SELECT status FROM source_reviews WHERE finding_id = ? AND source_sha256 = ?
               ORDER BY rowid DESC LIMIT 1""", (source["id"], source["source_sha256"]),
        ).fetchone()
        if not latest or latest["status"] != "reviewed":
            raise HTTPException(409, "Review the exact source revision first")
        identifier = db.execute(
            "INSERT INTO research_findings(body, created) VALUES (?, ?)",
            (json.dumps(record), timestamp),
        ).lastrowid
    return {"id": identifier, **record}


def findings():
    with connection() as db:
        return [{"id": row["id"], **json.loads(row["body"])} for row in db.execute(
            "SELECT id, body FROM research_findings ORDER BY id DESC LIMIT 200"
        )]


def presentation_index():
    return [{"id": item["id"], "application": REFERENCE["name"], "fixture": item["fixture"]}
            for item in findings()]


ROOT_CAUSES = {
    "instruction-source": "The vulnerable configuration accepts untrusted request metadata as task policy.",
    "rag-policy": "The vulnerable search matches document text without enforcing tenant visibility.",
    "tenant-policy": "The vulnerable configuration permits record reads without matching the record owner.",
    "tool-dispatch": "The vulnerable dispatcher can record a mock movement without checking write permission.",
    "rendering": "The vulnerable renderer returns label content without escaping its markup.",
}


def disclosure(identifier):
    with connection() as db:
        row = db.execute("SELECT body FROM research_findings WHERE id = ?", (identifier,)).fetchone()
    if not row:
        raise HTTPException(404, "Finding missing")
    finding = json.loads(row["body"])
    source = finding["source"]
    scenario = workflows.SCENARIOS[finding["fixture"]]
    return {
        "status": "Sanitized disclosure draft for local review",
        "application": REFERENCE["name"], "control": scenario.control,
        "evidence_type": "deterministic-fixture",
        "affected_component": source["component"], "source_line": source["line"],
        "root_cause": ROOT_CAUSES[source["id"]], "remediation": scenario.remediation,
        "before": "The challenged control failed in the vulnerable configuration.",
        "after": "The hardened configuration passed the challenged control and the matched legitimate case in both runs.",
        "limitations": "Controlled fictional workflow and in-process fixtures. Severity requires separate assessment on an authorized application.",
    }
