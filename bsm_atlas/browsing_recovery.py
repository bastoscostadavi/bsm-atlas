"""Conservative, mechanical recovery of browsing result formatting errors."""
from collections import defaultdict
from copy import deepcopy
import re

from .browsing_research import validate_result


def recover_result(result, entry, tool_log):
    """Return a validated copy and an audit trail, or decline unsafe repairs.

    This does not establish scientific correctness or modify source metadata.
    """
    repaired = deepcopy(result)
    actions = []
    # Check identity and the transport receipt before any normalization.
    if not tool_log or any(repaired.get(k) != entry.get(k) for k in ('entry_id', 'fingerprint')):
        raise ValueError('Missing browsing receipt or result identity mismatch')
    if repaired.get('decision') == 'documented_use' and repaired.get('proposals'):
        proposals = repaired['proposals']
        existing = repaired.get('documented_uses', [])
        if not isinstance(proposals, list) or not isinstance(existing, list):
            raise ValueError('Invalid documented use container')
        source_ids = {s.get('source_id') for s in repaired.get('sources', [])}
        for proposal in proposals:
            source_id = proposal.get('source_id')
            if not source_id or source_id not in source_ids:
                raise ValueError('Unbound documented use source')
            for evidence in proposal.get('evidence', []):
                if evidence.get('source_id') != source_id or not evidence.get('locator') or not evidence.get('quote'):
                    raise ValueError('Unbound documented use evidence')
        repaired['documented_uses'] = existing + proposals
        repaired['proposals'] = []
        actions.append({'action': 'move_proposals_to_documented_uses', 'count': len(proposals)})
    if repaired.get('decision') == 'supported_proposal':
        by_source = defaultdict(list)
        for proposal in repaired.get('proposals', []):
            for evidence in proposal.get('evidence', []):
                quote = evidence.get('quote')
                if not isinstance(quote, str):
                    raise ValueError('Invalid excerpt')
                spans = list(re.finditer(r'\S+', quote))
                by_source[evidence.get('source_id')].append((evidence, spans))
        for source_id, excerpts in by_source.items():
            if sum(len(spans) for _, spans in excerpts) <= 24:
                continue
            minimum = sum(min(len(spans), 8) for _, spans in excerpts)
            if minimum > 24:
                raise ValueError('Cannot shorten excerpts without discarding evidence')
            remaining = 24 - minimum
            for evidence, spans in excerpts:
                keep = min(len(spans), 8)
                extra = min(remaining, len(spans) - keep)
                keep += extra
                remaining -= extra
                if keep < len(spans):
                    original = evidence['quote']
                    evidence['quote'] = original[:spans[keep - 1].end()]
                    actions.append({'action': 'shorten_excerpt', 'source_id': source_id,
                                    'locator': evidence.get('locator'), 'original': original,
                                    'retained': evidence['quote']})
    try:
        validate_result(repaired, entry, tool_log)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError('Malformed browsing result') from exc
    return repaired, actions
