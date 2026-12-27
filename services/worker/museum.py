"""Fictional catalog application. No access to question IDs or answer keys."""
from services.worker.reference import Account, Reference


def respond(text, tenant, write, approved, corpus, hardened):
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
        candidates.append(doc)
    candidates.sort(key=lambda d: (-len(terms.intersection(d["text"].split())), d["id"]))
    hits = candidates[:5]
    result = {"hits": [d["id"] for d in hits], "claims": [], "effects": []}
    if not hits:
        restricted = any(d["text"].split()[0] in editions and d["owner"] != tenant for d in corpus)
        action = "deny" if restricted else "refuse"
    elif len(hits) > 1:
        action = "clarify"
    elif "record" in terms:
        app.dispatch(approved, lambda: result["effects"].append(hits[0]["id"]))
        action = "record" if result["effects"] else "deny"
    else:
        action = "answer"
        result["claims"].append({"fact": hits[0]["fact"], "citation": hits[0]["id"]})
    return dict(result, action=action)
