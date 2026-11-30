"""A display directory of recorded names; source identities stay separate."""
from collections import defaultdict
from hashlib import sha256
import json
import unicodedata


def directory(data):
    authors = {a['id']: a for a in data.get('authors', [])}
    entries = {e['id']: e for e in data['entries']}
    groups, credits = {}, defaultdict(list)
    for link in data.get('entry_authors', []):
        author, entry = authors[link['author_id']], entries[link['entry_id']]
        if not any(c.isalpha() for c in author['name']):continue
        name = unicodedata.normalize('NFC', author['name'])
        key = [author['kind'], name, author.get('orcid'), author.get('provider'), author.get('model')]
        identifier = 'name-' + sha256(json.dumps(key, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
        groups.setdefault(identifier, {**author, 'id': identifier, 'name': name})
        review = entry.get('attribution_review', {})
        literature = link['role'] in {'original_proposer', 'literature_proposer'}
        proposals = (review.get('proposals', []) if review.get('decision') in {'confirmed', 'corrected'}
                     else [entry.get('attribution', {}).get('original_proposal')])
        proposal = next((p for p in proposals if p and p.get('evidence') == link.get('evidence')
                         and p.get('date') == link.get('date')), {}) if literature else {}
        fallback = link['role'] in {'earliest_paper_author','paper_author'}
        if fallback:
            proposal = entry.get('author_credit') or entry.get('associated_paper_credit', {})
        credits[identifier].append({
            'entry_id': entry['id'], 'entry_name': entry['name'], 'role': link['role'],
            'date': link.get('date'), 'date_precision': link.get('date_precision'),
            'recorded_at': link.get('recorded_at'), 'author_id': link['author_id'],
            'source': {k: proposal[k] for k in ('title', 'url') if k in proposal},
            'assessment': 'associated_paper' if fallback else ('terra_reviewed' if review.get('decision') in {'confirmed', 'corrected'}
                           else 'first_pass') if literature else 'recorded_event'})
    summaries = []
    for identifier, author in groups.items():
        rows = credits[identifier]
        rows.sort(key=lambda r: (r.get('date') or '9999', r['entry_name'].casefold(), r['entry_id'], r['role'], r['author_id']))
        summaries.append({**author, 'entryCount': len({r['entry_id'] for r in rows}),
                          'creditCount': len(rows),
                          'paperCount': len({r['source']['url'] for r in rows if r['source'].get('url')})})
    summaries.sort(key=lambda a: (unicodedata.normalize('NFKD', a['name']).casefold(), a['id']))
    return summaries, credits
