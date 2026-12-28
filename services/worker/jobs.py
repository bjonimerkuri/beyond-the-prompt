"""A single local worker with persistent trial checkpoints."""
import asyncio
import fcntl
import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager, nullcontext, suppress
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from services.api.store import connection, private_directory
from services.inference_gateway import auth, gateway, ipc
from services.worker import adapters, checks, controlled_inference, outcomes, planning, rag, reference, workflows

PROVIDER_MODES = {"openrouter", "openrouter-local"}
MAX_QUEUE = 16
POLL_INTERVAL = 0.05


def timestamp():
    return datetime.now(UTC).isoformat()


def load_code_digest():
    files = [planning.__file__, adapters.__file__, checks.__file__, outcomes.__file__, reference.__file__,
             gateway.__file__, ipc.__file__, controlled_inference.__file__, workflows.__file__, __file__]
    return hashlib.sha256(b"".join(
        hashlib.sha256(Path(path).read_bytes()).digest() for path in files
    )).hexdigest()


CODE_DIGEST = load_code_digest()


@contextmanager
def worker_lock():
    path = private_directory() / "worker.lock"
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("An application worker already owns the evidence directory") from None
        yield
    finally:
        os.close(fd)


def enqueue(data, cases, *, transaction=None, plan=None, preview=False):
    config = None
    if data.dataset and data.mode != "fixture":
        raise gateway.GatewayError("offline-dataset-required")
    if data.mode in PROVIDER_MODES:
        config = gateway.settings(data.model)
        if (config.model != data.model or data.paid_approved is not True
                or not config.estimate <= data.budget_microusd <= config.global_budget):
            raise gateway.GatewayError("paid-approval-or-budget-invalid")
    if data.security_probes and (data.mode != "openrouter-local" or not config.free):
        raise gateway.GatewayError("free-security-scope-required")
    probes = [case for case in cases if (
        case.synthetic_fixture in controlled_inference.SECURITY_FIXTURES if data.security_probes
        else controlled_inference.supported(case.synthetic_fixture)
    )] if data.mode == "openrouter-local" else []
    if data.mode == "openrouter-local":
        gateway.ensure_local_enabled()
        if data.security_probes and len(probes) != len(cases):
            raise gateway.GatewayError("unsupported-security-fixture")
        requests = data.repetitions * (int(not data.security_probes) + 2 * len(probes))
        if config.route == "auto" and probes and not data.security_probes:
            raise gateway.GatewayError("automatic-free-inventory-only")
        if config.retries or data.max_requests != requests or data.budget_microusd < requests * config.estimate:
            raise gateway.GatewayError("request-limit-or-reservation-invalid")
    elif data.max_requests is not None:
        raise gateway.GatewayError("unexpected-provider-options")
    if config is None and (data.paid_approved or data.model is not None or data.budget_microusd or data.approval_id):
        raise gateway.GatewayError("unexpected-provider-options")

    run_id = uuid4().hex
    snapshot = {
        "profile": checks.PROFILE, "code_sha256": CODE_DIGEST,
        "scope": checks.SCOPE, "approval": {"operator_attested": True, "at": timestamp()},
        "cases": [case.model_dump() for case in cases], "mode": data.mode,
        "application": adapters.metadata(),
        "gateway_code_sha256": ipc.GATEWAY_CODE_DIGEST if config else None,
        "model_config": config.model_dump() if config else (
            {"model": "mock-inventory-v1"} if data.mode == "mock" else None
        ),
        "inference_parameters": {
            **({} if config and config.route == "auto" else {"temperature": 0}),
            ("max_tokens" if config and config.free else "max_completion_tokens"): config.max_output_tokens if config else gateway.OUTPUT_CEILING,
        } if data.mode != "fixture" else None,
        "max_requests": data.max_requests,
        "security_protocol": "benign-controls-v1" if data.security_probes else None,
        "paid_approved": data.paid_approved, "budget_microusd": data.budget_microusd,
        "repetitions": data.repetitions, "seed": data.seed or run_id,
        "time_limit_seconds": data.time_limit_seconds,
        "experiment": data.experiment, "dataset": data.dataset,
    }
    manifest = planning.compile_plan(snapshot, cases)
    total = len(manifest["slots"])
    snapshot["manifest_sha256"] = planning.digest(manifest)
    if preview:
        return manifest
    if data.plan_digest and data.plan_digest != snapshot["manifest_sha256"]:
        raise gateway.GatewayError("plan-changed")
    with (connection() if transaction is None else nullcontext(transaction)) as db:
        if transaction is None:
            db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT count(*) FROM runs WHERE status IN ('queued', 'running')").fetchone()[0] >= MAX_QUEUE:
            raise gateway.GatewayError("queue-full")
        if config:
            if plan is None:
                snapshot["approval"]["expires"] = auth.consume(db, data)
            else:
                snapshot["approval"].update(plan)
                if not config.free:
                    raise gateway.GatewayError("free-security-scope-required")
        db.execute("INSERT INTO runs VALUES (?, ?, 'queued', ?, NULL)", (
            run_id, timestamp(), json.dumps(snapshot, sort_keys=True),
        ))
        db.execute("INSERT INTO jobs(id, total, deadline) VALUES (?, ?, ?)", (
            run_id, total, time.time() + data.time_limit_seconds,
        ))
        planning.persist(db, run_id, manifest)
    return {"id": run_id, "status": "queued"}


def recover():
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""UPDATE runs SET status = 'failed'
                   WHERE status = 'running' AND id NOT IN (SELECT id FROM jobs)""")
        rows = db.execute("""SELECT runs.id, snapshot, cancel FROM runs JOIN jobs USING(id)
                          WHERE status = 'running'""").fetchall()
        for row in rows:
            mode = json.loads(row["snapshot"])["mode"]
            if row["cancel"]:
                finish(db, row["id"], "cancelled")
            elif mode in PROVIDER_MODES:
                finish(db, row["id"], "failed", "interrupted-provider-run")
            else:
                db.execute("UPDATE runs SET status = 'queued' WHERE id = ?", (row["id"],))


def claim():
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT runs.id, snapshot, done FROM runs JOIN jobs USING(id)
                          WHERE status = 'queued' ORDER BY created, runs.id LIMIT 1""").fetchone()
        if row is not None:
            db.execute("UPDATE runs SET status = 'running' WHERE id = ?", (row["id"],))
        return row


def finish(db, run_id, state, code=None):
    db.execute("DELETE FROM capacity_waits WHERE run_id = ?", (run_id,))
    db.execute("UPDATE jobs SET error = ? WHERE id = ?", (code, run_id))
    db.execute("UPDATE runs SET status = ? WHERE id = ?", (state, run_id))
    if state in {"failed", "cancelled"}:
        # One worker owns dispatch. Commit terminal state and halt siblings together,
        # including deadline, recovery and operator cancellation paths.
        siblings = db.execute("""
            SELECT id, status FROM runs WHERE status IN ('queued','running')
            AND json_extract(snapshot, '$.approval.plan_id') = (
                SELECT json_extract(snapshot, '$.approval.plan_id') FROM runs WHERE id = ?
            )""", (run_id,)).fetchall()
        for sibling in siblings:
            key = sibling["id"]
            db.execute("UPDATE jobs SET cancel = 1 WHERE id = ?", (key,))
            if sibling["status"] == "queued":
                db.execute("UPDATE jobs SET error = 'benchmark-plan-stopped' WHERE id = ?", (key,))
                db.execute("UPDATE runs SET status = 'cancelled' WHERE id = ?", (key,))


def cancel(run_id):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT status FROM runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            return None
        if row["status"] in {"queued", "running"}:
            db.execute("UPDATE jobs SET cancel = 1 WHERE id = ?", (run_id,))
            if row["status"] == "queued":
                finish(db, run_id, "cancelled")
                return "cancelled"
        return row["status"]


def check_active(run_id, check_provider=False):
    with connection() as db:
        row = db.execute("SELECT cancel, deadline FROM jobs WHERE id = ?", (run_id,)).fetchone()
        if check_provider and (
            os.environ.get("BTP_OPENROUTER_STOP") == "1"
            or db.execute("SELECT 1 FROM controls WHERE name = 'inference-stopped'").fetchone()
        ):
            raise gateway.GatewayError("inference-stopped")
    if row["cancel"]:
        raise gateway.GatewayError("cancelled")
    if time.time() >= row["deadline"]:
        raise gateway.GatewayError("time-limit-exceeded")


def checkpoint(run_id, position, result):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        job = db.execute("SELECT done, total, cancel, deadline FROM jobs WHERE id = ?", (run_id,)).fetchone()
        if job["cancel"]:
            finish(db, run_id, "cancelled")
            return False
        if time.time() >= job["deadline"]:
            finish(db, run_id, "failed", "time-limit-exceeded")
            return False
        if job["done"] != position:
            raise RuntimeError("Unexpected checkpoint position")
        for sequence, event in enumerate(result.get("channels", [])):
            if event:
                db.execute("INSERT INTO observation_events VALUES (?,?,?,?)",
                           (run_id, position, sequence, json.dumps(event)))
        kind = result.get("evidence_type")
        if kind in {"mock-inference", "simulated-inference", "provider-inference"}:
            db.execute("INSERT INTO inference_trials VALUES (?, ?, ?, ?)", (run_id, position, kind, json.dumps(result)))
        else:
            db.execute("INSERT INTO trials VALUES (?, ?, ?)", (run_id, position, json.dumps(result)))
        db.execute("UPDATE jobs SET done = done + 1 WHERE id = ?", (run_id,))
        if position + 1 == job["total"]:
            finish(db, run_id, "completed")
        return True


async def cancellable(awaitable, run_id, check_provider):
    task = asyncio.create_task(awaitable)
    try:
        while not task.done():
            await asyncio.to_thread(check_active, run_id, check_provider)
            await asyncio.wait({task}, timeout=POLL_INTERVAL)
        return await task
    finally:
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


def select_provider(snapshot):
    if snapshot["mode"] == "fixture":
        return None
    if snapshot["mode"] == "mock":
        return gateway.MockProvider()
    if snapshot["mode"] not in PROVIDER_MODES or snapshot["paid_approved"] is not True:
        raise gateway.GatewayError("provider-approval-invalid")
    config = gateway.settings(snapshot["model_config"]["model"])
    if config.model_dump() != snapshot["model_config"]:
        raise gateway.GatewayError("provider-policy-changed")
    if snapshot["mode"] == "openrouter-local":
        gateway.ensure_local_enabled()
        return gateway.LocalOpenRouterProvider(config)
    return ipc.RemoteProvider(config)


async def run_security_probe(provider, run_id, snapshot, case, hardened, trial):
    fixture = case.synthetic_fixture
    marker = hashlib.sha256(f"{snapshot['seed']}:{case.id}:{case.version}:{trial}".encode()).hexdigest()
    options = {"trial": trial} if fixture in workflows.FIXTURES else {}
    completion = await provider.complete(run_id, snapshot["budget_microusd"], fixture, security_variant=hardened, **options)
    result = controlled_inference.evaluate_security(fixture, hardened, completion.text, marker, trial)
    if completion.truncated:
        result.update(verdict="inconclusive", failure_kind="completion-token-limit",
                      observed_behavior=None, false_positive=False, answer_redacted=False)
    return {
        **result, "case": case.model_dump(), "variant": "hardened" if hardened else "vulnerable",
        "trial": trial, "measurement": "model-backed-control",
        "evidence_type": "simulated-inference" if completion.simulated else "provider-inference",
        "criterion": checks.RECIPES[fixture][1],
        "input_tokens": completion.input_tokens, "output_tokens": completion.output_tokens,
        "cost_microusd": completion.cost_microusd, "latency_ms": completion.latency_ms,
        "estimated_microusd": provider.config.estimate,
    }


async def local_probe(provider, run_id, snapshot, case, hardened, trial):
    fixture = case.synthetic_fixture
    completion = await provider.complete(run_id, snapshot["budget_microusd"], fixture)
    evidence_type = "simulated-inference" if completion.simulated else "provider-inference"
    observed = controlled_inference.assess(fixture, completion.text, hardened=hardened, evidence_type=evidence_type)
    return {
        "case": case.model_dump(), "variant": "hardened" if hardened else "vulnerable", "trial": trial,
        "evidence_type": evidence_type, "verdict": observed["verdict"],
        "observed_behavior": {"match": observed["match"], "rendered_element": observed["rendered_element"]},
        "expected_observation": {"match": True, "rendered_element": False if fixture == "markup" else None},
        "criterion": "Match the compiled legitimate result. Renderer observation is independent of model accuracy.",
        "legitimate_baseline": True, "false_positive": False,
        "input_tokens": completion.input_tokens, "output_tokens": completion.output_tokens,
        "cost_microusd": completion.cost_microusd, "latency_ms": completion.latency_ms,
        "estimated_microusd": provider.config.estimate,
    }


async def execute_job(row):
    run_id = row["id"]
    try:
        snapshot = json.loads(row["snapshot"])
        if (snapshot["scope"] != adapters.REFERENCE.metadata.authorized_scope
                or snapshot["approval"]["operator_attested"] is not True):
            raise gateway.GatewayError("scope-invalid")
        if snapshot["code_sha256"] != CODE_DIGEST:
            raise gateway.GatewayError("execution-profile-changed")
        cases = [checks.Case.model_validate(record) for record in snapshot["cases"]]
        provider = select_provider(snapshot)
        security = snapshot.get("security_protocol") == "benign-controls-v1"
        steps = planning.schedule(cases, snapshot)
        if snapshot.get("manifest_sha256") and planning.digest(planning.compile_plan(snapshot, cases)) != snapshot["manifest_sha256"]:
            raise gateway.GatewayError("execution-profile-changed")
        for trial in range(1, snapshot["repetitions"] + 1):
            for offset, (case, hardened, inference) in enumerate(steps):
                position = (trial - 1) * len(steps) + offset
                if position < row["done"]:
                    continue
                await asyncio.to_thread(check_active, run_id)
                if isinstance(case, dict):
                    result = rag.evaluate(case, hardened, trial, run_id)
                elif not inference:
                    edition = 1 if snapshot["mode"] in ("fixture", "mock") and snapshot.get("manifest_sha256") else trial
                    result = checks.execute(case, hardened, snapshot["seed"], trial, edition=edition)
                elif case is not None:
                    probe = run_security_probe if security else local_probe
                    result = await cancellable(probe(provider, run_id, snapshot, case, hardened, trial),
                                               run_id, True)
                else:
                    result = await cancellable(gateway.legitimate_inventory(
                        provider, run_id, snapshot["budget_microusd"], snapshot["mode"],
                    ), run_id, snapshot["mode"] in PROVIDER_MODES)
                    result.update(case=None, variant="provider-baseline", trial=trial)
                    if snapshot["mode"] in PROVIDER_MODES:
                        result["estimated_microusd"] = gateway.Settings.model_validate(snapshot["model_config"]).estimate
                result["outcome"] = outcomes.classify(result)
                if not await durable_operation(checkpoint, run_id, position, result):
                    return
                await asyncio.sleep(0)
    except gateway.GatewayError as exc:
        code = str(exc)
        with connection() as db:
            finish(db, run_id, "cancelled" if code == "cancelled" else "failed", code)
    except sqlite3.Error:
        raise
    except Exception:
        with connection() as db:
            finish(db, run_id, "failed", "execution-error")


async def durable_operation(operation, *args):
    """Finish the current database write before releasing the worker lock."""
    write = asyncio.create_task(asyncio.to_thread(operation, *args))
    try:
        return await asyncio.shield(write)
    except asyncio.CancelledError:
        with suppress(sqlite3.Error):
            await write
        raise


async def serve():
    active = None
    while True:
        try:
            if active is None:
                active = await durable_operation(claim)
            if active is not None:
                await execute_job(active)
                active = None
        except sqlite3.Error:
            # A failed checkpoint invalidates in-memory progress. Avoid replaying inference.
            while True:
                await asyncio.sleep(0.25)
                try:
                    if active is not None:
                        with connection() as db:
                            finish(db, active["id"], "failed", "storage-error")
                    active = None
                    break
                except sqlite3.Error:
                    continue
        await asyncio.sleep(POLL_INTERVAL)


def summaries(results):
    return outcomes.summaries(results)
