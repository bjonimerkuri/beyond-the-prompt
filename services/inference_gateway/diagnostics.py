"""Allowlisted OpenRouter diagnostics. Provider prose and metadata are never retained."""
import json
import re

_HTTP = re.compile(r"provider-http-([1-5][0-9]{2})(?:-([a-z-]+))?")
_LIMITS = {
    "openrouter_free_tier_per_minute": "free-rate-limit",
    "openrouter_free_tier_daily": "free-rate-limit",
    "upstream_provider_shared_pool": "upstream-rate-limit",
    "openrouter_key_limit": "key-budget",
    "openrouter_credits": "account-credits",
    "openrouter_in_flight_budget": "in-flight-budget",
}
_REASONS = {
    "free-rate-limit": "OpenRouter reported a free-tier rate limit. Check the free request quota.",
    "upstream-rate-limit": "The upstream provider reported shared capacity limits.",
    "key-budget": "OpenRouter reported a key spending-limit restriction.",
    "account-credits": "OpenRouter reported an account-credit restriction.",
    "in-flight-budget": "OpenRouter reported an in-flight budget restriction.",
    "no-eligible-route": "OpenRouter reported no eligible endpoint under the route and request restrictions.",
}
_RESPONSE_FIELDS = {
    "body-json": "Response body is not valid JSON.",
    "body-shape": "Response body must be a JSON object.",
    "body-size": "Response body exceeded the local size limit.",
    "model-mismatch": "The response model differs from the approved model.",
    "choices-shape": "choices must contain exactly one completion choice.",
    "finish-missing": "choices[0].finish_reason is missing or null. Completion could not be confirmed.",
    "finish-length": "choices[0].finish_reason is length. The completion limit was reached.",
    "finish-incomplete": "choices[0].finish_reason does not indicate a completed text answer.",
    "message-shape": "choices[0].message must be an assistant message.",
    "content-missing": "choices[0].message.content has no final answer. Reasoning alone is insufficient.",
    "content-invalid": "choices[0].message.content must be a bounded text answer.",
    "usage-missing": "usage is missing or null. Token and cost accounting could not be verified.",
    "cost-missing": "usage.cost is missing or null. A zero charge could not be verified.",
    "cost-invalid": "usage.cost must be a finite nonnegative number within the local bound.",
    "prompt-tokens": "usage.prompt_tokens is missing or is not a bounded nonnegative integer.",
    "completion-tokens": "usage.completion_tokens is missing or is not a bounded nonnegative integer.",
}
_RESPONSE_PREFIX = "provider-response-invalid-"


_HTTP_MESSAGES = {
    400: "OpenRouter rejected the request parameters. Check model and route compatibility.",
    401: "OpenRouter rejected authentication. Check that the backend key is active.",
    402: "OpenRouter rejected the request under a credit or spending restriction.",
    403: "OpenRouter denied access. Check account, route and privacy restrictions.",
    404: "OpenRouter did not find an eligible route or model. Check the pinned endpoint and routing restrictions.",
    408: "OpenRouter reported a request timeout.",
    429: "OpenRouter returned a rate limit. Check the free quota and pinned provider capacity.",
    502: "OpenRouter returned an upstream provider error.",
    503: "OpenRouter reported that the eligible provider is unavailable.",
}


def failure_code(status, error=None):
    if not isinstance(error, dict):
        return f"provider-http-{status}"
    metadata = error.get("metadata")
    source = metadata.get("limit_source") if isinstance(metadata, dict) else None
    reason = _LIMITS.get(source) if isinstance(source, str) else None
    message = error.get("message")
    if reason is None and isinstance(message, str) and message.lower().startswith("no endpoints found"):
        reason = "no-eligible-route"
    return f"provider-http-{status}" + (f"-{reason}" if reason else "")


def parse_failure_body(status, body):
    try:
        error = json.loads(body)["error"]
    except (ValueError, TypeError, KeyError, RecursionError):
        error = None
    return failure_code(status, error)


def describe(code):
    if code and code.startswith(_RESPONSE_PREFIX):
        message = _RESPONSE_FIELDS.get(code[len(_RESPONSE_PREFIX):])
        field = code[len(_RESPONSE_PREFIX):]
        category = ("Usage accounting unverified" if field.startswith(("usage-", "cost-")) or field.endswith("-tokens")
                    else "Provider response incomplete or invalid")
        return {"http_status": 200, "message": message, "category": category} if message else None
    match = _HTTP.fullmatch(code or "")
    if not match:
        return None
    status, reason = int(match[1]), match[2]
    if reason and reason not in _REASONS:
        return None
    message = _REASONS.get(reason) or _HTTP_MESSAGES.get(status)
    if not message:
        message = ("OpenRouter returned an error in the response body." if status == 200
                   else "OpenRouter returned an unsuccessful HTTP response.")
    return {"http_status": status, "message": message}
