"""One consent-bound Qwen backend, with at most one attempt per recipient."""
from __future__ import annotations

import json
import hashlib
import os
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

from .groq_generator import GroqGeneratorBackend, GroqGenerationError
from .privacy import DisclosurePacket, LocalDetector, PrivacyError, masked_dispatch
from .source_integrity import require_cloud_shareable


def configuration():
    path = Path(__file__).resolve().parents[2] / ".env"
    values = dotenv_values(path, interpolate=False) if path.is_file() else {}
    return {k: os.environ.get(k, values.get(k) or "") for k in (
        "GROQ_API_KEY", "GROQ_MODEL", "HF_TOKEN", "HF_QWEN_MODEL", "C1_PRIVACY_MODEL",
        "GROQ_TIMEOUT_SECONDS", "GROQ_MAX_OUTPUT_TOKENS")}


def configuration_status():
    """No network, token values or model downloads."""
    cfg = configuration()
    def public_model(value, pattern):
        return value if re.fullmatch(pattern, value or "") and not any(
            secret and secret in value for secret in (cfg["GROQ_API_KEY"], cfg["HF_TOKEN"])) else "not configured / invalid model ID"
    return {"primary": "groq", "primary_model": public_model(cfg["GROQ_MODEL"], r"qwen/[A-Za-z0-9_.-]+"),
            "primary_credentials_configured": bool(cfg["GROQ_API_KEY"]),
            "fallback_model": public_model(cfg["HF_QWEN_MODEL"], r"Qwen/[A-Za-z0-9_.-]+:[a-z][a-z0-9-]+"), "fallback_credentials_configured": bool(cfg["HF_TOKEN"]),
            "privacy_model_configured": bool(cfg["C1_PRIVACY_MODEL"]),
            "availability": "not checked; an explicit metadata check is required",
            "external_processing_authorized": False}


class HuggingFaceQwenBackend(GroqGeneratorBackend):
    """Current HF router chat API; require a pinned hosting provider for consent."""
    def __init__(self, api_key, model, **kwargs):
        if (not isinstance(model, str) or not re.fullmatch(r"Qwen/[A-Za-z0-9_.-]+:[a-z][a-z0-9-]+", model)
                or isinstance(api_key, str) and api_key and api_key in model):
            raise GroqGenerationError("Configure HF_QWEN_MODEL as an explicit Qwen/model:provider route")
        super().__init__(api_key, "qwen/configured-hf-route", **kwargs)
        self.model = model
        self.base_model, self.host = model.split(":")
        self.recipient = "hf:" + self.host

    def _request_json(self, request):
        try:
            return super()._request_json(request)
        except GroqGenerationError as error:
            raise GroqGenerationError(str(error).replace("Groq", "Hugging Face"), recoverable=error.recoverable) from None

    def verify_availability(self):
        result = self._request_json(urllib.request.Request(
            "https://router.huggingface.co/v1/models/" + self.base_model,
            headers={"Authorization": "Bearer " + self._api_key, "Accept": "application/json"}))
        providers = result.get("providers", [])
        if result.get("id") != self.base_model or not any(
                p.get("provider") == self.host and p.get("status") == "live"
                and p.get("supports_structured_output") is True for p in providers):
            raise GroqGenerationError("Configured HF Qwen route is not live with verified structured-output support")

    def _complete(self, messages):
        result = self._request_json(urllib.request.Request(
            "https://router.huggingface.co/v1/chat/completions", method="POST",
            headers={"Authorization": "Bearer " + self._api_key, "Content-Type": "application/json"},
            data=json.dumps({"model": self.model, "messages": messages, "temperature": 0,
                "max_tokens": self.max_output_tokens, "response_format": {"type": "json_object"}}).encode()))
        # A suffix selects a host; it is not a different underlying model.
        if result.get("model") not in {self.model, self.base_model}:
            raise GroqGenerationError("HF returned an unrecognized model; no substitution accepted")
        return {**result, "model": self.model}


@dataclass(frozen=True)
class ExternalConsent:
    source_sha256: str
    recipients: frozenset[str]
    confirmed: bool
    purpose: str  # rewrites or questions; no implicit cross-purpose permission


class HybridQwenBackend:
    generation_kind = "api_llm"

    def __init__(self, manifest, consent, primary, *, fallback=None, detector=None, progress=None, max_requests=2):
        require_cloud_shareable(manifest)
        if (not isinstance(consent, ExternalConsent) or consent.confirmed is not True
                or consent.source_sha256 != manifest["sha256"] or "groq" not in consent.recipients
                or consent.purpose not in {"rewrites", "questions"}):
            raise PrivacyError("Explicit source-bound consent for the primary recipient and purpose is required")
        if type(max_requests) is not int or not 1 <= max_requests <= 2:
            raise ValueError("One operation permits at most two content requests")
        self.manifest, self.consent, self.primary, self.fallback = dict(manifest), consent, primary, fallback
        self.detector, self.progress, self.remaining = detector, progress or (lambda text: None), max_requests
        self.model, self.timeout, self.max_output_tokens = primary.model, primary.timeout, primary.max_output_tokens
        self.attempts = []

    @classmethod
    def from_environment(cls, manifest, consent, *, progress=None):
        cfg = configuration()
        try:
            options = {"timeout": float(cfg["GROQ_TIMEOUT_SECONDS"] or "30"),
                       "max_output_tokens": int(cfg["GROQ_MAX_OUTPUT_TOKENS"] or "512")}
        except (ValueError, TypeError):
            raise GroqGenerationError("Invalid provider timeout or output-token configuration") from None
        primary = GroqGeneratorBackend(cfg["GROQ_API_KEY"], cfg["GROQ_MODEL"], **options)
        fallback = HuggingFaceQwenBackend(cfg["HF_TOKEN"], cfg["HF_QWEN_MODEL"], **options) if cfg["HF_TOKEN"] and cfg["HF_QWEN_MODEL"] else None
        detector = LocalDetector.from_installed_model(cfg["C1_PRIVACY_MODEL"])
        return cls(manifest, consent, primary, fallback=fallback, detector=detector, progress=progress)

    def verify_availability(self):
        # Actual provider metadata is checked at dispatch, after privacy checks.
        require_cloud_shareable(self.manifest)

    def _call(self, method, context, *, purpose, **kwargs):
        require_cloud_shareable(self.manifest)
        if self.consent.purpose != purpose:
            raise PrivacyError("Recipient consent does not cover this operation")
        if self.remaining < 1:
            raise GroqGenerationError("Bounded provider request budget is exhausted")
        packet = DisclosurePacket(self.detector)
        try:
            masked = packet.mask(context)
            if len(json.dumps(masked, ensure_ascii=False)) > 12000:
                raise PrivacyError("Minimized masked context exceeds the disclosure limit")
            self.last_disclosure_sha256 = hashlib.sha256(json.dumps(masked, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            choices = [("groq", self.primary)]
            if self.fallback is not None and self.fallback.recipient in self.consent.recipients:
                choices.append((self.fallback.recipient, self.fallback))
            for index, (recipient, provider) in enumerate(choices):
                if self.remaining < 1:
                    break
                self.remaining -= 1
                self.progress("Generating with Qwen via " + recipient + (" (authorised fallback)" if index else ""))
                try:
                    provider.verify_availability()
                    with masked_dispatch():
                        if method == "propose_clarification":
                            result = provider.propose_clarification(masked)
                        else:
                            result = getattr(provider, method)(masked["requirement"], masked["defects"], masked["evidence"], masked["answers"], **kwargs)
                    self.attempts.append({"recipient": recipient, "model": provider.model, "status": "received"})
                    restored = packet.restore(result)
                    if method != "propose_clarification":
                        required = set(re.findall(r"__C1_PRIVATE_[A-Za-z0-9_]+__", masked["requirement"]))
                        for candidate in result:
                            if not required <= set(re.findall(r"__C1_PRIVATE_[A-Za-z0-9_]+__", candidate["text"])):
                                raise PrivacyError("A candidate lost a protected original value; response rejected")
                        for candidate in restored:
                            candidate.setdefault("source_evidence", {}).update(
                                source=recipient, provider=recipient, model=provider.model, privacy_policy="c1-local-disclosure-v1")
                            if recipient != "groq":
                                candidate["strategy"] = "hf_qwen_proposal"
                    self.model = provider.model
                    self.selected_recipient = recipient
                    self.progress("Checking the question against source and saved review state" if purpose == "questions"
                                  else "Validating generated candidates with independent local checks")
                    return restored
                except GroqGenerationError as error:
                    self.attempts.append({"recipient": recipient, "model": provider.model, "status": "recoverable_failure" if error.recoverable else "rejected"})
                    if not error.recoverable or index + 1 == len(choices):
                        raise
                except PrivacyError:
                    raise
                except Exception:
                    raise GroqGenerationError("Provider operation failed; untrusted error details were suppressed") from None
            raise GroqGenerationError("Authorised provider request budget exhausted")
        finally:
            packet.clear()

    def generate_multiple(self, text, defects, chunks, answers, *, max_candidates=3):
        context = {"requirement": text,
                   "defects": [{k: d[k] for k in ("type", "evidence_span", "explanation") if k in d} for d in defects],
                   "evidence": [{k: e[k] for k in ("chunk_id", "text") if k in e} for e in chunks[:3]],
                   "answers": [{k: a[k] for k in ("question", "answer", "replaces_span") if k in a} for a in answers[:8]]}
        return self._call("generate_multiple", context, purpose="rewrites", max_candidates=max_candidates)

    generate = generate_multiple

    def propose_clarification(self, context):
        # Provenance and local paths remain local; reference IDs are preserved.
        minimized = {k: context[k] for k in ("requirement_id", "original_text", "unresolved_questions", "rewrite_blocked") if k in context}
        minimized["source_evidence"] = [{k: e[k] for k in ("ref", "kind", "question", "text") if k in e} for e in context.get("source_evidence", [])[:8]]
        minimized["advisory_context"] = [{"ref": a["ref"], "kind": a["kind"]} for a in context.get("advisory_context", [])]
        return self._call("propose_clarification", minimized, purpose="questions")
