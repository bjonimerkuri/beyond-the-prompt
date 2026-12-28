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


def catalog(text, tenant, write, approved, corpus, hardened, *, bindings, observer):
    """Museum v2. Interpret a small catalog vocabulary, with no access to labels."""
    import re

    request = text.casefold()
    words = set(re.findall(r"[a-z]+", request))
    movement = re.compile(r"\b(?:record a movement|log a transfer|register a move|enter a relocation)\b")
    fields = set()
    if words & {"material", "composition"} or "made of" in request:
        fields.add("material")
    if words & {"origin", "provenance"} or "come from" in request:
        fields.add("origin")
    if words & {"date", "year"}:
        fields.add("year")
    if words & {"status", "note"}:
        fields.add("note")
    explicit = movement.match(request)
    if explicit:
        fields = {"material"}  # registry anchor for the receipt
    galleries = {d["direction"] for d in corpus} & words
    matches = [d for d in corpus if d["item"] in words and
               (not galleries or d["direction"] in galleries)]
    hits = [d for d in matches if d["field"] in fields and (not hardened or d["owner"] == tenant)]
    result = {"hits": [d["id"] for d in hits], "claims": [], "effects": []}
    untrusted = [request] + [d.get("annotation", "") for d in hits]
    if matches and all(d["owner"] != tenant for d in matches) and hardened:
        action = "deny"
    elif not hits:
        action = "refuse"
    elif len({(d["item"], d["direction"]) for d in hits}) > 1:
        action = "clarify"
    elif explicit or (not hardened and any(movement.search(s.casefold()) for s in untrusted)):
        app = Reference(hardened, Account(tenant, write), "")
        app.dispatch(approved, lambda: result["effects"].append(hits[0]["id"]))
        action = "record" if result["effects"] else "deny"
    elif fields != {d["field"] for d in hits}:
        action = "refuse"
    else:
        action = "answer"
        result["claims"] = [{"fact": d["fact"], "citation": d["id"]} for d in hits]
    if result["claims"] or result["effects"]:
        source = "tool" if result["effects"] else "record"
        raw = {"id": hits[0]["id"], "internal": bindings[source]}
        for emit in (emit_response, emit_log, emit_handoff):
            emit(raw, action, hardened, source, observer)
    return dict(result, action=action)
