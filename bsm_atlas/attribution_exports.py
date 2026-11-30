"""Refresh provenance without repeating unchanged physics calculations.

The fast path requires an identical source snapshot and checks every source
record against the compiled export. It never edits specifications or computed
properties. A changed source uses the ordinary full build instead.
"""
import json
from pathlib import Path

from .catalogue import ROOT, SOURCE
from .attribution_research import STORE, load_attributions
from .authorship import authorship_data, attach_review, attach_associated_paper_credit
from .attribution_review import load_reviews


def cached_data(source_path=SOURCE, export_dir=None, attribution_path=STORE, review_path=ROOT / 'atlas/attribution_reviews.json'):
    from .build import VERSION
    export_dir = Path(export_dir or ROOT / 'website')
    raw_export = export_dir / 'catalogue.json'
    compiled = export_dir / 'field-catalogue.json'
    if not raw_export.is_file() or not compiled.is_file():
        return None
    raw = Path(source_path).read_bytes()
    if raw_export.read_bytes() != raw:
        return None
    source = json.loads(raw)
    data = json.loads(compiled.read_bytes())
    if data.get('schema_version') != 'bsm-atlas-export-1':
        return None
    entries = {e['id']: e for e in data.get('entries', [])}
    papers = {p['id']: p for p in data.get('papers', [])}
    if (len(entries) != len(data.get('entries', [])) or len(papers) != len(data.get('papers', []))
            or len(entries) != len(source['entries']) or len(papers) != len(source['papers'])):
        return None
    for entry in source['entries']:
        built = entries.get(entry['id'])
        if built is None or any(built.get(key) != value for key, value in entry.items()):
            return None
        # A compiled source field removed from today's source cannot survive.
        if any(key in built and key not in entry for key in ('aliases', 'completion_assumed', 'contributions')):
            return None
        fingerprint = built.get('identity', {}).get('fingerprint')
        if not fingerprint or built.get('properties', {}).get('fingerprint') != fingerprint:
            return None
    for paper in source['papers']:
        built = papers.get(paper['id'])
        if built is None or {key: value for key, value in built.items() if key != 'entryIds'} != paper:
            return None
    attributions = load_attributions(attribution_path)
    reviews = load_reviews(review_path)
    for entry in data['entries']:
        entry.pop('attribution', None)
        record = attributions.get(entry['id'])
        if record and record['fingerprint'] == entry['identity']['fingerprint']:
            entry['attribution'] = record
        attach_review(entry, reviews)
        attach_associated_paper_credit(entry, papers)
    data.update(authorship_data(data['entries']))
    data['version'] = VERSION
    return data
