"""Literature authors and their distinct Atlas theories, without activity history."""
from collections import defaultdict
import unicodedata

from .paper_authorship import author_id, normalized_name


def directory(data):
    authors = {a['id']: a for a in data.get('authors', [])}
    entries = {e['id']: e for e in data['entries']}
    groups, rows = {}, defaultdict(dict)
    # Legacy exports may contain contribution links or source-scoped author IDs.
    # They never create contributor profiles or duplicate entries in this view.
    links = sorted(data.get('entry_authors', []), key=lambda link: (
        link['entry_id'], link['author_id']))
    for link in links:
        if link.get('role', 'paper_author') not in {'paper_author', 'earliest_paper_author', 'original_proposer', 'literature_proposer'}:
            continue
        author, entry = authors[link['author_id']], entries[link['entry_id']]
        if author.get('kind', 'human') != 'human' or not any(c.isalpha() for c in author['name']):
            continue
        name = normalized_name(author['name'])
        identifier = author_id(name)
        groups.setdefault(identifier, {'id': identifier, 'name': name, 'orcid': author.get('orcid')})
        source = entry.get('author_credit') or entry.get('associated_paper_credit') or {}
        rows[identifier].setdefault(entry['id'], {
            'entry_id': entry['id'], 'entry_name': entry['name'],
            'date': source.get('date'), 'date_precision': source.get('date_precision'),
            'source': {k: source[k] for k in ('title', 'url') if k in source}})
    summaries, entries_by_author = [], {}
    for identifier, author in groups.items():
        items = sorted(rows[identifier].values(), key=lambda row: (
            row.get('date') or '9999', row['entry_name'].casefold(), row['entry_id']))
        entries_by_author[identifier] = items
        summaries.append({**author, 'entryCount': len(items)})
    summaries.sort(key=lambda a: (unicodedata.normalize('NFKD', a['name']).casefold(), a['id']))
    return summaries, entries_by_author
