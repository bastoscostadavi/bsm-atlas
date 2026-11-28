"""Normalized authors and entry-author links, outside mathematical identity.

Unidentified literature authors are scoped to their source publication: a name
match alone must not assert that two people in different papers are identical.
AI identity includes the provider and exact model identifier. ORCIDs are never
inferred from names.
"""
from hashlib import sha256
import json
import re
import unicodedata


def _key(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':')).encode()).hexdigest()


def attach_review(entry, reviews):
    """Attach only a review of this exact specification and first-pass record."""
    entry.pop('attribution_review', None)
    record = entry.get('attribution')
    review = reviews.get(entry['id'])
    if (record and review and review.get('fingerprint') == entry['identity']['fingerprint']
            and review.get('luna_sha256') == _key(record)):
        entry['attribution_review'] = review


def credited_proposal(attribution, review=None):
    """A flagged investigation never creates a proposer link, even if stale."""
    if review:
        if review.get('decision') in {'confirmed', 'corrected'}:
            return next(iter(review.get('proposals', [])), None)
        if review.get('decision') in {'rejected', 'needs_evidence'}:
            return None
    attribution = attribution or {}
    if attribution.get('status') == 'needs_investigation':
        return None
    priority = attribution.get('priority_check')
    if re.fullmatch(r'oldest-paper-priority-\d+', str(attribution.get('protocol', ''))) or priority is not None:
        if attribution.get('status') != 'researched' or (priority or {}).get('decision') != 'self_proposed':
            return None
    return attribution.get('original_proposal')


def authorship_data(entries):
    authors, links = {}, {}

    def author(actor, scope):
        if (not isinstance(actor, dict) or actor.get('kind') not in {'human', 'ai', 'import'}
                or not isinstance(actor.get('name'), str) or not actor['name'].strip()):
            raise ValueError('Authors require a supported kind and a nonempty name')
        if actor['kind'] == 'ai':
            if any(not isinstance(actor.get(key), str) or not actor[key].strip() for key in ('provider', 'model')):
                raise ValueError('AI authors require an explicit provider and model')
        elif any(actor.get(key) is not None for key in ('provider', 'model')):
            raise ValueError('Provider and model belong to AI authors')
        if actor.get('orcid') is not None and (actor['kind'] != 'human' or not isinstance(actor['orcid'], str)
                or not re.fullmatch(r'\d{4}-\d{4}-\d{4}-\d{3}[\dX]', actor['orcid'])):
            raise ValueError('ORCID requires a human author and a canonical identifier')
        name = ' '.join(actor['name'].split())
        orcid = actor.get('orcid')
        identity = ({'orcid': orcid} if orcid else {
            'kind': actor['kind'], 'name': unicodedata.normalize('NFC', name),
            'provider': actor.get('provider'), 'model': actor.get('model'),
            'scope': scope if actor['kind'] != 'ai' else None})
        identifier = 'author-' + _key(identity)
        record = {'id': identifier, 'kind': actor['kind'], 'name': name,
                  'orcid': orcid, 'provider': actor.get('provider'), 'model': actor.get('model')}
        authors.setdefault(identifier, record)
        return identifier

    def link(entry_id, author_id, role, date, precision, event_id, evidence, recorded_at):
        record = {'entry_id': entry_id, 'author_id': author_id, 'role': role,
                  'date': date, 'date_precision': precision, 'event_id': event_id,
                  'evidence': evidence, 'recorded_at': recorded_at}
        record['id'] = 'entry-author-' + _key(record)
        links[record['id']] = record

    for entry in entries:
        attribution = entry.get('attribution') or {}
        review = entry.get('attribution_review') or {}
        proposal = credited_proposal(attribution, review)
        proposals = review.get('proposals', []) if review.get('decision') in {'confirmed', 'corrected'} else ([proposal] if proposal else [])
        for proposal in proposals:
            names = proposal.get('authors')
            # Legacy free-text bibliography is intentionally not split on commas
            # or "and": those characters also occur inside author names.
            if isinstance(names, list):
                for name in names:
                    if not isinstance(name, str) or not name.strip():
                        raise ValueError('Original proposers require individual nonempty author names')
                    identifier = author({'kind': 'human', 'name': name}, proposal['url'])
                    role = 'literature_proposer' if proposal.get('claim') == 'documented_proposal' else 'original_proposer'
                    link(entry['id'], identifier, role, proposal['date'],
                         proposal['date_precision'], None, proposal['evidence'],
                         (review.get('repaired_at') or review.get('reviewed_at')) if review.get('decision') in {'confirmed', 'corrected'} else attribution.get('investigated_at'))
        for event in entry.get('contributions', []):
            identifier = author(event['actor'], 'atlas')
            role = {'proposed': 'atlas_proposer', 'added': 'atlas_adder',
                    'reviewed': 'reviewer'}[event['action']]
            evidence = [{'note': event['note']}] if 'note' in event else []
            link(entry['id'], identifier, role, event['at'], 'timestamp', event['id'],
                 evidence, event.get('recorded_at'))
    return {'authors': sorted(authors.values(), key=lambda x: x['id']),
            'entry_authors': sorted(links.values(), key=lambda x: x['id'])}
