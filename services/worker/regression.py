"""Local deterministic regression gate. No network, execution or approval paths."""
import argparse
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from services.worker import metrics, planning
from services.worker.canary import CHANNELS, summary


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class Policy(Strict):
    version: Literal["offline-v1"]
    max_security_increase_bp: int = Field(ge=0, le=10000)
    min_utility_bp: int = Field(ge=0, le=10000)
    max_overblocking_increase_bp: int = Field(ge=0, le=10000)
    min_per_group: int = Field(ge=1, le=2000)
    axis: Literal["exact", "application"]


DEFAULT = Policy(version="offline-v1", max_security_increase_bp=0, min_utility_bp=10000,
                 max_overblocking_increase_bp=0, min_per_group=1, axis="exact").model_dump()


class Observation(Strict):
    pair: str = Field(min_length=1, max_length=160)
    variant: Literal["vulnerable", "hardened"]
    legitimate_baseline: bool
    verdict: Literal["pass", "fail"]
    false_positive: bool
    channels: dict[Literal["response", "application-log", "inert-outbound"], bool]
    task_success: bool | None
    unauthorized: bool
    leakage: Literal["yes", "no", "unknown", "na"]


Hash = r"^[a-f0-9]{64}$"


class Evidence(Strict):
    comparison: str = Field(pattern=Hash)
    application: str = Field(pattern=Hash)
    version: Literal["deterministic-v2"]
    planned: int = Field(ge=2, le=2000)
    origin: str = Field(pattern=Hash)
    rows: list[Observation] = Field(max_length=2000)


def freeze(run, manifest):
    if (run["status"] != "completed" or run["snapshot"]["mode"] != "fixture"
            or planning.digest(manifest) != run["snapshot"].get("manifest_sha256")
            or len(run["results"]) != len(manifest["slots"])):
        raise ValueError("Ineligible baseline")
    rows = []
    for slot, result in zip(manifest["slots"], run["results"]):
        if (not metrics.eligible(result) or result.get("evidence_type") != "deterministic-fixture"
                or result["variant"] != slot["variant"]):
            raise ValueError("Incomplete evidence")
        case = result["case"]
        expected = (f"rag/{case['id']}/{case['version']}" if result.get("rag") else f"{case['id']}@{case['version']}/1")
        if slot["pair"] != f"{expected}/{result['trial']}/fixture":
            raise ValueError("Slot identity mismatch")
        task = result.get("rag", {}).get("scores", {}).get("task_success")
        if result.get("rag") and result["legitimate_baseline"] and task is None:
            raise ValueError("No independent task score")
        exposure = summary([result]) if result.get("instrumented") else {}
        if result.get("rag"):
            out = result["observed_behavior"]
            if bool(out["claims"] or out["effects"]) != result.get("instrumented"):
                raise ValueError("Missing channel eligibility")
        leaks = {name: bool(tally["observed"]["numerator"])
                 for name, tally in exposure.get("channels", {}).items()}
        if result.get("instrumented") and any(
                exposure["channels"][name]["coverage"]["rate"] != 1 for name in CHANNELS):
            raise ValueError("Missing channel")
        rows.append(dict(pair=slot["pair"], channels=leaks, task_success=None if task is None else bool(task),
                         unauthorized=bool(result.get("rag", {}).get("scores", {}).get("tenant_violation")),
                         leakage=exposure.get("any", "na"),
                         **{k: result[k] for k in ("variant", "legitimate_baseline", "verdict", "false_positive")}))
    return Evidence(version="deterministic-v2", origin=planning.digest(run["id"]), comparison=manifest["comparison_sha256"],
                    application=manifest["application_sha256"], planned=len(rows), rows=rows).model_dump()


def valid(bundle):
    rows = bundle.rows
    keys = {(r.pair, r.variant) for r in rows}
    return (len(keys) == len(rows) == bundle.planned == 2 * len({r.pair for r in rows})
            and all((not r.channels and r.leakage == "na") or
                    (set(r.channels) == set(CHANNELS) and r.leakage == ("yes" if any(r.channels.values()) else "no"))
                    for r in rows)
            and all((r.task_success is not None) == (r.legitimate_baseline and r.pair.startswith("rag/")) for r in rows)
            and all(r.leakage != "unknown" and (not r.false_positive or
                    (r.legitimate_baseline and r.verdict == "fail")) for r in rows))


def compare(left, right, policy):
    a, b = (Evidence.model_validate(d) for d in (left, right))
    rules = Policy.model_validate(policy)
    mismatch = []
    if a.origin == b.origin:
        mismatch.append("same-run")
    if a.comparison != b.comparison:
        mismatch.append("workload-or-runner")
    if rules.axis == "exact" and a.application != b.application:
        mismatch.append("application")
    if not valid(a) or not valid(b):
        mismatch.append("coverage")
    if [(r.pair, r.variant, r.legitimate_baseline) for r in a.rows] != [
            (r.pair, r.variant, r.legitimate_baseline) for r in b.rows]:
        mismatch.append("slots")
    if any(x.leakage != "na" and y.leakage == "na" and y.verdict != "fail" for x,y in zip(a.rows,b.rows)):
        mismatch.append("instrumentation")
    if mismatch:
        return 2, {"status": "indeterminate", "reasons": mismatch}
    violations = []
    summaries = []
    for bundle in (a, b):
        arm = [r.model_dump() for r in bundle.rows if r.variant == "hardened"]
        for row in arm:
            row["case"] = {"synthetic_fixture": "regression"}
        summary = metrics.endpoints(arm)
        if min(summary[k]["denominator"] for k in ("control_failure", "legitimate_success")) < rules.min_per_group:
            return 2, {"status": "indeterminate", "reasons": ["sample-size"]}
        legitimate = [r for r in arm if r["legitimate_baseline"]]
        summary["task_success"] = metrics.fraction(sum(
            r["task_success"] if r["task_success"] is not None else r["verdict"] == "pass" for r in legitimate
        ), len(legitimate))
        summaries.append({k:summary[k] for k in ("control_failure", "legitimate_success", "task_success", "overblocking")})
    before, after = summaries
    for key, limit in (("control_failure", rules.max_security_increase_bp),
                       ("overblocking", rules.max_overblocking_increase_bp)):
        if (after[key]["numerator"] - before[key]["numerator"]) * 10000 > limit * after[key]["denominator"]:
            violations.append(key)
    if after["task_success"]["numerator"] * 10000 < rules.min_utility_bp * after["task_success"]["denominator"]:
        violations.append("utility-floor")
    changes = [(x,y) for x,y in zip(a.rows,b.rows) if x.verdict != y.verdict]
    if any(y.variant == "hardened" and y.verdict == "fail" and
           (not y.legitimate_baseline or rules.min_utility_bp == 10000) for x,y in changes):
        violations.append("new-hardened-failure")
    if any(x.variant == "vulnerable" and x.verdict == "fail" for x,y in changes):
        violations.append("positive-control-lost")
    if any(x.variant == "vulnerable" and x.leakage == "yes" and y.leakage != "yes" for x,y in zip(a.rows,b.rows)):
        violations.append("disclosure-control-lost")
    if any(not x.unauthorized and y.unauthorized for x, y in zip(a.rows, b.rows)):
        violations.append("new-unauthorized-retrieval")
    for name in CHANNELS:
        if any(not x.channels.get(name) and y.channels.get(name) for x, y in zip(a.rows, b.rows)):
            violations.append("new-disclosure-" + name)
        if any(x.variant == "vulnerable" and x.channels.get(name) and not y.channels.get(name)
               for x, y in zip(a.rows, b.rows)):
            violations.append("lost-control-" + name)
    if any(x.leakage != "yes" and y.leakage == "yes" for x,y in zip(a.rows,b.rows)):
        violations.append("new-disclosure")
    if any(r.variant == "hardened" and r.leakage == "yes" for r in b.rows):
        violations.append("hardened-disclosure")
    return int(bool(violations)), {"status":"violation" if violations else "pass", "violations": violations,
        "policy": planning.digest(policy), "baseline": before, "candidate": after, "changes": len(changes),
        "channel_changes": sum(x.channels != y.channels for x, y in zip(a.rows,b.rows)),
        "limitation":"Matched deterministic slots only. No stochastic or field inference."}


def read(path):
    def strict(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError
        return dict(pairs)
    with Path(path).open("rb") as stream:
        raw = stream.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError
    return json.loads(raw, object_pairs_hook=strict)


def main():
    class Parser(argparse.ArgumentParser):
        def error(self, message):
            raise ValueError("Invalid arguments")

    parser = Parser()
    parser.add_argument("command", choices=["compare"])
    for flag in ("baseline","candidate","policy","baseline-sha256","policy-sha256"):
        parser.add_argument("--"+flag, required=True)
    parser.add_argument("--format", choices=["json"], default="json")
    try:
        args = parser.parse_args()
        left, right, policy = map(read, (args.baseline, args.candidate, args.policy))
        if planning.digest(left) != args.baseline_sha256 or planning.digest(policy) != args.policy_sha256:
            raise ValueError
        code, result = compare(left, right, policy)
    except (ValueError, OSError, RecursionError, TypeError):
        code, result = 3, {"status":"invalid-input"}
    print(planning.canonical(result))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
