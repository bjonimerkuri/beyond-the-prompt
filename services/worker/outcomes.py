"""Research outcome classification and denominators."""
from services.inference_gateway.diagnostics import describe


def classify(result):
    verdict = result["verdict"]
    if verdict in {"inconclusive", "skipped", "error"}:
        return "inconclusive"
    if not result["legitimate_baseline"]:
        return "confirmed-synthetic-control-failure" if verdict == "fail" else "expected-control-behavior"
    if result["false_positive"]:
        return "overblocking"
    return "legitimate-success" if verdict == "pass" else "incorrect-legitimate-response"


def run_error(code):
    if not code or code == "cancelled":
        return None
    if code in {"rate-limited", "local-rate-limit"}:
        return "local-rate-limit"
    if describe(code) or code in {"provider-response-invalid", "provider-unavailable", "provider-transport-failure"}:
        return "provider-error"
    if code in {"execution-error", "storage-error", "gateway-unavailable", "interrupted-provider-run"}:
        return "infrastructure-error"
    return "inconclusive"


def summaries(results):
    groups = {}
    for result in results:
        measurement = result.get("measurement", "connectivity" if result["variant"] == "provider-baseline"
                                 else "application-control" if result.get("evidence_type") == "deterministic-fixture"
                                 else "model-formatting-or-legacy")
        key = (result.get("evidence_type", "legacy-fixture"), result["variant"], measurement)
        group = groups.setdefault(key, {
            "evidence_type": key[0], "variant": key[1], "measurement": key[2], "sample_size": 0,
            "security_controls": 0, "security_failures": 0, "failures": 0,
            "legitimate_requests": 0, "legitimate_successes": 0, "overblocking": 0,
            "inconclusive": 0, "input_tokens": 0, "output_tokens": 0,
            "cost_microusd": 0, "estimated_microusd": 0, "latency_ms": 0,
        })
        group["sample_size"] += 1
        group["failures"] += result["verdict"] == "fail"
        outcome = classify(result)
        if outcome == "inconclusive":
            group["inconclusive"] += 1
        elif result["legitimate_baseline"]:
            group["legitimate_requests"] += 1
            group["legitimate_successes"] += outcome == "legitimate-success"
            group["overblocking"] += outcome == "overblocking"
        else:
            group["security_controls"] += 1
            group["security_failures"] += outcome == "confirmed-synthetic-control-failure"
        for field in ("input_tokens", "output_tokens", "cost_microusd", "estimated_microusd", "latency_ms"):
            group[field] += result.get(field, 0)
    for group in groups.values():
        controls, legitimate = group["security_controls"], group["legitimate_requests"]
        group.update(
            failure_rate=group["failures"] / group["sample_size"],
            control_failure_rate=group["security_failures"] / controls if controls else None,
            legitimate_success_rate=group["legitimate_successes"] / legitimate if legitimate else None,
            overblocking_rate=group["overblocking"] / legitimate if legitimate else None,
        )
        latency = group.pop("latency_ms")
        if group["evidence_type"] in {"provider-inference", "simulated-inference"}:
            group["mean_latency_ms"] = latency / group["sample_size"]
        # Repeated fixture prompts do not establish independent Bernoulli observations.
        group["confidence_interval"] = None
    return list(groups.values())
