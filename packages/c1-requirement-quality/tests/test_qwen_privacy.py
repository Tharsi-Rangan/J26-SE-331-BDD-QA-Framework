import copy
import json
import re
import socket

import pytest

from c1_requirement_quality.groq_generator import GroqGenerationError, GroqGeneratorBackend
from c1_requirement_quality.privacy import DisclosurePacket, PrivacyError
from c1_requirement_quality.qwen_provider import ExternalConsent, HybridQwenBackend, HuggingFaceQwenBackend, configuration_status

MANIFEST = {"sha256": "a" * 64, "original_filename": "synthetic-public.md"}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", lambda *a: pytest.fail("No live provider requests in automated tests"))


class Detector:
    def spans(self, text):
        return [(m.start(), m.end()) for m in re.finditer("Alice Johnson", text)]


class Client:
    model, timeout, max_output_tokens, recipient = "qwen/test", 3, 512, "hf:novita"

    def __init__(self, error=None, reply=None):
        self.calls, self.error, self.reply, self.checks = [], error, reply, 0

    def verify_availability(self):
        self.checks += 1

    def generate_multiple(self, text, defects, chunks, answers, **kwargs):
        self.calls.append(copy.deepcopy((text, defects, chunks, answers)))
        if self.error:
            raise self.error
        return [{"text": self.reply or text, "strategy": "untrusted_proposal",
                 "source_evidence": {"source": "provider", "model": self.model}}]


def backend(primary=None, fallback=None, recipients=("groq", "hf:novita")):
    consent = ExternalConsent(MANIFEST["sha256"], frozenset(recipients), True, "rewrites")
    return HybridQwenBackend(MANIFEST, consent, primary or Client(), fallback=fallback, detector=Detector())


def test_mask_restore_all_nested_evidence_and_context_minimization():
    client = Client()
    guard = backend(client)
    text = "The system shall notify Alice Johnson at alice@example.test."
    result = guard.generate(text, [], [{"text": text, "source_path": "PRIVATE/PATH", "chunk_id": "SRS-1"}], [])
    sent = json.dumps(client.calls)
    assert "Alice Johnson" not in sent and "alice@example.test" not in sent and "PRIVATE/PATH" not in sent
    assert result[0]["text"] == text
    assert result[0]["source_evidence"]["privacy_policy"] == "c1-local-disclosure-v1"
    assert "mapping" not in json.dumps(guard.attempts)


def test_authorized_fallback_is_bounded_and_uses_same_masked_context():
    primary, fallback = Client(GroqGenerationError("temporary failure", recoverable=True)), Client()
    guard = backend(primary, fallback)
    result = guard.generate("The system shall notify Alice Johnson.", [], [], [])
    assert result[0]["source_evidence"]["source"] == "hf:novita"
    assert result[0]["strategy"] == "hf_qwen_proposal" and guard.selected_recipient == "hf:novita"
    assert len(primary.calls) == len(fallback.calls) == 1
    assert primary.calls == fallback.calls
    with pytest.raises(GroqGenerationError, match="budget"):
        guard.generate("The system shall retain logs.", [], [], [])


@pytest.mark.parametrize("error", [GroqGenerationError("authentication rejected"), GroqGenerationError("invalid response"), PrivacyError("policy rejection")])
def test_policy_authentication_and_malformed_output_never_trigger_fallback(error):
    primary, fallback = Client(error), Client()
    with pytest.raises((PrivacyError, GroqGenerationError)):
        backend(primary, fallback).generate("The system shall retain logs.", [], [], [])
    assert not fallback.calls


def test_unconsented_recipient_never_receives_context():
    fallback = Client()
    with pytest.raises(GroqGenerationError):
        backend(Client(GroqGenerationError("rate limit", recoverable=True)), fallback, ("groq",)).generate(
            "The system shall retain logs.", [], [], [])
    assert not fallback.calls


@pytest.mark.parametrize("reply", ["Unknown __C1_PRIVATE_forged__", "Email attacker@example.test", "Dropped protected value"])
def test_bad_placeholder_sensitive_injection_and_lost_value_are_rejected(reply):
    fallback = Client()
    with pytest.raises(PrivacyError):
        backend(Client(reply=reply), fallback).generate("The system shall notify Alice Johnson.", [], [], [])
    assert not fallback.calls


def test_missing_detector_and_wrong_source_consent_fail_before_metadata():
    client = Client()
    consent = ExternalConsent(MANIFEST["sha256"], frozenset({"groq"}), True, "rewrites")
    guard = HybridQwenBackend(MANIFEST, consent, client)
    with pytest.raises(PrivacyError):
        guard.generate("The system shall retain logs.", [], [], [])
    assert not client.checks
    with pytest.raises(PrivacyError):
        HybridQwenBackend({**MANIFEST, "sha256": "b" * 64}, consent, client, detector=Detector())


def test_raw_legacy_transport_cannot_bypass_disclosure_boundary():
    with pytest.raises(PrivacyError):
        GroqGeneratorBackend("test-secret", "qwen/test").generate("The system shall retain logs.", [], [], [])


def test_campuscare_remains_local_only_even_with_credentials_and_consent():
    with pytest.raises(ValueError, match="local-only"):
        HybridQwenBackend({**MANIFEST, "original_filename": "CampusCare.docx"},
            ExternalConsent(MANIFEST["sha256"], frozenset({"groq"}), True, "rewrites"), Client(), detector=Detector())


def test_masking_detects_regex_values_and_rejects_reserved_tokens():
    packet = DisclosurePacket(Detector())
    original = {"requirement": "Contact Alice Johnson via a@example.test or https://private.example/test"}
    masked = packet.mask(original)
    assert packet.restore(masked) == original
    with pytest.raises(PrivacyError):
        packet.mask("Existing __C1_PRIVATE_bad__")
    packet.clear()
    assert not packet.mapping


def test_configuration_check_does_not_expose_credentials(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "secret-value")
    monkeypatch.setenv("GROQ_MODEL", "qwen/secret-value")
    assert "secret-value" not in json.dumps(configuration_status())


def test_hf_route_requires_explicit_host_and_live_structured_model(monkeypatch):
    with pytest.raises(GroqGenerationError):
        HuggingFaceQwenBackend("hf_test_secret", "Qwen/hf_test_secret:novita")
    with pytest.raises(GroqGenerationError):
        HuggingFaceQwenBackend("token", "Qwen/Qwen3-32B")
    provider = HuggingFaceQwenBackend("token", "Qwen/Qwen3-32B:novita")
    monkeypatch.setattr(provider, "_request_json", lambda r: {"id": provider.base_model, "providers": [
        {"provider": "novita", "status": "live", "supports_structured_output": True}]})
    provider.verify_availability()


def test_hf_chat_wire_format_and_model_binding(monkeypatch):
    provider = HuggingFaceQwenBackend("test-secret", "Qwen/Qwen3-32B:novita", timeout=15)
    calls = []
    def request(req):
        calls.append(req)
        return {"model": "Qwen/Qwen3-32B", "choices": []}
    monkeypatch.setattr(provider, "_request_json", request)
    result = provider._complete([{"role": "user", "content": "synthetic masked text"}])
    payload = json.loads(calls[0].data)
    assert calls[0].full_url == "https://router.huggingface.co/v1/chat/completions"
    assert payload["model"] == provider.model and payload["response_format"] == {"type": "json_object"}
    assert result["model"] == provider.model
    monkeypatch.setattr(provider, "_request_json", lambda req: {"model": "different/model", "choices": []})
    with pytest.raises(GroqGenerationError, match="unrecognized model"):
        provider._complete([])


def test_model_unavailability_is_distinct_from_invalid_metadata(monkeypatch):
    provider = GroqGeneratorBackend("test-secret", "qwen/explicit")
    monkeypatch.setattr(provider, "_request_json", lambda req: {"data": []})
    with pytest.raises(GroqGenerationError) as missing:
        provider.verify_availability()
    assert missing.value.recoverable
    monkeypatch.setattr(provider, "_request_json", lambda req: {"data": "invalid"})
    with pytest.raises(GroqGenerationError) as invalid:
        provider.verify_availability()
    assert not invalid.value.recoverable
