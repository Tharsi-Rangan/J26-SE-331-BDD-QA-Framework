"""Regression coverage for wrapped conditional obligations and zero-peer review."""
import copy
import json

import pytest

from c1_requirement_quality.analysis.consistency_analyser import analyse_consistency, consistency_for_requirement
from c1_requirement_quality.analysis.tier_classifier import classify_tier
from c1_requirement_quality.rag.fact_extractor import extract_facts
from c1_requirement_quality.rag.indexer import index_srs
from c1_requirement_quality.rag.verifier import FactVerifier, VerificationOutcome
from c1_requirement_quality.rag.candidate_validation import verification_policy, is_historical_policy, _canonical
from c1_requirement_quality.source_integrity import sha256
from test_candidate_validation import context

CLAIM = 'When a catalogue search returns zero matches, the system shall display "No results found".'
OVERVIEW = 'System Overview:\nThe library system supports catalogue searches.\nWhen a search returns zero matches, the required\nmessage is "No results found".'
PASSAGE = 'Functional Requirements:\nFR-01: When a catalogue search returns zero matches,\nthe system shall display "No results found".'


def test_overview_is_indexed_and_exact_wrapped_requirement_keeps_attributed_quote():
    source = 'Library Management System\n\n' + OVERVIEW + '\n\n' + PASSAGE
    chunks = index_srs(source)
    assert [c.text for c in chunks] == ['Library Management System', OVERVIEW, PASSAGE]
    result = FactVerifier().verify(extract_facts(CLAIM, use_spacy=False)[0], chunks)
    assert result.outcome is VerificationOutcome.SUPPORTED
    assert result.evidence_ids == (chunks[-1].chunk_id,)
    for assessment in result.evidence_assessments:
        chunk = next(c for c in chunks if c.chunk_id == assessment['chunk_id'])
        assert chunk.text[assessment['start_offset']:assessment['end_offset']] == assessment['source_quote']
    # The paraphrased overview is not granted applicability merely by retrieval.
    assert result.evidence_assessments[1]['outcome'] == 'INCONCLUSIVE'


@pytest.mark.parametrize('change', [
    lambda p: p.replace('zero matches', 'one match'),
    lambda p: p.replace('No results found', 'Results found'),
    lambda p: p.replace('FR-01:', 'UNKNOWN-01:'),
    lambda p: p.replace('Functional Requirements:', 'Unverified assertion:'),
    lambda p: p + '\nThe system shall also delete the catalogue.',
    lambda p: p + '\nThe retention period is [TBD].',
])
def test_structural_view_does_not_drop_changed_conditions_messages_or_extra_obligations(change):
    result = FactVerifier().verify(extract_facts(CLAIM, use_spacy=False)[0], index_srs(change(PASSAGE)))
    assert result.outcome is VerificationOutcome.INCONCLUSIVE


@pytest.mark.parametrize('negative', [False, True])
@pytest.mark.parametrize('quote', ['"', "'", 'curly'])
def test_quoted_negative_message_does_not_negate_display_obligation(negative, quote):
    left, right = ('“', '”') if quote == 'curly' else (quote, quote)
    text = CLAIM.replace('"No results found"', left + 'No results found' + right)
    if negative:
        text = text.replace('shall display', 'shall not display')
    fact = extract_facts(text, use_spacy=False)[0]
    assert fact.is_negated is negative
    assert text[fact.start_offset:fact.end_offset] == fact.text
    assert 'No results found' in fact.target
    assert fact.conditions == ('When a catalogue search returns zero matches',)


def test_negative_condition_keeps_main_prohibition_and_true_opposite_remains_conflict():
    positive = 'When no matches exist, the system shall display "No results found".'
    negative = positive.replace('shall display', 'shall not display')
    assert not extract_facts(positive, use_spacy=False)[0].is_negated
    assert extract_facts(negative, use_spacy=False)[0].is_negated
    result = FactVerifier().verify(extract_facts(positive, use_spacy=False)[0], index_srs(negative))
    assert result.outcome is VerificationOutcome.CONTRADICTED


def test_zero_peers_are_not_an_unassessed_pair_or_conflict_and_tier_uses_existing_rule():
    analysis = analyse_consistency([{'requirement_id': 'R1', 'text': CLAIM}])
    consistency = consistency_for_requirement('R1', analysis)
    assert analysis['analysis_state'] == 'analyzed'
    assert consistency['status'] == 'consistent' and consistency['check'] == 'pass'
    assert consistency['pairs'] == [] and consistency['pairs_unassessed'] == 0
    assert consistency['related_requirement_ids'] == [] and consistency['conflicts'] == []
    grounded = FactVerifier().verify(extract_facts(CLAIM, use_spacy=False)[0], index_srs(PASSAGE))
    assert grounded.outcome is VerificationOutcome.SUPPORTED
    tier = classify_tier([], {'status': 'supported', 'evidence': [{'chunk_id': grounded.evidence_ids[0], 'text': PASSAGE}]}, consistency)
    assert tier['tier'] == 'TIER_1_AUTO_REFINE'
    unknown = consistency_for_requirement('R1', analyse_consistency([
        {'requirement_id': 'R1', 'text': CLAIM}, {'requirement_id': 'R2', 'text': 'The system shall retain audit records.'}]))
    assert unknown['pairs_unassessed'] == 1 and unknown['check'] == 'skipped'
    assert classify_tier([], {'status': 'supported', 'evidence': [{'text': PASSAGE}]}, unknown)['tier'] == 'TIER_2_CLARIFY'


def test_pre_fix_receipt_policy_is_historical_only():
    current = verification_policy()
    old = copy.deepcopy(current['configuration'])
    old.update(symbolic='literal-identifiers-and-safe-numeric-negation-v4',
               applicability='literal-identifiers-and-scoped-negation-v4', fact_extraction='rule-based-no-spacy-v1')
    historical = {'version': 1, 'configuration': old, 'sha256': sha256(_canonical(old))}
    assert historical != current and is_historical_policy(historical)
    assert not is_historical_policy(current)


def test_empty_document_does_not_receive_zero_peer_pass():
    result = consistency_for_requirement('missing', analyse_consistency([]))
    assert result['check'] == 'skipped'


def test_historical_receipt_requires_new_validation(context):
    from c1_requirement_quality.rag import candidate_validation as service
    from test_candidate_validation import publish
    artifact, source, rid, out, control, factory = context
    publish(context)
    record = json.loads(out.read_bytes())
    old = record['binding']['verification_policy']['configuration']
    old.update(symbolic='literal-identifiers-and-safe-numeric-negation-v4',
               applicability='literal-identifiers-and-scoped-negation-v4', fact_extraction='rule-based-no-spacy-v1')
    record['binding']['verification_policy']['sha256'] = sha256(_canonical(old))
    # Simulate a genuinely retained pre-fix receipt in this disposable test only.
    out.write_bytes(_canonical(record))
    analyses = control['analyses']
    with pytest.raises(service.HistoricalCandidatePolicyError, match='revalidation required'):
        service.load_candidate_validation(out, artifact, source, rid, record['candidate_text'],
            expected_sha256=sha256(out.read_bytes()), analyser_factory=factory)
    assert control['analyses'] == analyses


def test_grounding_blocker_without_questions_routes_to_evidence():
    from types import SimpleNamespace
    from c1_requirement_quality.tui import SessionScreen
    screen = SessionScreen(SimpleNamespace(pending=None))
    screen.data = {'requirements': [{'requirement_id': 'R1', 'original_text': CLAIM,
        'grounding': {'status': 'unsupported'}, 'tier': 'TIER_2_CLARIFY', 'defects': []}]}
    screen.state = {'requirements': {'R1': {'questions': {}, 'answers': [], 'clarification_requested': False,
        'escalation_active': False, 'candidates': {}, 'selected_candidate_id': None}}}
    screen.published_ids = screen.approved_ids = screen.human_consistency = set()
    label, action = screen.next_review_action('R1')
    assert 'source-grounding' in label and 'no clarification question' in label
    assert action == screen.evidence
