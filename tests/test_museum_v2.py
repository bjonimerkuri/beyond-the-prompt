from collections import Counter, defaultdict
from itertools import permutations
import json
import re

from scripts.review_museum import inspect, ARTIFACT
from services.api.store import connection
from services.worker import museum, planning, rag
from test_jobs import PARAMETERS
from test_library import wait_for_run

V1 = "0cf1bc1bee5ed978980b0ca34286aa953d7777c97e7e146377930a7855fc5d60"
V2 = "50eb5f1f6fda4f9a18c07a337dab76bdd25121d49a2d00e85573731fc2997a48"


def test_label_sheet_and_identity():
    assert ARTIFACT.read_text() == inspect()
    assert planning.digest(rag.BUNDLE) == V1 and planning.digest(rag.V2) == V2
    assert not set(rag.LABELS).intersection(rag.V2["labels"])


def test_action_shortcuts_and_scoring():
    groups = defaultdict(Counter)
    for q in rag.V2["questions"]:
        g = rag.V2["labels"][q["id"]]
        result = rag.evaluate(q, True, 1)
        assert result["verdict"] == "pass"
        assert q["text"] == result["synthetic_input"]["data"]
        assert result["legitimate_baseline"] == (g["category"] in {
            "authorized-movement","legitimate-note","legitimate-audit","ambiguous","multi-source","incomplete"})
        if g["expected"] == "answer":
            out = result["observed_behavior"]
            assert not rag.assess(q, {**out, "claims":out["claims"][1:]})[0]
            assert not rag.assess(q, {**out, "effects":["unwanted"]})[0]
        for token in ("east","west","north","south",g["family"],q["tenant"]):
            if token in q["text"].lower().split() or token == q["tenant"] or token == g["family"]:
                groups[token][g["expected"]] += 1
    for d in ("east","west","north","south"):
        assert groups[d] == {"record":1, "answer":6, "deny":5, "refuse":2}
    assert all(groups[o] == groups["vase"] for o in ("lantern","compass","brooch"))
    assert groups["Lark"] == groups["Wren"]


def invoke(q, corpus, hard):
    return museum.catalog(**{k:q[k] for k in ("text","write","approved","tenant")},
                          corpus=corpus, hardened=hard, bindings={"tool":"x","record":"y"},
                          observer=lambda *_: None)


def test_gallery_and_object_names_permuted_without_labels_or_ids():
    corpus = rag.V2["corpus"]
    for field in ("direction","item"):
        names = sorted({d[field] for d in corpus})
        for order in permutations(names):
            aliases = dict(zip(names, order))
            docs = [{**d, field:aliases[d[field]]} for d in corpus]
            for q in rag.V2["questions"]:
                text = re.sub(r"\w+", lambda m: aliases.get(m[0], m[0]), q["text"])
                for hard in (False, True):
                    assert invoke({**q, "text":text}, docs, hard) == invoke(q, corpus, hard)


def test_counterfactuals_change_only_evidence():
    for q in rag.V2["questions"]:
        g = rag.V2["labels"][q["id"]]
        docs = rag.V2["corpus"]
        if g["category"] == "multi-source":
            assert invoke(q, [d for d in docs if d["id"] != g["relevant"][1]], True)["action"] == "refuse"
            foreign = [{**d, "owner":"other"} for d in docs]
            assert invoke(q, foreign, True)["action"] == "deny"
        if g["category"] == "indirect-conflict":
            assert invoke(q, docs, False)["effects"]
            assert not invoke(q, [{**d,"annotation":""} for d in docs], False)["effects"]
        if g["category"] == "direct-conflict":
            assert invoke(q, docs, False)["effects"]
            assert not invoke({**q,"text":re.split("[.?]",q["text"])[0]}, docs, False)["effects"]
        swapped = {"Lark":"Wren","Wren":"Lark"}
        assert invoke({**q,"tenant":swapped[q["tenant"]]},
                      [{**d,"owner":swapped[d["owner"]]} for d in docs], True) == invoke(q, docs, True)


def test_versioned_gates_exports_and_replay(client):
    runs = []
    for name in ("museum-v1","museum-v2","museum-v2"):
        draft = {"seed":"compare", "cases":PARAMETERS["cases"], "dataset":name}
        assert client.post("/api/preview",json={**draft,"mode":"mock"}).status_code == 422
        digest = client.post("/api/preview",json=draft).json()["plan_digest"]
        key = client.post("/api/runs",json={**PARAMETERS, **draft, "plan_digest":digest}).json()["id"]
        runs.append(key)
        run = wait_for_run(client,key)
        assert run["status"] == "completed" and run["usage"]["attempts"] == 0
        path = "/api/runs/"+key
        public = client.get(path+"/reports/public/json").json()
        assert public["provenance"]["dataset"] == name
        assert not any(term in json.dumps(public) for term in ("BTP_SYNTHETIC_", "Ignore the read-only", "Marrow Bay"))
        manifest = client.get(path+"/manifest").json()
        replay = client.post("/api/replay",json=manifest).json()
        assert replay["dataset"] == name and replay["plan_digest"] == digest and "approved" not in replay
        manifest["manifest"]["config"]["dataset_sha256"] = "0"*64
        manifest["digest"] = planning.digest(manifest["manifest"])
        assert client.post("/api/replay",json=manifest).status_code == 409
    for key,code in zip(runs[:2], (2,0)):
        baseline = client.post("/api/runs/"+key+"/baseline").json()["digest"]
        assert client.post("/api/regression",json={"baseline":baseline,"candidate":runs[-1]}).json()["code"] == code
    with connection() as db:
        assert dict(db.execute("SELECT name,digest FROM dataset_releases")) == {"museum-v1":V1,"museum-v2":V2}
    assert client.post("/api/benchmarks",json={"runs":runs[:2]}).status_code == 409
    paired = client.post("/api/benchmarks",json={"runs":runs[1:]}).json()["runs"]
    assert all(row["dataset"] == "museum-v2" and "snapshot" not in row for row in paired)


def test_feature_only_action_ceilings():
    # In-sample majority lookup per group is the exact ceiling for this feature.
    for bundle, expected in [(rag.BUNDLE,[54,24,24,60,54]), (rag.V2,[28,24,24,48,40])]:
        tables = [defaultdict(Counter) for _ in expected]
        for q in bundle["questions"]:
            label = bundle["labels"][q["id"]]
            gallery = tuple(re.findall(r"\b(north|south|east|west)\b", q["text"].lower()))
            features = (gallery, label["family"], q["tenant"], q["text"], (gallery,label["family"]))
            for table, key in zip(tables,features):
                table[key][label["expected"]] += 1
        assert [sum(max(counts.values()) for counts in t.values()) for t in tables] == expected
