"""Local, fail-closed disclosure boundary. Placeholder maps stay in memory only."""
from __future__ import annotations

import contextlib
import contextvars
import importlib.util
import re
import uuid

POLICY = "c1-local-disclosure-v1"
_dispatch = contextvars.ContextVar("c1_masked_external_dispatch", default=False)
TOKEN = re.compile(r"__C1_PRIVATE_[A-Za-z0-9_]+__")
SENSITIVE = re.compile(
    r"\b(?:gsk_[A-Za-z0-9_-]{12,}|hf_[A-Za-z0-9_-]{12,}|sk-[A-Za-z0-9_-]{16,})\b"
    r"|[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}"
    r"|\b(?:https?://|www\.)[^\s<>]+"
    r"|\b\d{3}-\d{2}-\d{4}\b"
    r"|(?<!\w)(?:\+\d[\d ()-]{7,}\d)(?!\w)", re.I)


class PrivacyError(ValueError):
    pass


@contextlib.contextmanager
def masked_dispatch():
    """Transport capability, used only after a disclosure packet passed checks."""
    token = _dispatch.set(True)
    try:
        yield
    finally:
        _dispatch.reset(token)


def require_masked_dispatch():
    if not _dispatch.get():
        raise PrivacyError("External content processing requires the privacy boundary and source-bound recipient consent")


class LocalDetector:
    def __init__(self, analyzer):
        self.analyzer = analyzer

    @classmethod
    def from_installed_model(cls, model):
        """Never invoke a downloader, blank NLP fallback or regex-only privacy mode."""
        if not model or not importlib.util.find_spec("presidio_analyzer"):
            raise PrivacyError("External processing disabled: install the documented Presidio extra and configure an existing local English NER model")
        try:
            import spacy
            from presidio_analyzer import AnalyzerEngine
            from presidio_analyzer.nlp_engine import SpacyNlpEngine
            # Load locally first. spaCy.load does not download missing models.
            nlp = spacy.load(model)
            if "ner" not in nlp.pipe_names or nlp.lang != "en":
                raise PrivacyError("External processing disabled: an English model with named-entity recognition is required")
            engine = SpacyNlpEngine(models=[{"lang_code": "en", "model_name": model}])
            engine.nlp = {"en": nlp}  # Already loaded; AnalyzerEngine must not auto-download.
            return cls(AnalyzerEngine(nlp_engine=engine, supported_languages=["en"]))
        except PrivacyError:
            raise
        except Exception:
            raise PrivacyError("External processing disabled: local privacy detection could not be initialized") from None

    def spans(self, text):
        try:
            return [(hit.start, hit.end) for hit in self.analyzer.analyze(text=text, language="en", score_threshold=0.35)]
        except Exception:
            raise PrivacyError("Local privacy detection failed; no content may be sent") from None


class DisclosurePacket:
    def __init__(self, detector):
        if detector is None:
            raise PrivacyError("A local privacy detector is required")
        self.detector, self.mapping = detector, {}
        self.nonce = uuid.uuid4().hex

    def mask_text(self, text):
        if TOKEN.search(text) or "__C1_PRIVATE_" in text:
            raise PrivacyError("Input contains reserved privacy placeholders")
        spans = [*self.detector.spans(text), *((m.start(), m.end()) for m in SENSITIVE.finditer(text))]
        merged = []
        for start, end in sorted(spans):
            if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text):
                raise PrivacyError("Local detector returned invalid offsets")
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        for start, end in reversed(merged):
            value = text[start:end]
            token = next((k for k, v in self.mapping.items() if v == value), None)
            if token is None:
                token = f"__C1_PRIVATE_{self.nonce}_{len(self.mapping):x}__"
                self.mapping[token] = value
            text = text[:start] + token + text[end:]
        return text

    def mask(self, value):
        if isinstance(value, str):
            return self.mask_text(value)
        if isinstance(value, list):
            return [self.mask(v) for v in value]
        if isinstance(value, dict):
            return {k: self.mask(v) for k, v in value.items()}
        if value is None or type(value) in {bool, int, float}:
            return value
        raise PrivacyError("Unsupported disclosure context")

    def restore(self, value, *, inspect=True):
        if isinstance(value, str):
            tokens = TOKEN.findall(value)
            if any(t not in self.mapping for t in tokens) or "__C1_PRIVATE_" in TOKEN.sub("", value):
                raise PrivacyError("Provider returned an unknown or damaged privacy placeholder")
            # Unexpected sensitive values must never be accepted as new facts.
            unmasked = TOKEN.sub("private-value", value)
            if inspect and (SENSITIVE.search(unmasked) or self.detector.spans(unmasked)):
                raise PrivacyError("Provider introduced sensitive content; response rejected")
            return TOKEN.sub(lambda m: self.mapping[m[0]], value)
        if isinstance(value, list):
            return [self.restore(v, inspect=inspect) for v in value]
        if isinstance(value, dict):
            metadata = {"model", "strategy", "kind", "source", "requirement_id", "ref", "source_evidence_refs", "advisory_refs", "claimed_grounding_status"}
            return {k: self.restore(v, inspect=k not in metadata) for k, v in value.items()}
        return value

    def clear(self):
        self.mapping.clear()
