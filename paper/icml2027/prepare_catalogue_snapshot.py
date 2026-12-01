#!/usr/bin/env python3
"""Freeze paper statistics from a hash-verified published atlas checkout.

Run with --checkout pointing to a prepared checkout containing the sources named by
atlas/snapshot.json. This only writes paper analysis files; no model calls,
property calculations, atlas writes or website rebuilds occur.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkout', type=Path, required=True)
    parser.add_argument('--date', required=True, help='Snapshot access date, YYYY-MM-DD')
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    descriptor = json.loads((ROOT / 'atlas/snapshot.json').read_text())
    paths = [checkout / 'atlas' / name for name in ['catalogue.json', 'literature_links.json']]
    inputs = {}
    for path in paths:
        digest = sha256(path.read_bytes()).hexdigest()
        assert digest == descriptor['sources'][path.name]['sha256'], path
        inputs[str(path.relative_to(ROOT))] = digest
    source = json.loads(paths[0].read_text())
    export_path = checkout / 'website/field-catalogue.json'
    data = json.loads(export_path.read_text())
    inputs[str(export_path.relative_to(ROOT))] = sha256(export_path.read_bytes()).hexdigest()
    print('Verified published sources; loading their prepared structural export.', flush=True)
    source_models = {m['id']: m for m in source['entries']}
    assert {m['id'] for m in data['entries']} == set(source_models)
    for model in data['entries']:
        original = source_models[model['id']]
        assert model['specification'] == original['specification']
        assert set(model['paperIds']) == {r['paper_id'] for r in original['references']}
    assert {p['id'] for p in data['papers']} == {p['id'] for p in source['papers']}
    assert len(data['entries']) == descriptor['counts']['entries']
    assert len(data['papers']) == descriptor['counts']['papers']
    import runpy
    namespace = runpy.run_path(str(HERE / 'analyze_catalogue.py'), run_name='paper_census')
    census, generated_tex = namespace['census'], namespace['generated_tex']
    result = census(source_path=paths[0], data=data)
    print('Structural census complete:', result['counts'], flush=True)
    rows = {m['id']: {'model_id': m['id'], 'name': m['name'], 'papers': len(m['paperIds']),
                      'paper_ids': sorted(m['paperIds'])} for m in data['entries']}
    taxonomies = {}
    for kind in ['problems', 'mechanisms']:
        print('Preparing published', kind, flush=True)
        asset = checkout / 'website' / ('problem-data.js' if kind == 'problems' else 'mechanism-data.js')
        raw = asset.read_bytes()
        inputs[str(asset.relative_to(ROOT))] = sha256(raw).hexdigest()
        text = raw.decode()
        payload = json.loads(text[text.index('=') + 1:].strip().removesuffix(';'))
        assert payload['currentCatalogueSha256'] == descriptor['sources']['catalogue.json']['sha256']
        assert payload['literatureLinksSha256'] == descriptor['sources']['literature_links.json']['sha256']
        assessed = set(payload['assessed'])
        assert assessed <= set(rows) and set(payload['links']) <= assessed
        taxonomies[kind] = payload[kind]
        allowed = {term['id'] for term in payload[kind]}
        for key, row in rows.items():
            terms = sorted(payload['links'].get(key, {})) if key in assessed else None
            assert terms is None or set(terms) <= allowed
            row[kind + '_ids'] = terms
        print(kind, 'assessed entries:', len(assessed), flush=True)
    papers = [{'paper_id': p['id'], 'arxiv': p['arxiv'], 'title': p['title'],
               'entry_ids': sorted(p['entryIds']), 'models': len(p['entryIds'])}
              for p in data['papers'] if p['entryIds']]
    frozen = {'schema_version': 'paper-catalogue-statistics-inputs-1', 'snapshot': descriptor,
              'snapshot_access_date': args.date, 'input_sha256': inputs,
              'models': list(rows.values()), 'papers': papers, 'taxonomies': taxonomies}
    (HERE / 'data/catalogue_statistics_inputs.json').write_text(json.dumps(frozen, ensure_ascii=False, indent=2) + '\n')
    (HERE / 'data/catalogue_snapshot.json').write_text(json.dumps(descriptor, indent=2) + '\n')
    (HERE / 'census.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    for name, text in generated_tex(result).items():
        (HERE / 'data' / name).write_text(text)
    print('Saved consistent published snapshot inputs.', flush=True)


if __name__ == '__main__':
    main()
