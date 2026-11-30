"""Dates, source URLs and chronological order for ordinary publications."""
import re


def paper_url(paper):
    return paper.get('url') or 'https://arxiv.org/abs/' + paper['arxiv']


def paper_date(paper):
    if paper.get('date'):
        return paper['date'], paper['date_precision']
    suffix = paper['arxiv'].split('/')[-1]
    year = int(suffix[:2])
    return f'{1900 + year if year >= 91 else 2000 + year:04d}-{suffix[2:4]}', 'month'


def paper_order(paper):
    value, _ = paper_date(paper)
    identifier = paper.get('arxiv', '')
    suffix = re.sub(r'v\d+$', '', identifier.split('/')[-1])
    sequence = int(suffix.replace('.', '')[4:]) if suffix else 0
    return (value[:7], value[8:10] if len(value) >= 10 else '00',
            identifier.split('/')[0] if '/' in identifier else '', sequence,
            identifier or paper_url(paper), paper.get('id', ''))
