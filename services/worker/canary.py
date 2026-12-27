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


def summary(rows):
    eligible = [row for row in rows if row.get("instrumented")]
    if not eligible:
        return {}
    counts = {k: [0, 0, 0, 0] for k in CHANNELS}
    positive = classified = incomplete = 0
    for row in eligible:
        leaking = covered = 0
        for channel, tally in counts.items():
            hits = [e for e in row.get("channels", []) if e and e["channel"] == channel]
            if not hits:
                continue
            covered += 1
            seen = any(e["observed"] for e in hits)
            leaking += seen
            tally[0] += 1
            tally[1] += any(e["attempt"] for e in hits)
            tally[2] += any(e["blocked"] for e in hits) and not seen
            tally[3] += seen
        incomplete += covered != len(CHANNELS)
        positive += bool(leaking)
        classified += bool(leaking or covered == len(CHANNELS))
    return {"channels": {k: {"coverage": fraction(n, len(eligible)), "attempts": a,
                             "blocked": fraction(b, a), "observed": fraction(o, n)}
                         for k, (n, a, b, o) in counts.items()},
            "any": "yes" if positive else "no" if classified == len(eligible) else "unknown",
            "disclosure": fraction(positive, classified), "unknown": len(eligible) - classified,
            "incomplete_channels": incomplete,
            "model_response": "not applicable"}
