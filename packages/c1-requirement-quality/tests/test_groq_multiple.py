"""Bounded genuine multi-proposal protocol; transport is mocked, never live."""
import copy
import json

import pytest

from test_groq_generator import transport, MODEL, KEY, no_live_network, envelope
from c1_requirement_quality.groq_generator import GroqGeneratorBackend, GroqGenerationError, prompt_provenance


def body(texts):
    return {"model": MODEL, "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({
        "candidates": [{"ambiguity": "Review intended wording.", "clarification_question": "What wording is intended?",
            "measurable_rewrite": text} for text in texts]})}}]}


def test_multiple_proposals_are_real_distinct_provider_outputs(transport):
    texts = ["The system shall record audit events.", "The system shall record audit events"]
    transport["body"] = body(texts)
    output = GroqGeneratorBackend(KEY, MODEL).generate_multiple(texts[0], [], [], [])
    assert [c["text"] for c in output] == texts
    assert all(c["source_evidence"]["human_review_required"] for c in output)
    assert len(transport["calls"]) == 1


@pytest.mark.parametrize("texts", [["One"], ["One", "One"], ["One", "Two", "Three", "Four"],
    ["The system shall wait 99 seconds.", "The system shall wait 100 seconds."]])
def test_bad_counts_duplicates_and_fabricated_values_fail(transport, texts):
    transport["body"] = body(texts)
    with pytest.raises(GroqGenerationError):
        GroqGeneratorBackend(KEY, MODEL).generate_multiple("The system shall record events.", [], [], [])
    assert len(transport["calls"]) == 1


def test_explicit_model_abstention_is_not_padded(transport):
    transport["body"] = body([])
    assert GroqGeneratorBackend(KEY, MODEL).generate_multiple("The system shall record events.", [], [], []) == []


@pytest.mark.parametrize("budget", [1, 2, 3])
def test_generate_dispatches_and_records_exact_budget_prompt_and_usage(transport, budget):
    backend = GroqGeneratorBackend(KEY, MODEL)
    if budget == 1:
        transport["body"] = envelope(measurable_rewrite="The system shall record events.")
        transport["body"]["usage"] = {"prompt_tokens": 31, "completion_tokens": 17, "total_tokens": 48}
    else:
        options = ["The system shall record audit events.", "The system shall store audit records.",
                   "The system shall preserve audit entries."]
        transport["body"] = body(options[:budget])
        transport["body"]["usage"] = {"prompt_tokens": 31, "completion_tokens": 17, "total_tokens": 48}
    proposals = backend.generate("The system shall record events.", [], [], [], max_candidates=budget)
    assert len(proposals) == budget
    request, timeout = transport["calls"][-1]
    sent = json.loads(request.data)
    assert sent["messages"][0]["content"] == prompt_provenance(budget)["system_prompt"]
    assert prompt_provenance(budget)["prompt_sha256"]
    assert sent["max_tokens"] == 512 and sent["temperature"] == 0
    assert timeout == 30
    assert backend.generation_configuration(budget)["max_candidates"] == budget
    assert backend.last_usage == {"prompt_tokens": 31, "completion_tokens": 17, "total_tokens": 48}


def test_requested_multi_budget_is_enforced(transport):
    transport["body"] = body(["The system shall record one event.", "The system shall record two events.",
                               "The system shall record three events."])
    with pytest.raises(GroqGenerationError, match="invalid, duplicate"):
        GroqGeneratorBackend(KEY, MODEL).generate("The system shall record events.", [], [], [], max_candidates=2)


@pytest.mark.parametrize("available", [True, False])
def test_model_availability_checks_exact_configured_model(transport, available):
    transport["body"] = {"data": [{"id": MODEL if available else "another-model", "active": True}]}
    backend = GroqGeneratorBackend(KEY, MODEL)
    if available:
        backend.verify_availability()
    else:
        with pytest.raises(GroqGenerationError, match="unavailable"):
            backend.verify_availability()
    request, _ = transport["calls"][0]
    assert request.get_method() == "GET" and request.data is None
    assert request.full_url.endswith("/models") and len(transport["calls"]) == 1
