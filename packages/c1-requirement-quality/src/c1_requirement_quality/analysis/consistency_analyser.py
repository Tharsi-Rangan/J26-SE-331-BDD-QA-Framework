"""Conservative deterministic cross-requirement consistency checks.

Only explicit, text-grounded patterns are classified as consistent or
conflicting. Unsupported comparisons remain unassessed for human review.
"""

from __future__ import annotations

import itertools
import re
from decimal import Decimal
from collections.abc import Mapping, Sequence
from typing import Any
from c1_requirement_quality.lexical_patterns import COMPARISON_TOKEN_PATTERN


_TOKEN = COMPARISON_TOKEN_PATTERN
POLICY_VERSION = "deterministic-consistency-policy-definitions-v3"
_NUMBER_WORDS = dict(zip(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(),
    range(21), strict=True,
))
_VALUE = r"(?:\d+(?:\.\d+)?|" + "|".join(_NUMBER_WORDS) + r")(?![\w-])"
_CONDITION = re.compile(r"\b(?:only\s+)?(?:if|when|unless)\b", re.IGNORECASE)
_BETWEEN = re.compile(
    rf"\bbetween\s+(?P<low>{_VALUE})\s+and\s+(?P<high>{_VALUE})"
    r"(?:\s+(?P<unit>[a-zA-Z%]+))?", re.IGNORECASE,
)
_BOUND = re.compile(
    r"(?P<operator>at\s+least|no\s+less\s+than|greater\s+than|more\s+than|"
    r"at\s+most|no\s+more\s+than|up\s+to|less\s+than|under|over|minimum(?:\s+of)?|"
    rf"maximum(?:\s+of)?|>=|<=|>|<)\s*(?P<value>{_VALUE})"
    r"(?:\s*(?P<unit>%|[a-zA-Z]+))?", re.IGNORECASE,
)
_UNIT_ALIASES = {
    "seconds": "second", "secs": "second", "sec": "second",
    "minutes": "minute", "mins": "minute", "min": "minute",
    "hours": "hour", "hrs": "hour", "hr": "hour",
    "days": "day", "weeks": "week", "months": "month", "years": "year",
    "characters": "character", "chars": "character", "bytes": "byte",
    "requests": "request", "attempts": "attempt", "times": "time",
    "users": "user", "records": "record", "items": "item",
    "books": "book", "loans": "loan",
    "percent": "%", "percentage": "%",
}
_KNOWN_UNITS = set(_UNIT_ALIASES) | set(_UNIT_ALIASES.values())
# These complete templates assert a permission ceiling or assign a named policy
# parameter. Ordinary "at most" bounds remain interval constraints.
_POLICY_DEFINITIONS = (
    re.compile(rf"(?P<subject>(?:a|an|the) [a-z][a-z0-9 '-]*?)\s+(?:shall|must)\s+be allowed to "
               rf"(?P<action>borrow|hold|reserve) a maximum of (?P<value>{_VALUE}) "
               rf"(?P<unit>books?|loans?|items?) at a time"
               r"(?P<condition> (?:if|when|unless) [^.!?;]+)?\.?", re.I),
    re.compile(rf"(?P<subject>the (?:maximum|minimum) [a-z][a-z0-9 '-]*?)\s+(?:shall|must)\s+be "
               rf"(?:exactly )?(?P<value>{_VALUE}) (?P<unit>[a-z]+|%)"
               r"(?P<condition> (?:if|when|unless) [^.!?;]+)?\.?", re.I),
)
_MODAL = frozenset({"shall", "must"})
_NEGATIVE_MODAL = re.compile(r"\b(?:shall|must)\s+not\b", re.IGNORECASE)
_OPPOSING_ACTIONS = {
    "allow": ("allow", 1), "permit": ("allow", 1),
    "deny": ("allow", -1), "prohibit": ("allow", -1), "forbid": ("allow", -1),
    "enable": ("enable", 1), "disable": ("enable", -1),
    "accept": ("accept", 1), "reject": ("accept", -1),
    "include": ("include", 1), "exclude": ("include", -1),
}
_OPPOSITE_STATES = {
    "active": "inactive", "inactive": "active",
    "enabled": "disabled", "disabled": "enabled",
    "valid": "invalid", "invalid": "valid",
    "open": "closed", "closed": "open",
    "present": "absent", "absent": "present",
    "authenticated": "unauthenticated", "unauthenticated": "authenticated",
    "connected": "disconnected", "disconnected": "connected",
    "available": "unavailable", "unavailable": "available",
    "approved": "unapproved", "unapproved": "approved",
    "locked": "unlocked", "unlocked": "locked",
}
_CONDITION_STATE = re.compile(
    r"^(?P<subject>(?:(?:the|a|an)\s+)?[a-z][a-z0-9_-]*(?:\s+[a-z][a-z0-9_-]*){0,2})\s+"
    r"(?P<verb>is|are)\s+(?P<state>" + "|".join(sorted(_OPPOSITE_STATES, key=len, reverse=True)) + r")$",
    re.IGNORECASE,
)
_CHANNELS = {
    "email": re.compile(r"\b(?:e-?mail)\b", re.I),
    "sms": re.compile(r"\b(?:sms|text\s+message(?:s)?)\b", re.I),
    "push": re.compile(r"\bpush\s+notifications?\b", re.I),
}
_ONLY_CHANNEL = re.compile(
    r"\b(?P<channel>e-?mail|sms|text\s+messages?|push\s+notifications?)\s+"
    r"is\s+the\s+only\s+approved\s+outbound\s+notification\s+channel\b", re.I,
)
_RESERVE_SLOT = re.compile(
    r"\b(?P<action>reserve|book)\s+(?P<count>one|1)\s+(?:available\s+)?appointment\s+slot\b", re.I,
)
_RESERVE_MULTIPLE = re.compile(
    rf"\b(?P<action>reserve|book)\s+up\s+to\s+(?P<count>{_VALUE})\s+future\s+appointments\s+at\s+once\b", re.I,
)
_MEASURED_RESPONSE = re.compile(r"\b(?:respond|response)\b.{0,80}\b(?:within|under|less\s+than)\s+\d+(?:\.\d+)?\s*(?:seconds?|secs?)\b", re.I)
_QUALITATIVE_BUSY_PERFORMANCE = re.compile(r"\b(?:fast|quick|responsive|reliable)\b.{0,80}\b(?:busy|peak|high[- ]load)\s+(?:periods?|times?)\b", re.I)
_ACTOR_TERMS = {
    "student": "student", "students": "student", "adviser": "adviser", "advisers": "adviser",
    "advisor": "adviser", "advisors": "adviser", "administrator": "administrator",
    "administrators": "administrator", "admin": "administrator", "user": "user", "users": "user",
    "guest": "guest", "guests": "guest", "staff": "staff", "customer": "customer", "customers": "customer",
}
_ACTION_TERMS = {
    "allow": "allow", "allows": "allow", "permit": "allow", "permits": "allow",
    "deny": "deny", "denies": "deny", "prohibit": "deny", "prohibits": "deny",
    "reserve": "reserve", "reserves": "reserve", "book": "reserve", "books": "reserve",
    "send": "send", "sends": "send", "notify": "notify", "notifies": "notify",
    "display": "display", "displays": "display", "show": "display", "shows": "display",
    "create": "create", "creates": "create", "modify": "modify", "modifies": "modify",
    "remove": "remove", "removes": "remove", "view": "view", "views": "view",
    "export": "export", "exports": "export", "store": "store", "stores": "store",
    "delete": "delete", "deletes": "delete", "record": "record", "records": "record",
    "respond": "respond", "responds": "respond", "deactivate": "deactivate", "deactivates": "deactivate",
}
_APPLICABILITY_STOP = {
    "the", "a", "an", "shall", "must", "should", "may", "can", "not", "no", "never",
    "system", "service", "application", "and", "or", "to", "of", "for", "in", "on", "at", "by", "with",
    "when", "if", "unless", "is", "are", "be", "their", "its", "this", "that", "same", "other",
}


def _tokens(text: str) -> tuple[str, ...]:
    return tuple(token.lower() for token in _TOKEN.findall(text))


def _condition_parts(text: str) -> tuple[str, str]:
    match = _CONDITION.search(text)
    if match is None:
        return text, ""
    return text[:match.start()], " ".join(_tokens(text[match.start():]))


def _unit_key(unit: str | None) -> str | None:
    if unit is None:
        return None
    lowered = unit.lower()
    if lowered in _UNIT_ALIASES:
        return _UNIT_ALIASES[lowered]
    if lowered.endswith("s") and lowered[:-1] in _UNIT_ALIASES:
        return _UNIT_ALIASES[lowered[:-1]]
    return lowered


def _number(value: str) -> float:
    return float(_NUMBER_WORDS[value.lower()]) if value.lower() in _NUMBER_WORDS else float(value)


def _policy_definition(text: str) -> dict[str, Any] | None:
    for template, pattern in enumerate(_POLICY_DEFINITIONS):
        match = pattern.fullmatch(text.strip())
        if match is None or match["unit"].lower() not in _KNOWN_UNITS:
            continue
        # Only the numeric value and the template's main shall/must assignment
        # are normalized. Actor, object, units and conditions remain literal.
        key = (" ".join(match["subject"].casefold().split()), match.groupdict().get("action", "").lower(),
               match["unit"].lower(), " ".join((match["condition"] or "").casefold().split()))
        value = match["value"].lower()
        return {"key": (template, key), "value": Decimal(str(_NUMBER_WORDS[value])) if value in _NUMBER_WORDS else Decimal(value)}
    return None


def _bound_for(operator: str, value: float) -> tuple[float | None, bool, float | None, bool]:
    op = " ".join(operator.lower().split())
    if op in {"at least", "no less than", "minimum", "minimum of", ">="}:
        return value, True, None, False
    if op in {"greater than", "more than", "over", ">"}:
        return value, False, None, False
    if op in {"at most", "no more than", "up to", "maximum", "maximum of", "<="}:
        return None, False, value, True
    return None, False, value, False


def _numeric_constraint(text: str) -> dict[str, Any] | None:
    between = list(_BETWEEN.finditer(text))
    bounds = list(_BOUND.finditer(text))
    # Multiple constraints within one requirement require richer parsing.
    if len(between) + len(bounds) != 1:
        return None
    if between:
        match = between[0]
        if (any(match[name].lower() in _NUMBER_WORDS for name in ("low", "high"))
                and (match["unit"] or "").lower() not in _KNOWN_UNITS):
            return None
        low, high = _number(match.group("low")), _number(match.group("high"))
        if low > high:
            return None
        return {
            "low": low, "low_inclusive": True,
            "high": high, "high_inclusive": True,
            "unit": _unit_key(match.group("unit")),
            "span": _span(text, match.start(), match.end()),
        }
    match = bounds[0]
    if match["value"].lower() in _NUMBER_WORDS and (match["unit"] or "").lower() not in _KNOWN_UNITS:
        return None
    low, low_inclusive, high, high_inclusive = _bound_for(
        match.group("operator"), _number(match.group("value"))
    )
    return {
        "low": low, "low_inclusive": low_inclusive,
        "high": high, "high_inclusive": high_inclusive,
        "unit": _unit_key(match.group("unit")),
        "span": _span(text, match.start(), match.end()),
    }


def _span(text: str, start: int, end: int) -> dict[str, Any]:
    return {"start_offset": start, "end_offset": end, "text": text[start:end]}


def _numeric_core(text: str, constraint: Mapping[str, Any]) -> tuple[str, ...]:
    span = constraint["span"]
    without_bound = text[:span["start_offset"]] + " " + text[span["end_offset"]:]
    body, _ = _condition_parts(without_bound)
    tokens = _tokens(body)
    return tuple(token for token in tokens if token not in _MODAL)


def _literal_numeric_scope(text: str, constraint: Mapping[str, Any]) -> str:
    """Keep identifier punctuation/conditions literal around one bound."""
    span = constraint["span"]
    body = text[:span["start_offset"]] + " BOUND " + text[span["end_offset"]:]
    body = re.sub(r"\b(?:shall|must)\b", "shall", body, count=1, flags=re.I)
    return " ".join(body.strip().rstrip(".").casefold().split())


def _intervals_conflict(left: Mapping[str, Any], right: Mapping[str, Any]) -> bool:
    lows = [(item["low"], item["low_inclusive"]) for item in (left, right) if item["low"] is not None]
    highs = [(item["high"], item["high_inclusive"]) for item in (left, right) if item["high"] is not None]
    if not lows or not highs:
        return False
    low_value = max(value for value, _ in lows)
    high_value = min(value for value, _ in highs)
    if low_value > high_value:
        return True
    if low_value < high_value:
        return False
    low_closed = all(inclusive for value, inclusive in lows if value == low_value)
    high_closed = all(inclusive for value, inclusive in highs if value == high_value)
    return not (low_closed and high_closed)


def _polarity_core(text: str) -> tuple[tuple[str, ...], int]:
    core, _ = _condition_parts(text)
    negative = _NEGATIVE_MODAL.search(core) is not None
    core = _NEGATIVE_MODAL.sub(" ", core)
    raw_tokens = [token for token in _tokens(core) if token not in _MODAL]
    action_matches = [index for index, token in enumerate(raw_tokens) if token in _OPPOSING_ACTIONS]
    polarity = -1 if negative else 1
    if len(action_matches) == 1:
        index = action_matches[0]
        canonical, action_polarity = _OPPOSING_ACTIONS[raw_tokens[index]]
        raw_tokens[index] = canonical
        polarity *= action_polarity
    return tuple(raw_tokens), polarity


def _condition_state(text: str) -> dict[str, Any] | None:
    """Recognize only a finite set of explicit, complementary if/when states."""
    marker = re.search(r"\b(?P<kind>if|when)\b", text, re.I)
    if marker is None:
        return None
    end = re.search(r"[,.!?;]", text[marker.end():])
    condition_end = marker.end() + end.start() if end else len(text)
    condition = text[marker.end():condition_end].strip()
    match = _CONDITION_STATE.fullmatch(condition)
    if match is None:
        return None
    return {
        "kind": marker["kind"].casefold(),
        "subject": " ".join(match["subject"].casefold().split()),
        "verb": match["verb"].casefold(),
        "state": match["state"].casefold(),
        "span": _span(text, marker.start(), condition_end),
    }


def _conditions_are_disjoint(left: str, right: str) -> bool:
    a, b = _condition_state(left), _condition_state(right)
    return bool(a and b and a["kind"] == b["kind"] and a["subject"] == b["subject"]
                and a["verb"] == b["verb"] and _OPPOSITE_STATES[a["state"]] == b["state"])


def _channel_kind(text: str) -> tuple[str, Mapping[str, Any]] | None:
    for channel, pattern in _CHANNELS.items():
        match = pattern.search(text)
        if match:
            return channel, _span(text, match.start(), match.end())
    return None


def _exclusive_channel_pair(left_text: str, right_text: str) -> tuple[Mapping[str, Any], Mapping[str, Any]] | None:
    """Find an explicit exclusive-channel policy opposed by a different send/notify action."""
    for policy_text, action_text in ((left_text, right_text), (right_text, left_text)):
        policy = _ONLY_CHANNEL.search(policy_text)
        action = re.search(r"\b(?:send|deliver|dispatch|notify)\b", action_text, re.I)
        action_channel = _channel_kind(action_text)
        if policy is None or action is None or action_channel is None:
            continue
        policy_channel_text = policy["channel"].casefold()
        policy_channel = "email" if "mail" in policy_channel_text else "sms" if policy_channel_text in {"sms", "text message", "text messages"} else "push"
        if policy_channel == action_channel[0]:
            continue
        policy_span = _span(policy_text, policy.start(), policy.end())
        action_span = action_channel[1]
        return (policy_span, action_span) if policy_text == left_text else (action_span, policy_span)
    return None


def _potential_pair_pattern(left: Mapping[str, Any], right: Mapping[str, Any]) -> dict[str, Any] | None:
    """Return evidence-backed ambiguity signals; never promote them to confirmed conflicts."""
    left_text, right_text = str(left["text"]), str(right["text"])
    channel_evidence = _exclusive_channel_pair(left_text, right_text)
    if channel_evidence:
        return {
            "explanation": "Potential cross-requirement channel conflict: one requirement requires a channel that differs from the explicitly exclusive approved outbound channel. Shared pilot applicability is not established; human review is required.",
            "evidence": channel_evidence,
            "comparison_kind": "exclusive_notification_channel",
        }
    for booking_text, peer_text in ((left_text, right_text), (right_text, left_text)):
        one = _RESERVE_SLOT.search(booking_text)
        many = _RESERVE_MULTIPLE.search(peer_text)
        if one and many and re.search(r"\bstudent\b", booking_text, re.I) and re.search(r"\bstudent\b", peer_text, re.I):
            booking_span, multiple_span = _span(booking_text, one.start(), one.end()), _span(peer_text, many.start(), many.end())
            return {
                "explanation": "Potentially related reservation limits: one appointment slot per reservation and a maximum number of future appointments at once may describe different scopes. Their compatibility is not inferred; human review is required.",
                "evidence": (booking_span, multiple_span) if booking_text == left_text else (multiple_span, booking_span),
                "comparison_kind": "reservation_cardinality_scope",
            }
    for measured_text, qualitative_text in ((left_text, right_text), (right_text, left_text)):
        measured = _MEASURED_RESPONSE.search(measured_text)
        qualitative = _QUALITATIVE_BUSY_PERFORMANCE.search(qualitative_text)
        if measured and qualitative and re.search(r"\b(?:search(?:es)?|requests?)\b", measured_text, re.I):
            measured_span = _span(measured_text, measured.start(), measured.end())
            qualitative_span = _span(qualitative_text, qualitative.start(), qualitative.end())
            return {
                "explanation": "Potentially related performance statements: a measured response-time requirement and a qualitative busy-period performance requirement may overlap, but no equivalence or shared threshold is established; human review is required.",
                "evidence": (measured_span, qualitative_span) if measured_text == left_text else (qualitative_span, measured_span),
                "comparison_kind": "measured_qualitative_performance_scope",
            }
    return None


def _pair_result(left: Mapping[str, Any], right: Mapping[str, Any]) -> dict[str, Any]:
    left_id, right_id = str(left["requirement_id"]), str(right["requirement_id"])
    left_text, right_text = str(left["text"]), str(right["text"])
    left_core, left_condition = _condition_parts(left_text)
    right_core, right_condition = _condition_parts(right_text)
    left_tokens, right_tokens = _tokens(left_text), _tokens(right_text)
    left_evidence, right_evidence = _span(left_text, 0, len(left_text)), _span(right_text, 0, len(right_text))

    left_policy, right_policy = _policy_definition(left_text), _policy_definition(right_text)
    if left_policy or right_policy:
        # Preserve explicit grammatical contradiction without treating an
        # unsupported definition form as an ordinary compatible upper bound.
        if not left_policy or not right_policy:
            ln, rn = _numeric_constraint(left_text), _numeric_constraint(right_text)
            if (ln and rn and ln["unit"] and ln["unit"] == rn["unit"]
                    and _literal_numeric_scope(left_text, ln) == _literal_numeric_scope(right_text, rn)
                    and _intervals_conflict(ln, rn)):
                return _result(left_id, right_id, "conflict",
                    "The explicit bounds on the same literal attribute, unit, and condition have no overlapping value.",
                    ln["span"], rn["span"])
            known = left_policy or right_policy
            unknown_text = right_text if left_policy else left_text
            positive_text = re.sub(r"\b(shall|must)\s+not(?=\s+be\b)", r"\1", unknown_text, count=1, flags=re.I)
            opposite = _policy_definition(positive_text) if positive_text != unknown_text else None
            if opposite and opposite["key"] == known["key"] and opposite["value"] == known["value"]:
                return _result(left_id, right_id, "conflict",
                    "Explicit opposite grammatical negation of the same policy definition and value under the same literal scope.",
                    left_evidence, right_evidence)
        if not left_policy or not right_policy or left_policy["key"] != right_policy["key"]:
            return _result(left_id, right_id, "unassessed",
                "Policy definitions have unmatched actors, predicates, objects, units, conditions or definition forms; no equivalence is inferred.",
                left_evidence, right_evidence)
        disagrees = left_policy["value"] != right_policy["value"]
        result = _result(left_id, right_id, "conflict" if disagrees else "consistent",
            "Conflicting authoritative policy definitions require human resolution. Neither value is selected as correct; this is a policy disagreement, not a proof of disjoint count intervals."
            if disagrees else "The same explicit policy definition assigns equivalent numeric values.",
            left_evidence, right_evidence)
        result.update(comparison_kind="authoritative_policy_definition", human_resolution_required=disagrees)
        if disagrees:
            result["conflict_kind"] = "policy_definition_disagreement"
        return result

    if left_tokens == right_tokens:
        return _result(left_id, right_id, "consistent", "The normalized obligations and conditions are identical.", left_evidence, right_evidence)

    left_numeric, right_numeric = _numeric_constraint(left_text), _numeric_constraint(right_text)
    if left_numeric and right_numeric and _numeric_core(left_text, left_numeric) == _numeric_core(right_text, right_numeric):
        if left_condition != right_condition:
            if _conditions_are_disjoint(left_text, right_text):
                return _result(left_id, right_id, "consistent",
                    "The same explicit numeric attribute is constrained under complementary, mutually exclusive states; the bounds apply to disjoint conditions.",
                    _span(left_text, 0, len(left_text)), _span(right_text, 0, len(right_text)))
            return _result(left_id, right_id, "unassessed", "Numeric constraints have different or unmatched conditions; overlap is not established.", left_numeric["span"], right_numeric["span"])
        if left_numeric["unit"] is None or right_numeric["unit"] is None or left_numeric["unit"] != right_numeric["unit"]:
            return _result(left_id, right_id, "potential_conflict", "The same apparent attribute has numeric constraints with missing or different units; compatibility cannot be determined.", left_numeric["span"], right_numeric["span"])
        if _intervals_conflict(left_numeric, right_numeric):
            return _result(left_id, right_id, "conflict", "The explicit bounds on the same attribute, unit, and condition have no overlapping value.", left_numeric["span"], right_numeric["span"])
        return _result(left_id, right_id, "consistent", "The explicit bounds on the same attribute, unit, and condition have a non-empty overlap.", left_numeric["span"], right_numeric["span"])

    left_polarity_core, left_polarity = _polarity_core(left_text)
    right_polarity_core, right_polarity = _polarity_core(right_text)
    if left_polarity_core and left_polarity_core == right_polarity_core:
        if left_condition != right_condition:
            if _conditions_are_disjoint(left_text, right_text):
                left_state, right_state = _condition_state(left_text), _condition_state(right_text)
                return _result(left_id, right_id, "consistent",
                    "The obligations apply under explicitly complementary states of the same condition subject; the opposite scopes are mutually exclusive.",
                    left_state["span"], right_state["span"])
            return _result(left_id, right_id, "unassessed", "The obligations have different conditions or scopes; the analyzer cannot establish whether they overlap.", left_evidence, right_evidence)
        if left_polarity != right_polarity:
            return _result(left_id, right_id, "conflict", "The requirements state the same obligation under the same condition with explicit opposite grammatical negation or a supported opposing action verb.", left_evidence, right_evidence)
        return _result(left_id, right_id, "consistent", "The requirements state the same explicitly worded obligation and condition.", left_evidence, right_evidence)

    potential = _potential_pair_pattern(left, right)
    if potential:
        result = _result(left_id, right_id, "potential_conflict", potential["explanation"],
                         potential["evidence"][0], potential["evidence"][1])
        result["comparison_kind"] = potential["comparison_kind"]
        return result
    return _result(left_id, right_id, "unassessed", "No supported comparison rule matched both requirements; no consistency conclusion is inferred.", None, None)


def _result(
    left_id: str,
    right_id: str,
    classification: str,
    explanation: str,
    left_evidence: Mapping[str, Any] | None,
    right_evidence: Mapping[str, Any] | None,
) -> dict[str, Any]:
    return {
        "requirement_ids": [left_id, right_id],
        "classification": classification,
        "analysis_state": "analyzed" if classification != "unassessed" else "unassessed",
        "explanation": explanation,
        "evidence": [
            {"requirement_id": req_id, **dict(span)}
            for req_id, span in ((left_id, left_evidence), (right_id, right_evidence))
            if span is not None
        ],
    }


def analyse_consistency(requirements: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Analyze all unordered pairs; retain unassessed pairs explicitly.

    Inputs require stable IDs and exact requirement text. Pair order follows
    source order, making output reproducible.
    """
    normalized: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, requirement in enumerate(requirements):
        if not isinstance(requirement, Mapping):
            raise TypeError(f"requirement at index {index} must be an object")
        requirement_id, text = requirement.get("requirement_id"), requirement.get("text")
        if not isinstance(requirement_id, str) or not requirement_id:
            raise ValueError(f"requirement at index {index} requires a non-empty requirement_id")
        if requirement_id in seen:
            raise ValueError(f"duplicate requirement_id: {requirement_id}")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"{requirement_id} requires non-empty text")
        seen.add(requirement_id)
        normalized.append({"requirement_id": requirement_id, "text": text})

    pairs = []
    for left, right in itertools.combinations(normalized, 2):
        pair = _pair_result(left, right)
        pair["applicability"] = _pair_applicability(left, right, pair)
        pairs.append(pair)
    incomplete = not normalized or any(pair["analysis_state"] == "unassessed" for pair in pairs)
    return {
        "policy_version": POLICY_VERSION,
        "analysis_state": "partially_analyzed" if incomplete else "analyzed",
        "requirements_analyzed": len(normalized),
        "pairs_analyzed": sum(pair["analysis_state"] == "analyzed" for pair in pairs),
        "pairs_unassessed": sum(pair["analysis_state"] == "unassessed" for pair in pairs),
        "pairs": pairs,
    }


def _pair_applicability(left: Mapping[str, str], right: Mapping[str, str], outcome: Mapping[str, Any]) -> dict[str, Any]:
    """Separate pair relevance evidence from consistency conclusions.

    Automatic output is limited to potentially-related or insufficient-evidence.
    Only a source-bound human review can establish not-applicable.
    """
    texts = [left["text"], right["text"]]
    if outcome["classification"] != "unassessed":
        status = "potentially_related"
        reason = f"A supported {outcome['classification']} comparison rule matched these requirements."
        signals = [str(outcome.get("comparison_kind", outcome["classification"]))]
    else:
        features = []
        for text in texts:
            tokens = set(_tokens(text))
            actors = {_ACTOR_TERMS[token] for token in tokens if token in _ACTOR_TERMS}
            actions = {_ACTION_TERMS[token] for token in tokens if token in _ACTION_TERMS}
            objects = {token for token in tokens if token not in _APPLICABILITY_STOP
                       and token not in _ACTOR_TERMS and token not in _ACTION_TERMS
                       and not token.isdigit()}
            _, condition = _condition_parts(text)
            conditions = set(condition.split()) - _APPLICABILITY_STOP
            numeric = _numeric_constraint(text)
            features.append({"actors": actors, "actions": actions, "objects": objects,
                             "conditions": conditions, "unit": numeric["unit"] if numeric else None})
        actor_overlap = features[0]["actors"] & features[1]["actors"]
        action_overlap = features[0]["actions"] & features[1]["actions"]
        object_overlap = features[0]["objects"] & features[1]["objects"]
        condition_overlap = features[0]["conditions"] & features[1]["conditions"]
        shared = sorted(object_overlap)
        same_numeric_unit = bool(features[0]["unit"] and features[0]["unit"] == features[1]["unit"])
        if ((action_overlap and object_overlap) or (action_overlap and actor_overlap and len(object_overlap) >= 2)
                or (condition_overlap and len(condition_overlap) >= 2 and object_overlap)
                or (same_numeric_unit and object_overlap)):
            status = "potentially_related"
            signals = []
            if actor_overlap:
                signals.append("actor:" + ",".join(sorted(actor_overlap)))
            if action_overlap:
                signals.append("action:" + ",".join(sorted(action_overlap)))
            if shared:
                signals.append("object_or_feature:" + ",".join(shared))
            if condition_overlap:
                signals.append("condition:" + ",".join(sorted(condition_overlap)))
            if same_numeric_unit:
                signals.append("numeric_unit:" + str(features[0]["unit"]))
            reason = "Explicit actor, action, object/feature, condition, or numeric evidence suggests this pair may share scope; no consistency verdict is established."
        else:
            status = "insufficient_evidence"
            reason = "Extracted actor/action/object/condition/numeric signals do not establish a meaningful comparison scope; this is not a finding of non-applicability."
            signals = []
    return {
        "status": status,
        "reason": reason,
        "signals": signals,
        "evidence": [
            {"requirement_id": row["requirement_id"], "start_offset": 0,
             "end_offset": len(row["text"]), "text": row["text"]}
            for row in (left, right)
        ],
    }


def consistency_for_requirement(
    requirement_id: str, analysis: Mapping[str, Any]
) -> dict[str, Any]:
    """Aggregate pair outcomes for one requirement without hiding uncertainty."""
    related: list[str] = []
    conflicts: list[dict[str, str]] = []
    relevant: list[Mapping[str, Any]] = []
    for pair in analysis.get("pairs", []):
        ids = pair.get("requirement_ids", [])
        if requirement_id not in ids:
            continue
        other_id = ids[1] if ids[0] == requirement_id else ids[0]
        relevant.append(pair)
        if pair.get("classification") != "unassessed":
            related.append(other_id)
        if pair.get("classification") == "conflict":
            evidence_text = "; ".join(
                f'{item["requirement_id"]}: {item["text"]!r}'
                for item in pair.get("evidence", [])
            )
            conflicts.append({
                "with_requirement_id": other_id,
                "explanation": (
                    str(pair.get("explanation", "Explicit contradiction detected."))
                    + (f" Evidence: {evidence_text}." if evidence_text else "")
                ),
            })

    no_peers = (analysis.get("requirements_analyzed") == 1
                and analysis.get("pairs") == [] and analysis.get("pairs_unassessed") == 0)
    # A verified one-row document has no peer obligation to compare. This
    # vacuous coverage result does not classify any unknown pair as consistent.
    if no_peers:
        status = "consistent"
    elif conflicts:
        status = "conflict"
    elif any(pair.get("classification") == "potential_conflict" for pair in relevant):
        status = "potential_conflict"
    elif relevant and all(pair.get("classification") == "consistent" for pair in relevant):
        status = "consistent"
    else:
        # The frozen contract has no unassessed status. Keep its current
        # conservative sentinel and record the real state in diagnostics.
        status = "potential_conflict"

    if no_peers:
        check = "pass"
    elif conflicts:
        check = "fail"
    elif any(pair.get("analysis_state") == "unassessed" for pair in relevant) or not relevant:
        check = "skipped"
    elif status == "consistent":
        check = "pass"
    else:
        check = "skipped"
    return {
        "status": status,
        "related_requirement_ids": sorted(set(related)),
        "conflicts": conflicts,
        "check": check,
        "analysis_state": "analyzed" if check != "skipped" else "partially_analyzed",
        "requirements_analyzed": analysis.get("requirements_analyzed", 0),
        "pairs_unassessed": sum(
            pair.get("analysis_state") == "unassessed" for pair in relevant
        ),
        "pairs": [dict(pair) for pair in relevant],
    }
