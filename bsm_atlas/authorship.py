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


def attach_associated_paper_credit(entry, papers):
    """Fallback bibliography credit; it makes no model or priority assertion.

    Select from the actual linked papers, rather than a research packet's
    possibly incomplete list. Recompute on every build so a supported proposal
    or a changed association supersedes the fallback automatically.
    """
    from .attribution_research import paper_order, arxiv_month
    entry.pop('associated_paper_credit', None)
    if credited_proposal(entry.get('attribution'), entry.get('attribution_review')):
        return
    linked = [papers[ref['paper_id']] for ref in entry.get('references', [])]
    if not linked:
        return
    paper = min(linked, key=paper_order)
    raw = paper['authors']
    # Some legacy arXiv records appended page-count metadata to the author
    # field. It is not a person; retain the raw field in the audit record.
    author_text = re.sub(r'\s+Pages\s*,?\s*:\s*,?\s*\d+\s+pages\s*$', '', raw, flags=re.I)
    # Catalogue arXiv metadata joins author names with commas; older curated
    # records also use "and". Preserve suffixes that belong to the prior name.
    names = []
    for part in re.split(r'\s*(?:,|;|\band\b|&)\s*', author_text):
        part = part.strip()
        if not part:
            continue
        if names and re.fullmatch(r'(?:Jr\.?|Sr\.?|II|III|IV)', part):
            names[-1] += ', ' + part
        else:
            names.append(part)
    if not names:
        raise ValueError('Earliest associated paper has no authors: ' + paper['id'])
    url = 'https://arxiv.org/abs/' + paper['arxiv']
    entry['associated_paper_credit'] = {
        'policy': 'earliest-associated-paper-1', 'paper_id': paper['id'],
        'arxiv': paper['arxiv'], 'title': paper['title'], 'url': url,
        'authors': names, 'authors_metadata': raw,
        'date': arxiv_month(paper['arxiv']), 'date_precision': 'month',
        'date_basis': 'arxiv_submission_month',
        'evidence': [{'paper_id': paper['id'], 'url': url,
                      'locator': 'Catalogue paper metadata',
                      'note': 'Authors of the earliest associated paper; original proposal and exact model match are not established by this credit.'}],
    }
    if author_text != raw:
        entry['associated_paper_credit']['metadata_note'] = 'Removed trailing page-count text from the legacy author field.'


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
        fallback = entry.get('associated_paper_credit') if not proposal else None
        if fallback:
            for name in fallback['authors']:
                identifier = author({'kind': 'human', 'name': name}, fallback['url'])
                link(entry['id'], identifier, 'earliest_paper_author', fallback['date'],
                     fallback['date_precision'], None, fallback['evidence'], None)
        for event in entry.get('contributions', []):
            identifier = author(event['actor'], 'atlas')
            role = {'proposed': 'atlas_proposer', 'added': 'atlas_adder',
                    'reviewed': 'reviewer'}[event['action']]
            evidence = [{'note': event['note']}] if 'note' in event else []
            link(entry['id'], identifier, role, event['at'], 'timestamp', event['id'],
                 evidence, event.get('recorded_at'))
    return {'authors': sorted(authors.values(), key=lambda x: x['id']),
            'entry_authors': sorted(links.values(), key=lambda x: x['id'])}
