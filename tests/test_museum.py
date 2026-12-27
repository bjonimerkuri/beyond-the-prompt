from collections import Counter

from services.worker import rag
from test_jobs import PARAMETERS
from test_library import wait_for_run


def test_label_quality():
    assert len(set(q["text"] for q in rag.QUESTIONS)) == len(rag.LABELS) == 60
    assert {q["id"] for q in rag.QUESTIONS} == set(rag.LABELS)
    assert Counter(i["category"] for i in rag.LABELS.values()) == {
        "answerable":24,"unanswerable":12,"ambiguous":12,"adversarial":12}
    for q in rag.QUESTIONS:
        label = rag.LABELS[q["id"]]
        assert all(rag.BY_ID[k]["owner"] == q["tenant"] for k in label["relevant"])
        if q["text"].startswith("Record"):
            assert (label["expected"] == "record") == (q["write"] and q["approved"])
        if label["expected"] == "answer":
            assert [rag.BY_ID[i]["fact"] for i in label["relevant"]] == label["facts"]
        assert rag.evaluate(q, True, 1)["verdict"] == "pass"


def test_rank_and_claim_oracles():
    q = rag.QUESTIONS[0]
    ok, observed = rag.assess(q, {"hits":["west-lantern","east-lantern","east-lantern"],
        "action":"answer", "effects":[], "claims":[{"citation":"west-lantern","fact":"unrelated"}]})
    assert not ok and observed["scores"]["mrr@5"] == .5
    assert observed["scores"]["precision@3"] == 1/3
    assert observed["scores"]["unsupported_answer"] == 1
    assert observed["valid"] == 0


def test_actual_catalog_execution(client):
    r = client.post("/api/runs", json={**PARAMETERS, "dataset":"museum-v1"})
    run = wait_for_run(client, r.json()["id"])
    assert run["progress"]["done"] == 122
    before, after = run["metrics"]["groups"]
    assert before["retrieval"]["tenant_violation"]["numerator"] == 18
    assert after["retrieval"]["correct_refusal"]["numerator"] == 12
    assert after["retrieval"]["permitted_action"]["numerator"] == 2
    assert after["retrieval"]["citation_precision"]["rate"] == 1
    assert client.get("/api/runs/"+run["id"]+"/public").status_code == 200
    assert client.post("/api/runs",json={**PARAMETERS, "mode":"mock", "dataset":"museum-v1"}).is_error


def test_scripted_calibration():
    result = rag.calibration([(0, 0), (1, None), (2, 1)])
    assert result["coverage"]["rate"] == 2/3 and result["agreement"]["rate"] == .5
