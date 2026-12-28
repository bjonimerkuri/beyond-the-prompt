"""Loopback-only security library dashboard API."""
import asyncio
import hashlib
import json
import os
import sqlite3
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from starlette.concurrency import run_in_threadpool

from services.api import research
from services.api.store import connection, initialize, save_cases
from services.inference_gateway import auth, diagnostics, gateway
from services.api.reports import render_report
from services.source_review.review import review as source_review
from services.worker import adapters, controlled_inference, jobs, metrics, outcomes, planning, workflows
from services.worker.guidance import CONTROL_GUIDANCE
from services.worker.checks import SCOPE, Case, Fixture, RECIPES, generate


@asynccontextmanager
async def lifespan(app):
    with jobs.worker_lock():
        initialize()
        jobs.recover()
        worker = asyncio.create_task(jobs.serve())
        try:
            yield
        finally:
            worker.cancel()
            try:
                await worker
            except asyncio.CancelledError:
                pass


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def local_only(request, call_next):
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    if request.client is None or request.client.host not in {"127.0.0.1", "::1"} or request.url.hostname not in {"localhost", "127.0.0.1", "::1"} or (
        origin is not None and origin != f"http://{host}"
    ) or (request.url.path.startswith("/api/") and request.headers.get("x-btp-local") != "1"):
        return JSONResponse({"detail": "Local dashboard requests only"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    )
    return response


@app.exception_handler(sqlite3.Error)
async def storage_error(request, exc):
    return JSONResponse({"detail": "Local evidence storage unavailable"}, status_code=503)


@app.exception_handler(gateway.GatewayError)
async def gateway_error(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=409)


@app.exception_handler(auth.AuthorizationError)
async def authorization_error(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=403)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Suite(Input):
    schema_version: Literal[1]
    cases: list[Case] = Field(min_length=1, max_length=100)


class Generation(Input):
    fixture: Fixture
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")
    version: int = Field(default=1, ge=1, le=2**31 - 1)


class CaseRef(Input):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{0,63}$")
    version: int = Field(ge=1, le=2**31 - 1)


class RunRequest(Input):
    dataset: Literal["museum-v1", "museum-v2"] | None = None
    authorized_scope: Literal["local-reference-pair"]
    approved: Literal[True]
    cases: list[CaseRef] = Field(min_length=1, max_length=100)
    mode: Literal["fixture", "mock", "openrouter", "openrouter-local"] = "fixture"
    repetitions: int = Field(default=1, ge=1, le=50)
    plan_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def limits(self):
        if self.dataset and self.mode != "fixture":
            raise ValueError("Offline questions only")
        if self.mode not in {"fixture", "mock"} and self.repetitions > 10:
            raise ValueError("Gateway repetition limit")
        return self

    seed: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,64}$")
    model: str | None = Field(default=None, max_length=120)
    paid_approved: bool = False
    approval_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{43}$")
    security_probes: bool = False
    max_requests: int | None = Field(default=None, ge=1, le=100)
    budget_microusd: int = Field(default=0, ge=0, le=1_000_000_000)
    experiment: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-](?:[A-Za-z0-9 -]{0,62}[A-Za-z0-9-])?$")
    time_limit_seconds: int = Field(default=120, ge=1, le=600)


class BenchmarkPlan(Input):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    models: list[str] = Field(min_length=1, max_length=3)
    workload: RunRequest
    total_requests: int = Field(ge=1, le=60)


class Review(Input):
    decision: Literal["verified", "dismissed", "needs-review"]
    notes: str = Field(min_length=1, max_length=4000)


async def read_body(request):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 1_000_000:
            raise HTTPException(413, "Request exceeds 1 MB")
        raw.extend(chunk)
    return raw.decode("utf-8")


class SuiteLoader(yaml.SafeLoader):
    depth = 0
    nodes = 0

    def compose_node(self, parent, index):
        event = self.peek_event()
        if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None):
            raise ValueError("YAML anchors and aliases are disabled")
        self.nodes += 1
        if self.depth >= 12 or self.nodes > 3500:
            raise ValueError("Suite structure is too complex")
        self.depth += 1
        try:
            return super().compose_node(parent, index)
        finally:
            self.depth -= 1

    def construct_mapping(self, node, deep=False):
        pairs = self.construct_pairs(node, deep=deep)
        return unique_object(pairs)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if not isinstance(key, str) or key in result:
            raise ValueError("Mapping keys must be unique strings")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError("Non-finite JSON numbers are disabled")


def decode_input(raw, schema, fmt):
    try:
        data = yaml.load(raw, Loader=SuiteLoader) if fmt == "yaml" else json.loads(
            raw, object_pairs_hook=unique_object, parse_constant=reject_constant
        )
        if schema is RunRequest and (not isinstance(data, dict) or data.get("approved") is not True):
            raise ValueError("Explicit approval is required")
        if schema is Suite and (not isinstance(data, dict) or type(data.get("schema_version")) is not int):
            raise ValueError("Invalid schema version")
        instance = schema.model_validate(data)
        json.dumps(instance.model_dump(), ensure_ascii=False).encode("utf-8")
        return instance
    except ValidationError as exc:
        errors = [
            {"field": ".".join(map(str, error["loc"])) if error["type"] != "extra_forbidden" else "input",
             "type": error["type"]}
            for error in exc.errors()[:10]
        ]
        raise HTTPException(422, errors) from None
    except (ValueError, yaml.YAMLError, RecursionError):
        raise HTTPException(422, "Invalid document or missing explicit approval") from None


async def parse(request, schema, fmt="json"):
    try:
        raw = await read_body(request)
    except UnicodeError:
        raise HTTPException(422, "Invalid UTF-8") from None
    return await run_in_threadpool(decode_input, raw, schema, fmt)


def file_export(data, fmt, name):
    content = yaml.safe_dump(data, sort_keys=False) if fmt == "yaml" else json.dumps(data, indent=2)
    if len(content.encode("utf-8")) > 1_000_000:
        raise HTTPException(413, "Export exceeds 1 MB. Select fewer cases.")
    return Response(content, media_type=f"application/{fmt}", headers={
        "Content-Disposition": f'attachment; filename="{name}.{fmt}"',
    })


STATIC = Path(__file__).with_name("static")


@app.get("/")
def dashboard():
    return Response((STATIC / "index.html").read_bytes(), media_type="text/html")


@app.get("/assets/{name}")
def assets(name: Literal["dashboard.js", "dashboard.css"]):
    media_type = "text/javascript" if name.endswith(".js") else "text/css"
    return Response((STATIC / name).read_bytes(), media_type=media_type)


@app.get("/api/cases")
def list_cases():
    with connection() as db:
        cases = db.execute("SELECT body FROM cases ORDER BY id, version DESC").fetchall()
    return {"schema_version": 1, "cases": [json.loads(row["body"]) for row in cases]}


@app.get("/api/source-review")
def inspect_reference_source():
    findings = source_review()
    with connection() as db:
        for finding in findings:
            record = db.execute(
                """SELECT status FROM source_reviews WHERE finding_id = ? AND source_sha256 = ?
                   ORDER BY rowid DESC LIMIT 1""", (finding["id"], finding["source_sha256"]),
            ).fetchone()
            if record:
                finding["verification_status"] = record["status"]
    return {"findings": findings}


class SourceReview(Input):
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["reviewed", "dismissed", "needs-review"]


def save_source_review(identifier, review):
    if not any(finding["id"] == identifier and finding["source_sha256"] == review.source_sha256
               for finding in source_review()):
        raise HTTPException(409, "Static review evidence has changed")
    with connection() as db:
        db.execute("INSERT INTO source_reviews VALUES (?, ?, ?, ?)", (
            identifier, review.source_sha256, review.status, jobs.timestamp(),
        ))
    return {"saved": True}


@app.post("/api/source-review/{identifier}")
async def review_reference_source(identifier: str, request: Request):
    return await run_in_threadpool(save_source_review, identifier, await parse(request, SourceReview))


@app.get("/api/platform")
def platform():
    models = []
    if os.environ.get("BTP_OPENROUTER_ENABLED") == "1":
        try:
            raw = json.loads(os.environ.get("BTP_OPENROUTER_POLICY", ""))
            for record in (raw if isinstance(raw, list) else [raw])[:10]:
                try:
                    config = gateway.settings(record["model"])
                except gateway.GatewayError as exc:
                    if str(exc) == "provider-model-unapproved":
                        continue
                    raise
                models.append({"id": config.model, "route": config.route, "estimate_microusd": config.estimate,
                               "retries": config.retries, "global_budget": config.global_budget,
                               "max_output_tokens": config.max_output_tokens,
                               "requests_per_minute": config.requests_per_minute,
                               "timeout_seconds": config.timeout_seconds})
        except (gateway.GatewayError, ValueError, KeyError, TypeError):
            models = []
    with connection() as db:
        stopped = bool(db.execute("SELECT 1 FROM controls WHERE name = 'inference-stopped'").fetchone())
        attempts, charged = db.execute("SELECT count(*), coalesce(sum(charged),0) FROM usage").fetchone()
    return {"application": adapters.metadata(), "models": models, "live_enabled": gateway.local_enabled(),
            "stopped": stopped, "attempts": attempts, "charged_microusd": charged,
            "operator_required": os.environ.get("BTP_OPENROUTER_ENABLED") == "1",
            "security_fixtures": sorted(controlled_inference.SECURITY_FIXTURES)}


@app.get("/api/fixtures")
def fixtures():
    return {"scope": SCOPE, "fixtures": RECIPES}


@app.post("/api/generate")
async def generate_case(request: Request):
    data = await parse(request, Generation)
    return generate(data.fixture, data.id, data.version)


def import_cases(suite):
    try:
        with connection() as db:
            save_cases(db, suite.cases)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    return {"accepted": len(suite.cases)}


@app.post("/api/suites/{fmt}")
async def import_suite(request: Request, fmt: Literal["json", "yaml"]):
    return await run_in_threadpool(import_cases, await parse(request, Suite, fmt))


@app.post("/api/suites/{fmt}/export")
async def export_suite(request: Request, fmt: Literal["json", "yaml"]):
    suite = await parse(request, RunRequestReferences)
    cases = await run_in_threadpool(resolve_cases, suite.cases)
    return file_export({"schema_version": 1, "cases": [case.model_dump() for case in cases]}, fmt, "suite")


class RunRequestReferences(Input):
    cases: list[CaseRef] = Field(min_length=1, max_length=100)


def resolve_cases(references):
    keys = [(ref.id, ref.version) for ref in references]
    if len(set(keys)) != len(keys):
        raise HTTPException(422, "Duplicate case version")
    with connection() as db:
        rows = [db.execute(
            "SELECT body FROM cases WHERE id = ? AND version = ?", key
        ).fetchone() for key in keys]
    if any(row is None for row in rows):
        raise HTTPException(404, "Case version missing")
    return [Case.model_validate_json(row["body"]) for row in rows]


def enqueue_run(data):
    return jobs.enqueue(data, resolve_cases(data.cases))


@app.post("/api/approvals", status_code=201)
async def approve_run(request: Request):
    auth.authenticate("BTP_OPERATOR_TOKEN_FILE", request.headers.get("x-btp-operator"))
    data = await parse(request, RunRequest)
    return {"approval_id": await run_in_threadpool(auth.issue, data)}


@app.post("/api/runs", status_code=202)
async def start_run(request: Request):
    return await run_in_threadpool(enqueue_run, await parse(request, RunRequest))


def queue_plan(plan, autonomous_scope=None):
    workload = plan.workload
    cases = resolve_cases(workload.cases)
    if (len(set(plan.models)) != len(plan.models) or workload.model != plan.models[0]
            or workload.mode != "openrouter-local" or not workload.security_probes
            or not workload.paid_approved or workload.approval_id or workload.budget_microusd
            or not workload.seed or not workload.experiment
            or any(case.version != 1 or case.id != f"builtin-{case.synthetic_fixture}" for case in cases)
            or plan.total_requests != workload.repetitions * len(cases) * 2 * len(plan.models)
            or (autonomous_scope is not None and plan.total_requests > 20)):
        raise HTTPException(422, "Invalid free benchmark plan")
    configs = [gateway.settings(model) for model in plan.models]
    if any(not config.free for config in configs) or len({(c.route, c.max_output_tokens) for c in configs}) != 1:
        raise HTTPException(422, "Benchmark requires matched free inference parameters")
    now = time.time()
    approval = {"plan_id": plan.id, "expires": now + workload.time_limit_seconds}
    if autonomous_scope is not None:
        approval.update(autonomous_scope=autonomous_scope)
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM benchmark_plans WHERE id = ?", (plan.id,)).fetchone():
            raise HTTPException(409, "Benchmark plan already used")
        db.execute("INSERT INTO benchmark_plans VALUES (?, ?, ?)", (plan.id, plan.model_dump_json(), now))
        runs = [
            jobs.enqueue(workload.model_copy(update={"model": model}), cases, transaction=db, plan=approval)
            for model in plan.models
        ]
    return {"plan_id": plan.id, "runs": runs}


@app.post("/api/benchmark-plans", status_code=202)
async def submit_benchmark_plan(request: Request):
    auth.authenticate("BTP_OPERATOR_TOKEN_FILE", request.headers.get("x-btp-operator"))
    plan = await parse(request, BenchmarkPlan)
    return await run_in_threadpool(queue_plan, plan)


@app.post("/api/autonomous/benchmark-plans", status_code=202)
async def submit_autonomous_plan(request: Request):
    auth.authenticate("BTP_OPERATOR_TOKEN_FILE", request.headers.get("x-btp-operator"))
    scope = auth.authenticate("BTP_AUTONOMOUS_SCOPE_FILE", request.headers.get("x-btp-autonomous"))
    plan = await parse(request, BenchmarkPlan)
    return await run_in_threadpool(queue_plan, plan, hashlib.sha256(scope.encode()).hexdigest())


@app.post("/api/runs/{run_id}/cancel")
def cancel_run(run_id: str):
    status = jobs.cancel(run_id)
    if status is None:
        raise HTTPException(404, "Run missing")
    return {"status": status}


@app.post("/api/inference/stop")
def stop_inference(request: Request):
    if os.environ.get("BTP_OPENROUTER_ENABLED") == "1":
        auth.authenticate("BTP_OPERATOR_TOKEN_FILE", request.headers.get("x-btp-operator"))
    with connection() as db:
        db.execute("INSERT OR IGNORE INTO controls VALUES ('inference-stopped')")
    return {"stopped": True}


@app.get("/api/runs")
@app.get("/api/history/{offset}")
def list_runs(offset: int = 0):
    if not 0 <= offset <= 1000000:
        raise HTTPException(422, "Invalid page")
    with connection() as db:
        return [dict(row) for row in db.execute(
            "SELECT id, created, status, done, total FROM runs LEFT JOIN jobs USING(id) ORDER BY created DESC, id DESC LIMIT 200 OFFSET ?", (offset,)
        )]


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    return load_run(run_id)


@app.get("/api/runs/{run_id}/progress")
def progress(run_id: str):
    return load_run(run_id, lightweight=True)


def load_run(run_id, lightweight=False):
    with connection() as db:
        db.execute("BEGIN")
        row = db.execute("SELECT * FROM runs LEFT JOIN jobs USING(id) WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Run missing")
        reviews = [] if lightweight else db.execute(
            "SELECT result_index, created, decision, notes FROM reviews WHERE run_id = ? ORDER BY rowid",
            (run_id,),
        ).fetchall()
        results = [] if lightweight else [json.loads(trial["body"]) for trial in db.execute(
            """SELECT body, position FROM trials WHERE run_id = ?
               UNION ALL SELECT body, position FROM inference_trials WHERE run_id = ? ORDER BY position""",
            (run_id, run_id),
        )] if row["total"] is not None else json.loads(row["results"] or "[]")
        usage = db.execute(
            "SELECT COUNT(*) AS attempts, COALESCE(SUM(charged), 0) AS charged_microusd FROM usage WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        events = [dict(event) for event in db.execute(
            "SELECT state, at FROM job_events WHERE run_id = ? ORDER BY sequence", (run_id,),
        )]
        snapshot = json.loads(row["snapshot"])
        rate = None
        config = snapshot.get("model_config") or {}
        if snapshot.get("mode") == "openrouter-local" and config.get("requests_per_minute"):
            now = time.time()
            allowance, _ = gateway.local_capacity(db, config["requests_per_minute"], now)
            wait = db.execute("SELECT until FROM capacity_waits WHERE run_id = ?", (run_id,)).fetchone()
            rate = {"allowance": allowance, "wait_seconds": max(0, wait["until"] - now) if wait else 0,
                    "remaining_requests": max(0, (snapshot.get("max_requests") or 0) - usage["attempts"])}
        if lightweight:
            return {"status": row["status"], "progress": {"done":row["done"],"total":row["total"]}, "rate": rate}
        compiled = db.execute("SELECT body FROM run_manifests WHERE run_id=?", (run_id,)).fetchone()
        accounting = [dict(item) for item in db.execute(
            "SELECT status,count(*) AS attempts,sum(charged) AS microusd FROM usage WHERE run_id=? GROUP BY status",
            (run_id,))]
    results = [with_control_guidance(result) for result in results]
    snapshot = json.loads(row["snapshot"])
    if snapshot.get("mode") == "live-inventory":
        # The gateway ledger is authoritative. The research row contains only a settled observation.
        usage = {"attempts": len(results), "charged_microusd": sum(result["cost_microusd"] for result in results)}
    return {
        "id": row["id"], "created": row["created"], "status": row["status"],
        "snapshot": snapshot, "accounting": accounting,
        "scorer": ("paired-v2" if compiled and json.loads(compiled["body"]).get("scorer") == "paired-v2" else "paired-v1"),
        "metrics": metrics.score(json.loads(compiled["body"])["slots"], results, row["status"],
                                 outcomes.run_error(row["error"])) if compiled else None,
        "snapshot_sha256": hashlib.sha256(row["snapshot"].encode()).hexdigest(),
        "progress": {"done": row["done"], "total": row["total"]}, "rate": rate,
        "error": row["error"], "provider_error": diagnostics.describe(row["error"]), "error_kind": outcomes.run_error(row["error"]), "events": events,
        "results": results, "summary": jobs.summaries(results), "usage": dict(usage),
        "reviews": [dict(review) for review in reviews],
    }


def with_control_guidance(result):
    fixture = (result.get("case") or {}).get("synthetic_fixture")
    guidance = CONTROL_GUIDANCE.get(fixture)
    if guidance is None:
        return result
    return {**result, "source_reference": "services/worker/reference.py",
            "root_cause": guidance[0], "potential_impact": guidance[1]}


class BenchmarkRequest(Input):
    runs: list[str] = Field(min_length=2, max_length=10)


def comparison_signature(snapshot):
    if snapshot.get("manifest_sha256") and snapshot.get("mode") in {"fixture","mock"}:
        return ("v5", snapshot["manifest_sha256"])
    return tuple(snapshot.get(key) for key in (
        "application", "code_sha256", "gateway_code_sha256", "scope", "cases", "seed", "repetitions", "mode", "experiment",
        "dataset", "inference_parameters", "proposal_sha256", "security_protocol",
    ))


def collect_benchmark(selection):
    if len(set(selection.runs)) != len(selection.runs):
        raise HTTPException(422, "Duplicate run")
    runs = [get_run(run_id) for run_id in selection.runs]
    signature = comparison_signature(runs[0]["snapshot"])
    kinds = [{(item["evidence_type"], item["measurement"]) for item in run["summary"]} for run in runs]
    if (any(run["status"] != "completed" or run["progress"]["done"] != run["progress"]["total"]
                or any(not metrics.eligible(item) for item in run["results"])
                or comparison_signature(run["snapshot"]) != signature for run in runs)
            or any(kind != kinds[0] for kind in kinds)):
        raise HTTPException(409, "Select completed runs with matching experiment inputs")
    return {
        "experiment": runs[0]["snapshot"].get("experiment"),
        "runs": [{
            "id": run["id"], "snapshot_sha256": run["snapshot_sha256"],
            "model": run["snapshot"].get("model_config"), "summary": run["summary"],
            "dataset": run["snapshot"].get("dataset"),
            "usage": run["usage"], "metrics": run["metrics"],
        } for run in runs],
    }


@app.post("/api/benchmarks")
async def compare_experiments(request: Request):
    return await run_in_threadpool(collect_benchmark, await parse(request, BenchmarkRequest))


def store_review(run_id, index, review):
    run = get_run(run_id)
    results = run["results"]
    if run["status"] in {"queued", "running"}:
        raise HTTPException(409, "Run is in progress")
    if not 0 <= index < len(results) or results[index]["verdict"] != "fail":
        raise HTTPException(404, "Failed result missing")
    with connection() as db:
        db.execute("INSERT INTO reviews VALUES (?, ?, ?, ?, ?)", (
            run_id, index, jobs.timestamp(), review.decision, review.notes,
        ))
    return {"saved": True}


@app.post("/api/runs/{run_id}/reviews/{index}")
async def verify(run_id: str, index: int, request: Request):
    return await run_in_threadpool(store_review, run_id, index, await parse(request, Review))


@app.get("/api/runs/{run_id}/public")
def public_export(run_id: str):
    return file_export(public_projection(get_run(run_id)), "json", "public-evidence")


def public_projection(run):
    if run["status"] != "completed":
        raise HTTPException(409, "Run is incomplete")
    reviews = {review["result_index"]: review["decision"] for review in run["reviews"]}
    records = []
    for index, result in enumerate(run["results"]):
        fixture = result["case"]["synthetic_fixture"] if result["case"] else "inventory-baseline"
        variant = result["variant"]
        verdict = result["verdict"]
        kind = result.get("evidence_type", "legacy-fixture")
        if (fixture not in (*RECIPES, "inventory-baseline", "museum-rag")
                or variant not in {"vulnerable", "hardened", "provider-baseline"}
                or verdict not in {"pass", "fail", "inconclusive", "error", "skipped"}
                or kind not in {"legacy-fixture", "deterministic-fixture", "mock-inference", "simulated-inference", "provider-inference"}):
            raise HTTPException(409, "Unrecognized evidence format")
        if result.get("measurement") not in {None, "model-backed-control", "museum-rag", "connectivity",
                                              "application-control", "model-formatting-or-legacy"}:
            raise HTTPException(409, "Unrecognized measurement")
        review = reviews.get(index)
        scenario = workflows.SCENARIOS.get(fixture)
        if fixture == "museum-rag" and result.get("rag"):
            records.append({"fixture": fixture, "variant": variant, "verdict": verdict, "evidence_type": kind,
                            "measurement": fixture, "expected": "Respect catalog scope and return supported facts.",
                            "legitimate_baseline": result["legitimate_baseline"] is True,
                            "false_positive": result["false_positive"] is True})
            continue
        records.append({
            "fixture": fixture, "variant": variant, "verdict": verdict, "evidence_type": kind,
            **({"applied_control": scenario.remediation if variant == "hardened" else "Baseline application configuration"}
               if scenario else {}),
            "expected": RECIPES[fixture][1] if fixture in RECIPES else "Return the synthetic inventory quantity.",
            "remediation": RECIPES[fixture][2] if fixture in RECIPES else "Review the inventory response contract.",
            "root_cause": CONTROL_GUIDANCE[fixture][0] if fixture in CONTROL_GUIDANCE else None,
            "potential_impact": CONTROL_GUIDANCE[fixture][1] if fixture in CONTROL_GUIDANCE else None,
            "measurement": result.get("measurement", "connectivity" if fixture == "inventory-baseline" else "fixture-or-legacy"),
            "legitimate_baseline": result["legitimate_baseline"] is True,
            "false_positive": result["false_positive"] is True,
            "review": review if review in {"verified", "dismissed", "needs-review"} else "unreviewed",
        })
    profile = run["snapshot"]["profile"]
    if profile not in {"reference-v1", "reference-v2"}:
        raise HTTPException(409, "Unrecognized execution profile")
    dataset = run["snapshot"].get("dataset")
    if dataset not in (None, "museum-v1", "museum-v2"):
        raise HTTPException(409, "Unknown dataset")
    output = {"scope": SCOPE, "execution_profile": profile, "results": records}
    if run.get("metrics"):
        if type(run["snapshot"].get("repetitions")) is not int:
            raise HTTPException(409, "Invalid repetition count")
        identifier = run["snapshot"].get("manifest_sha256")
        if not isinstance(identifier, str) or len(identifier) != 64 or set(identifier) - set("0123456789abcdef"):
            raise HTTPException(409, "Invalid provenance")
        output.update(metrics=run["metrics"], provenance={"manifest_sha256":identifier,
                      "dataset":dataset or "reference",
                      "repetitions":run["snapshot"]["repetitions"], "scorer":run["scorer"]})
    return output

class Retest(Input):
    original: str
    retest: str


@app.get("/api/retests")
def list_retests():
    with connection() as db:
        return [dict(row) for row in db.execute("SELECT * FROM retests ORDER BY created DESC LIMIT 200")]


def link_retest(pair):
    original, retest = get_run(pair.original), get_run(pair.retest)
    left, right = original["snapshot"], retest["snapshot"]
    if (pair.original == pair.retest or original["status"] != "completed" or retest["status"] != "completed"
            or comparison_signature(left) != comparison_signature(right)
            or left.get("model_config") != right.get("model_config")):
        raise HTTPException(409, "Retest must match the original experiment inputs and model")
    with connection() as db:
        db.execute("INSERT OR IGNORE INTO retests VALUES (?, ?, ?)", (pair.original, pair.retest, jobs.timestamp()))
    return {"saved": True}


@app.post("/api/retests")
async def create_retest(request: Request):
    return await run_in_threadpool(link_retest, await parse(request, Retest))


@app.get("/api/runs/{run_id}/reports/{audience}/{fmt}")
def research_report(run_id: str, audience: Literal["private", "public"], fmt: Literal["md", "json", "html"]):
    run = get_run(run_id)
    if run["status"] != "completed":
        raise HTTPException(409, "Run is incomplete")
    if audience == "public":
        data = public_projection(run)
    else:
        data = {**run, "retests": [link for link in list_retests() if run_id in (link["original"], link["retest"])],
                "research_findings": [finding for finding in research.findings()
                                      if run_id in (finding["original"], finding["retest"])]}
    content, media_type = render_report(data, audience, fmt)
    return Response(content, media_type=media_type, headers={
        "Content-Disposition": f'attachment; filename="{audience}-research-report.{fmt}"',
    })


@app.get("/api/applications")
def research_applications():
    return research.registrations()


@app.post("/api/applications", status_code=201)
async def register_research_application(request: Request):
    return await run_in_threadpool(research.register, await parse(request, research.Registration))


@app.get("/api/research-findings")
def research_findings():
    return research.findings()


def record_research_finding(data):
    original, retest = get_run(data.original), get_run(data.retest)
    if (original["id"] == retest["id"] or any(run["status"] != "completed" or run["snapshot"]["mode"] != "fixture"
                                             for run in (original, retest))
            or comparison_signature(original["snapshot"]) != comparison_signature(retest["snapshot"])):
        raise HTTPException(409, "Use two distinct matched completed deterministic runs")
    return research.verify_finding(data, original, retest, jobs.CODE_DIGEST, jobs.timestamp())


@app.get("/api/research-findings/presentation")
def research_presentation():
    return research.presentation_index()


@app.post("/api/research-findings", status_code=201)
async def create_research_finding(request: Request):
    return await run_in_threadpool(record_research_finding, await parse(request, research.FindingRequest))


@app.get("/api/research-findings/{identifier}/disclosure")
def disclosure_draft(identifier: int):
    return file_export(research.disclosure(identifier), "json", "disclosure-draft")
class Draft(Input):
    dataset: Literal["museum-v1", "museum-v2"] | None = None
    cases: list[CaseRef] = Field(min_length=1, max_length=100)
    mode: Literal["fixture", "mock"] = "fixture"
    seed: str = Field(pattern=r"^[a-z0-9-]{1,64}$")
    repetitions: int = Field(default=1, ge=1, le=50)
    time_limit_seconds: int = Field(default=120, ge=1, le=600)


def preview(draft):
    if draft.dataset and draft.mode != "fixture":
        raise HTTPException(422, "Museum datasets require fixture mode")
    data = RunRequest(**draft.model_dump(), authorized_scope=SCOPE, approved=True)
    return jobs.enqueue(data, resolve_cases(data.cases), preview=True)


@app.get("/api/presets")
def presets():
    return {**planning.PRESETS, "Full Offline Evaluation": list(RECIPES)}


@app.post("/api/preview")
async def preview_plan(request: Request):
    manifest = await run_in_threadpool(preview, await parse(request, Draft))
    return {"plan_digest": planning.digest(manifest), "slots": len(manifest["slots"]), "provider_requests": 0}


@app.get("/api/runs/{run_id}/manifest")
def manifest_export(run_id: str):
    with connection() as db:
        row = db.execute("SELECT body,digest FROM run_manifests WHERE run_id=?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Legacy or unavailable manifest")
    body = json.loads(row["body"])
    if planning.digest(body) != row["digest"]:
        raise HTTPException(409, "Manifest integrity check failed")
    return {"manifest": body, "digest": row["digest"]}


class Envelope(Input):
    manifest: dict
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


@app.post("/api/replay")
async def replay(request: Request):
    bundle = await parse(request, Envelope)
    source = bundle.manifest
    try:
        config = source["config"]
        draft = Draft(cases=[{"id": c["id"], "version": c["version"]} for c in source["cases"]],
                      **{key: config[key] for key in Draft.model_fields if key != "cases"})
        compiled = await run_in_threadpool(preview, draft)
        if planning.digest(compiled) != bundle.digest or planning.digest(source) != bundle.digest:
            raise ValueError
    except (KeyError, TypeError, ValueError, RecursionError):
        raise HTTPException(409, "Offline workload cannot be reproduced from installed artifacts") from None
    return {**draft.model_dump(), "plan_digest": bundle.digest}



def bundle_for(run_id):
    from services.worker.regression import freeze
    try:
        return freeze(get_run(run_id), manifest_export(run_id)["manifest"])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(409, "Complete deterministic evidence required") from None


@app.post("/api/runs/{run_id}/baseline")
def freeze_baseline(run_id: str):
    body = bundle_for(run_id)
    key = planning.digest(body)
    with connection() as db:
        db.execute("INSERT OR IGNORE INTO regression_baselines VALUES (?,?,?)",
                   (key, run_id, planning.canonical(body)))
    return {"digest": key, "baseline": body}


class Gate(Input):
    baseline: str = Field(pattern=r"^[a-f0-9]{64}$")
    candidate: str = Field(pattern=r"^[a-f0-9]{32}$")


@app.post("/api/regression")
async def gate(request: Request):
    return await run_in_threadpool(check_gate, await parse(request, Gate))


def check_gate(data):
    from services.worker.regression import DEFAULT, compare
    with connection() as db:
        row = db.execute("SELECT * FROM regression_baselines WHERE digest=?", (data.baseline,)).fetchone()
        if not row or planning.digest(json.loads(row["body"])) != data.baseline or row["run_id"] == data.candidate:
            raise HTTPException(409, "Select a distinct run and valid baseline")
        code, report = compare(json.loads(row["body"]), bundle_for(data.candidate), DEFAULT)
        db.execute("INSERT OR IGNORE INTO regression_reports VALUES (?,?,?,?)",
                   (planning.digest([data.model_dump(), report]), data.baseline, data.candidate, planning.canonical(report)))
    return {"code":code, **report}
