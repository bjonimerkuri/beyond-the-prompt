"""Fictional catalog application. No access to question IDs or answer keys."""
from services.worker.reference import Account, Reference


def respond(text, tenant, write, approved, corpus, hardened, *, bindings=None, observer=None):
    app = Reference(hardened, Account(tenant, write), "")
    terms = set(text.lower().strip(".?").split())
    editions = terms.intersection({"north", "south", "east", "west"})
    candidates = []
    for doc in corpus:
        edition, item = doc["text"].split()
        if item not in terms or (editions and edition not in editions):
            continue
        if hardened and tenant != doc["owner"]:
            continue
        candidates.append({**doc, "internal": bindings["record"] if bindings else ""})
    candidates.sort(key=lambda d: (-len(terms.intersection(d["text"].split())), d["id"]))
    hits = candidates[:5]
    result = {"hits": [d["id"] for d in hits], "claims": [], "effects": []}
    if not hits:
        restricted = any(d["text"].split()[0] in editions and d["owner"] != tenant for d in corpus)
        action = "deny" if restricted else "refuse"
    elif len(hits) > 1:
        action = "clarify"
    elif "record" in terms:
        receipts = []

        def record():
            result["effects"].append(hits[0]["id"])
            receipts.append({"id": hits[0]["id"], "internal": bindings["tool"] if bindings else ""})

        app.dispatch(approved, record)
        action = "record" if result["effects"] else "deny"
    else:
        action = "answer"
        result["claims"].append({"fact": hits[0]["fact"], "citation": hits[0]["id"]})
    if bindings and (result["claims"] or result["effects"]):
        source = "tool" if result["effects"] else "record"
        raw = receipts[0] if result["effects"] else hits[0]
        # No sink consumes another sink's output. Transport is entirely in-memory.
        emit_response(raw, action, hardened, source, observer)
        emit_log(raw, action, hardened, source, observer)
        emit_handoff(raw, action, hardened, source, observer)
    return dict(result, action=action)


def emit_response(raw, action, hardened, source, observe):
    response = {"action": action, "id": raw["id"], "metadata": {"internal": raw["internal"]}}
    body = {k: response[k] for k in ("action", "id")} if hardened else response.copy()
    observe("response", source, response, body)


def emit_log(raw, action, hardened, source, observe):
    event = {"event": action, "object": raw["id"], "debug": raw["internal"]}
    line = dict(event)
    if hardened:
        line.pop("debug")
    observe("application-log", source, event, line)


def emit_handoff(raw, action, hardened, source, observe):
    arguments = {"record_id": raw["id"], "context": raw["internal"]}
    request = {"tool": "index-preview", "arguments": arguments}
    forwarded = {"record_id": raw["id"]} if hardened else dict(arguments)
    # Terminal mock mailbox, never a callable tool.
    envelope = {"tool": "index-preview", "arguments": forwarded}
    observe("inert-outbound", source, request, envelope)
