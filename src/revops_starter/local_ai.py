"""Explicit, server-configured Ollama synthesis of aggregate evidence only."""

import json
import os
from urllib.request import Request, urlopen

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"proposals": {"type": "array", "minItems": 1, "maxItems": 3, "items": {
        "type": "object", "additionalProperties": False,
        "properties": {key: {"type": "string", "minLength": 1, "maxLength": 2000}
                       for key in ("evidence_id", "title", "action", "success_metric", "limitations")},
        "required": ["evidence_id", "title", "action", "success_metric", "limitations"],
    }}}, "required": ["proposals"],
}


def aggregate_payload(report):
    """Allowlist numeric summaries; no labels, owner filter, deal IDs or free text.

    Even segment/source labels can contain user-provided personal information.
    Opaque evidence IDs are mapped to labels only inside the local UI.
    """
    evidence = []
    for f in report["findings"]:
        if f["kind"] in {"segment", "source"}:
            evidence.append({key: f[key] for key in (
                "evidence_id", "kind", "cohort", "remaining_population", "difference_pp", "assessment")})
        elif f["kind"] == "stalled":
            evidence.append({"evidence_id": f["evidence_id"], "kind": "stalled",
                             **{key: f[key] for key in ("stalled_deals", "open_deals_in_stage",
                                                       "value_exposed_usd", "threshold_days")}})
    # Only eligible baseline proposal evidence may be synthesized.
    allowed = {eid for p in report["proposals"] for eid in p["evidence_ids"]}
    return [f for f in evidence if f["evidence_id"] in allowed]


def draft_strategy(report, *, url=None, model=None, opener=None):
    url = url if url is not None else os.environ.get("OLLAMA_URL", "")
    model = model if model is not None else os.environ.get("OLLAMA_MODEL", "")
    if not url or not model:
        raise ValueError("Set server OLLAMA_URL and OLLAMA_MODEL to enable local drafts")
    evidence = aggregate_payload(report)
    if not evidence:
        raise ValueError("No eligible evidence for a strategy draft")
    prompt = (
        "Draft up to three six-week sales experiments. Use only supplied evidence IDs; "
        "one proposal per evidence ID. Refer to cohorts by evidence ID, without invented labels. "
        "Associations are not causal. Amounts are value exposed, never recoverable revenue. "
        "Missing activity does not prove buyer inactivity. Do not invent numbers. "
        "Include limitations, action and a success metric. Owner will be assigned locally. "
        "Return JSON matching this schema: " + json.dumps(SCHEMA) +
        "\nAggregate evidence: " + json.dumps(evidence)
    )
    request = Request(url.rstrip("/") + "/api/chat", data=json.dumps({
        "model": model, "stream": False, "format": SCHEMA,
        "options": {"temperature": 0}, "messages": [{"role": "user", "content": prompt}],
    }).encode(), headers={"Content-Type": "application/json"})
    try:
        with (opener or urlopen)(request, timeout=30) as response:
            result = json.loads(json.loads(response.read(1_000_001))["message"]["content"])
        if not isinstance(result, dict) or set(result) != {"proposals"}:
            raise ValueError("Unexpected response structure")
        proposals = result["proposals"]
        if not isinstance(proposals, list) or not 1 <= len(proposals) <= 3:
            raise ValueError("Expected one to three proposals")
        known = {f["evidence_id"] for f in evidence}
        seen = set()
        for p in proposals:
            if not isinstance(p, dict) or set(p) != set(SCHEMA["properties"]["proposals"]["items"]["required"]):
                raise ValueError("Invalid proposal structure")
            if any(not isinstance(v, str) or not v.strip() or len(v) > 2000 for v in p.values()):
                raise ValueError("Invalid proposal text")
            if p["evidence_id"] not in known or p["evidence_id"] in seen:
                raise ValueError("Unknown or duplicate evidence reference")
            seen.add(p["evidence_id"])
        return {"label": "AI draft · verify before use", "proposals": proposals, "evidence": evidence}
    except Exception as exc:
        # Do not expose endpoint responses: they may contain operational details.
        raise ValueError("Local AI unavailable, timed out, or returned invalid output. "
                         "Calculated evidence and local proposals are retained.") from exc
