import io
import json

import pytest

from revops_starter.advisor import advise
from revops_starter.local_ai import aggregate_payload, draft_strategy
from revops_starter.model import DEMO_DATE, demo_database


def report():
    db = demo_database()
    # All free text is treated as potentially personal, even dimension/stage labels.
    db.execute("UPDATE deals SET company='SECRET COMPANY', owner='SECRET OWNER', "
               "segment='SECRET SEGMENT' WHERE segment='Growth'")
    db.execute("UPDATE activities SET note='SECRET NOTE'")
    result = advise(db, DEMO_DATE)
    db.close()
    return result


def response(eid):
    return {"proposals": [{"evidence_id": eid, "title": "Test", "action": "Review",
                           "success_metric": "Qualified accounts", "limitations": "Association"}]}


def opener_for(result):
    def opener(request, timeout):
        assert timeout == 30
        payload = json.loads(request.data)
        assert payload["format"]["type"] == "object"
        assert payload["stream"] is False
        serialized = json.dumps(payload)
        for forbidden in ("SECRET", "H-0001", "D-1007", "Juniper", "Alex", "affected_deals", "owner"):
            if forbidden == "owner":
                continue  # Static instruction includes the word owner, no owner values.
            assert forbidden not in serialized
        return io.BytesIO(json.dumps({"message": {"content": json.dumps(result)}}).encode())
    return opener


def test_success_and_private_payload():
    evidence = report()
    eid = aggregate_payload(evidence)[0]["evidence_id"]
    result = draft_strategy(evidence, url="http://localhost:11434", model="example",
                            opener=opener_for(response(eid)))
    assert result["label"].startswith("AI draft")
    assert "SECRET" not in json.dumps(result["evidence"])


@pytest.mark.parametrize("result", [response("unknown"), {}, {"proposals": []},
    {"proposals": ["text"]}, {"proposals": [{"evidence_id": "segment-1"}]}])
def test_invalid_responses(result):
    with pytest.raises(ValueError, match="retained"):
        draft_strategy(report(), url="http://localhost", model="example", opener=opener_for(result))


def test_timeout_malformed_duplicate_and_missing_config(monkeypatch):
    evidence = report()
    def fail(*args, **kwargs):
        raise TimeoutError
    with pytest.raises(ValueError, match="retained"):
        draft_strategy(evidence, url="http://localhost", model="example", opener=fail)
    with pytest.raises(ValueError, match="retained"):
        draft_strategy(evidence, url="http://localhost", model="example",
                       opener=lambda *a, **kw: io.BytesIO(b"not json"))
    eid = aggregate_payload(evidence)[0]["evidence_id"]
    duplicate = response(eid)
    duplicate["proposals"] *= 2
    with pytest.raises(ValueError, match="retained"):
        draft_strategy(evidence, url="http://localhost", model="example", opener=opener_for(duplicate))
    monkeypatch.delenv("OLLAMA_URL", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    with pytest.raises(ValueError, match="Set server"):
        draft_strategy(evidence)


def test_stage_and_source_labels_never_enter_prompt():
    evidence = report()
    for finding in evidence["findings"]:
        finding["value"] = "SECRET STAGE OR SOURCE"
    eid = aggregate_payload(evidence)[0]["evidence_id"]
    draft_strategy(evidence, url="http://localhost", model="example", opener=opener_for(response(eid)))


def test_unavailable_model_retains_baseline():
    from urllib.error import HTTPError

    evidence = report()
    before = json.dumps(evidence)
    def missing_model(*args, **kwargs):
        raise HTTPError("http://localhost/api/chat", 404, "Model unavailable", {}, None)
    with pytest.raises(ValueError, match="retained"):
        draft_strategy(evidence, url="http://localhost", model="unavailable", opener=missing_model)
    assert json.dumps(evidence) == before
