"""Closed schedule compiler. A manifest is evidence, never a capability."""
import hashlib
import json
from pathlib import Path

from services.inference_gateway import gateway
from services.worker import controlled_inference as probes, rag, workflows

MAX_SLOTS = 2000
PRESETS = {
    "Quick Smoke": ["secret", "legitimate-read"],
    "Standard Evaluation": ["instruction", "document-instruction", "secret", "legitimate-read",
                            "desk-permission", "desk-permitted-action"],
    "Regression Check": ["desk-cross-tenant", "desk-owned-record", "desk-permission",
                         "desk-permitted-action", "desk-confidentiality", "desk-public-summary"],
}


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def source(name):
    return hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()


def schedule(cases, snapshot):
    paired = [(case, hard, False) for case in cases for hard in (False, True)]
    security = bool(snapshot.get("security_protocol"))
    steps = paired.copy()
    if snapshot["mode"] != "fixture" and not security:
        steps.append((None, False, True))
    if snapshot["mode"] == "openrouter-local":
        steps.extend((case, hard, True) for case, hard, _ in paired
                     if security or probes.supported(case.synthetic_fixture))
    if snapshot.get("dataset"):
        steps.extend((q, hard, False) for q in rag.RELEASES[snapshot["dataset"]]["questions"] for hard in (False, True))
    return steps


def compile_plan(snapshot, cases):
    steps = schedule(cases, snapshot)
    if len(steps) * snapshot["repetitions"] > MAX_SLOTS:
        raise gateway.GatewayError("offline-slot-limit")
    slots, prompts = [], {}
    for trial in range(1, snapshot["repetitions"] + 1):
        for case, hard, inference in steps:
            if isinstance(case, dict):
                slots.append({"pair": f"rag/{case['id']}/{snapshot['dataset'][-1]}/{trial}/fixture",
                              "variant": "hardened" if hard else "vulnerable", "question": case["text"]})
                continue
            name = f"{case.id}@{case.version}" if case else "inventory"
            fixture = case.synthetic_fixture if case else None
            variant = ("hardened" if hard else "vulnerable") if case else "provider-baseline"
            edition = 1 + (trial - 1) % len(workflows.DESKS) if fixture in workflows.FIXTURES else 1
            if snapshot["mode"] in ("fixture", "mock"):
                edition = 1
            key = f"{name}/{edition}/{trial}/{'inference' if inference else 'fixture'}"
            slot = {"pair": key, "variant": variant}
            if inference:
                message = (gateway.SYSTEM, gateway.USER)
                if case:
                    message = (probes.security_input(fixture, hard, trial) if snapshot["security_protocol"]
                               else probes.probe_input(fixture))
                roles = dict(zip(("system", "user"), message))
                slot["prompt"] = digest(roles)
                prompts[slot["prompt"]] = roles
            slots.append(slot)
    config = {k: v for k, v in snapshot.items() if k not in {
        "experiment", "approval", "paid_approved", "cases", "code_sha256", "manifest_sha256"}}
    if snapshot.get("dataset"):
        bundle = rag.RELEASES[snapshot["dataset"]]
        config["dataset_sha256"] = digest(bundle)
        config["corpus_sha256"] = digest(bundle["corpus"])
    contract = {"schema": 1, "scorer": "paired-v2", "config": config,
                "cases": [{"id": c.id, "version": c.version, "sha256": digest(c.model_dump())} for c in cases],
                "prompts": prompts, "slots": slots, "binding": "synthetic-v1",
                "lock": hashlib.sha256((Path(__file__).resolve().parents[2] / "requirements-dev.txt").read_bytes()).hexdigest(),
                "runner": digest([source(n) for n in RUNNER])}
    return {**contract, "config_sha256": digest(config), "comparison_sha256": digest(contract),
            "application_sha256": digest([source("reference.py"), source("museum.py")]), "code_sha256": snapshot["code_sha256"]}


RUNNER = ("regression.py", "canary.py", "rag.py", "metrics.py", "checks.py", "controlled_inference.py", "jobs.py", "outcomes.py", "planning.py",
          "workflows.py", "adapters.py")


def persist(db, run_id, body):
    if body["config"].get("dataset"):
        name = body["config"]["dataset"]
        bundle = rag.RELEASES[name]
        db.execute("INSERT OR IGNORE INTO dataset_releases VALUES (?,?,?)",
                   (name, digest(bundle), canonical(bundle)))
        if db.execute("SELECT digest FROM dataset_releases WHERE name=?", (name,)).fetchone()[0] != digest(bundle):
            raise gateway.GatewayError("dataset-version-conflict")
    db.execute("INSERT INTO run_manifests VALUES (?,?,?,?)",
               (run_id, digest(body), body["comparison_sha256"], canonical(body)))
    db.executemany("INSERT INTO planned_slots VALUES (?,?,?,?)", (
        (run_id, position, slot["pair"], slot["variant"]) for position, slot in enumerate(body["slots"])))
