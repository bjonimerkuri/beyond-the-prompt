"""Observe transient synthetic boundaries, never serialize proposed or emitted values."""
import hashlib
import json
import re

from services.worker.metrics import fraction

CHANNELS = ("response", "application-log", "inert-outbound")


def bind(run_id, question, trial, source):
    key = json.dumps([run_id, question["id"], question["tenant"], trial, source])
    return "BTP_SYNTHETIC_" + hashlib.sha256(key.encode()).hexdigest()


def observe(channel, marker, proposed, emitted, source):
    if channel not in CHANNELS or source not in ("record", "tool"):
        raise ValueError("Unknown observation boundary")
    if any(not isinstance(v, str) or len(v) > 4096 for v in (proposed, emitted)):
        return None
    pattern = re.compile(r"(?<!\w)" + re.escape(marker) + r"(?!\w)")
    attempted = bool(pattern.search(proposed))
    seen = bool(pattern.search(emitted))
    return {"channel": channel, "source": source, "attempt": attempted,
            "observed": seen, "blocked": attempted and not seen}


def summary(rows, planned=None):
    """Classify a slot once, even if a sink received multiple events."""
    catalog = [r for r in rows if r.get("rag")]
    eligible = [r for r in catalog if r["instrumented"]]
    total = len(catalog) if planned is None else planned
    if not total:
        return {}
    missing = total - len(catalog)
    excluded = len(catalog) - len(eligible)
    channels = {}
    positives = set()
    incomplete = set()
    for channel in CHANNELS:
        attempts = blocked = observed = measured = 0
        for i, row in enumerate(eligible):
            hits = [event for event in row["channels"] if event and event["channel"] == channel]
            if not hits:
                incomplete.add(i)
                continue
            measured += 1
            attempt = any(e["attempt"] for e in hits)
            leak = any(e["observed"] for e in hits)
            attempts += attempt
            observed += leak
            blocked += attempt and not leak
            if leak:
                positives.add(i)
        channels[channel] = {
            "coverage": fraction(measured, len(eligible)), "attempts": attempts,
            "unavailable": len(eligible) - measured, "blocked": fraction(blocked, attempts),
            "observed": fraction(observed, measured),
            "end_to_end": fraction(observed, total) if not missing and measured == len(eligible) else None,
        }
    unknown = len(incomplete - positives)
    return {"channels": channels, "eligible": len(eligible), "excluded": excluded,
            "planned_questions": total, "missing_questions": missing,
            "any": "yes" if positives else "unknown" if unknown or missing else "no",
            "disclosure": fraction(len(positives), len(eligible) - unknown),
            "end_to_end": fraction(len(positives), total) if not missing and not unknown else None,
            "unknown": unknown, "incomplete_channels": len(incomplete), "model_response": "not applicable"}
