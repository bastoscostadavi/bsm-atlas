#!/usr/bin/env python3
"""Freeze paper statistics from a hash-verified published atlas checkout.

Run with --checkout pointing to a prepared checkout containing the sources named by
atlas/snapshot.json. Use --manifest data/manifest.json when freezing a published
website bundle with title/abstract topics. This only writes paper analysis files; no model calls,
property calculations, atlas writes or website rebuilds occur.
"""
import argparse
from collections import defaultdict
import gzip
import re
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))


def freeze_map(data, map_values, website, inputs):
    """Keep just the public map inputs and the website renderer that interprets them."""
    fields = {
        'entries': ('id', 'name', 'coreId', 'fullAlgebraId', 'referenceCount'),
        'cores': ('id', 'semisimpleId'),
        'fullAlgebras': ('id', 'algebra', 'semisimpleId', 'abelianRank'),
        'semisimpleAlgebras': ('id', 'algebra', 'factors'),
    }
    chart = {k: [{field: row[field] for field in keys} for row in data[k]]
             for k, keys in fields.items()}
    assert len(chart['entries']) == len(map_values['dimensions']) == len(map_values['firstYears'])
    index = (website / 'index.html').read_text()
    renderer = {}
    for name in ('atlas-map.js', 'field-catalogue.css'):
        raw = (website / name).read_bytes()
        digest = sha256(raw).hexdigest()
        deployed = re.search(re.escape(name) + r'\?v=([0-9a-f]+)', index)
        if deployed and not digest.startswith(deployed[1]):
            raise ValueError(f'{name} differs from the website version in index.html')
        renderer[name] = raw.decode()
        inputs[name] = digest
    payload = {'chart': chart, 'values': map_values, 'renderer': renderer,
               'sha256': {name: inputs[name] for name in renderer}}
    raw = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()
    (HERE / 'data/atlas_map_inputs.json.gz').write_bytes(gzip.compress(raw, mtime=0))


def consolidate_summary(data, map_values, source, audit):
    """Project the original website memberships onto the verified merge groups."""
    entries = {entry['id']: entry for entry in source['entries']}
    redirect = {row['id']: group[0]['id'] for group in audit['groups'] for row in group[1:]}
    original = data['entries']
    assert set(entries).isdisjoint(redirect)
    assert {row['id'] for row in original} == set(entries) | set(redirect)
    papers = defaultdict(set)
    first_year = {}
    for row, year in zip(original, map_values['firstYears'], strict=True):
        retained = redirect.get(row['id'], row['id'])
        papers[retained].update(row['paperIds'])
        if year is not None:
            first_year[retained] = min(year, first_year.get(retained, year))
    keep = [row['id'] in entries for row in original]
    data['entries'] = [row for row, retain in zip(original, keep) if retain]
    map_values['dimensions'] = [d for d, retain in zip(map_values['dimensions'], keep, strict=True) if retain]
    map_values['firstYears'] = [first_year.get(row['id']) for row in data['entries']]
    for row in data['entries']:
        ids = papers[row['id']]
        assert ids == {ref['paper_id'] for ref in entries[row['id']]['references']}
        row.update(paperIds=sorted(ids), referenceCount=len(ids))
    summary = {row['id']: row for row in data['entries']}
    for kind in ('cores', 'fullAlgebras', 'semisimpleAlgebras'):
        surviving = []
        for group in data[kind]:
            members = [summary[eid] for eid in group['entryIds'] if eid in summary]
            if not members:
                continue
            group['entryIds'] = [m['id'] for m in members]
            for plural, key in [('coreIds', 'coreId'), ('fullAlgebraIds', 'fullAlgebraId'),
                                ('abelianRanks', 'abelianRank')]:
                if plural in group:
                    group[plural] = sorted({m[key] for m in members})
            surviving.append(group)
        data[kind] = surviving
        data['counts'][kind] = len(surviving)
    data['counts']['entries'] = len(entries)
    return redirect


def consolidate_topics(payload, redirect, rows, complete_papers):
    """Topic matches are a union over linked papers. Count each paper once."""
    assert payload['method'] == 'title-abstract-keywords-1'
    terms = defaultdict(set)
    for old, links in payload['links'].items():
        terms[redirect.get(old, old)].update(links)
    coverage = {}
    for eid, row in rows.items():
        pids = row['paper_ids']
        coverage[eid] = {'papers': len(pids), 'complete': sum(pid in complete_papers for pid in pids)}
    payload['links'] = terms
    payload['coverage'] = coverage
    payload['assessed'] = [eid for eid, item in coverage.items() if item['papers'] == item['complete']]
    assert len(complete_papers) == payload['summary']['completePapers']
    payload['summary'].update(matchedEntries=len(terms), entryTopicLinks=sum(map(len, terms.values())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkout', type=Path, required=True)
    parser.add_argument('--date', required=True, help='Snapshot access date, YYYY-MM-DD')
    parser.add_argument('--manifest', type=Path, help='Published website manifest, relative to checkout/website')
    parser.add_argument('--consolidated', type=Path,
                        help='Directory with consolidated catalogue.json and its abelian_basis_audit.json')
    parser.add_argument('--topic-metadata', type=Path,
                        default=ROOT / 'atlas/topic-metadata.json.gz', help='Pinned title/abstract metadata')
    args = parser.parse_args()
    if args.consolidated and not args.manifest:
        parser.error('--consolidated uses the published structural, topic and map manifest')
    checkout = args.checkout.resolve()
    descriptor = json.loads((checkout / 'atlas/snapshot.json').read_text())
    paths = [checkout / 'atlas' / name for name in ['catalogue.json', 'literature_links.json']]
    inputs = {}
    for path in paths:
        digest = sha256(path.read_bytes()).hexdigest()
        assert digest == descriptor['sources'][path.name]['sha256'], path
        inputs[str(path.relative_to(checkout))] = digest
    source_path = paths[0]
    audit = None
    if args.consolidated:
        audit_bytes = (args.consolidated / 'abelian_basis_audit.json').read_bytes()
        audit = json.loads(audit_bytes)
        assert audit['source_sha256'] == descriptor['sources']['catalogue.json']['sha256']
        assert not audit['blocked']
        source_path = args.consolidated / 'catalogue.json'
        merged_hash = sha256(source_path.read_bytes()).hexdigest()
        if audit.get('consolidated_sha256', audit.get('updated_sha256', {}).get('catalogue.json')) != merged_hash:
            raise ValueError('The merged catalogue differs from the audited output.')
        inputs['consolidated/catalogue.json'] = merged_hash
        inputs['paper/analysis/data/abelian_basis_audit.json'] = sha256(audit_bytes).hexdigest()
        metadata_bytes = args.topic_metadata.read_bytes()
        metadata_hash = sha256(metadata_bytes).hexdigest()
        inputs['atlas/topic-metadata.json.gz'] = metadata_hash
        metadata = json.loads(gzip.decompress(metadata_bytes))['papers']
    source = json.loads(source_path.read_bytes())
    manifest = None
    if args.manifest:
        manifest_path = checkout / 'website' / args.manifest
        manifest_bytes = manifest_path.read_bytes()
        manifest = json.loads(manifest_bytes)
        manifest_digest = sha256(manifest_bytes).hexdigest()
        if manifest_path.stem.startswith('manifest-'):
            assert manifest_path.stem == 'manifest-' + manifest_digest
        inputs[str(args.manifest)] = manifest_digest
        assert manifest['sourceSha256'] == descriptor['sources']['catalogue.json']['sha256']
        def asset(path):
            file = checkout / 'website' / path
            raw = file.read_bytes()
            assert sha256(raw).hexdigest() == file.stem
            inputs[path] = sha256(raw).hexdigest()
            return json.loads(raw)
        data = asset(manifest['catalogue'])
        if 'map' in manifest:
            map_values = asset(manifest['map'])
            if audit is not None:
                redirect = consolidate_summary(data, map_values, source, audit)
                descriptor['abelian_basis_consolidation'] = {
                    'catalogue_sha256': merged_hash, 'audit_sha256': sha256(audit_bytes).hexdigest(),
                    'counts': dict(data['counts']), 'merged_theories': len(redirect),
                }
            freeze_map(data, map_values, checkout / 'website', inputs)
        elif audit is not None:
            raise ValueError('The consolidated analysis requires the published map inputs')
        from bsm_atlas.catalogue import identity
        paper_entries = defaultdict(list)
        by_id = {row['id']: row for row in source['entries']}
        for row in data['entries']:
            original = by_id[row['id']]
            row['specification'] = original['specification']
            if row['id'] in ('vlq-by-doublet', 'vlq-tb-doublet', 'vlq-xt-doublet'):
                row['identity'] = {'fingerprint': identity(original['specification'])['fingerprint']}
            for pid in row['paperIds']:
                paper_entries[pid].append(row['id'])
        data['papers'] = [{**p, 'entryIds': paper_entries[p['id']]} for p in source['papers']]
    else:
        export_path = checkout / 'website/field-catalogue.json'
        data = json.loads(export_path.read_text())
        inputs[str(export_path.relative_to(checkout))] = sha256(export_path.read_bytes()).hexdigest()
    print('Verified published sources; loading their prepared structural export.', flush=True)
    source_models = {m['id']: m for m in source['entries']}
    assert {m['id'] for m in data['entries']} == set(source_models)
    for model in data['entries']:
        original = source_models[model['id']]
        assert model['specification'] == original['specification']
        assert set(model['paperIds']) == {r['paper_id'] for r in original['references']}
    assert {p['id'] for p in data['papers']} == {p['id'] for p in source['papers']}
    expected = descriptor.get('abelian_basis_consolidation', descriptor)
    assert len(data['entries']) == expected['counts']['entries']
    assert len(data['papers']) == descriptor['counts']['papers']
    import runpy
    namespace = runpy.run_path(str(HERE / 'analyze_catalogue.py'), run_name='paper_census')
    census, write_generated_tex = namespace['census'], namespace['write_generated_tex']
    result = census(source_path=source_path, data=data, source=source)
    if audit is not None:
        result['source'] = 'consolidated/catalogue.json'
        result['parent_release'] = descriptor['tag']
    print('Structural census complete:', result['counts'], flush=True)
    rows = {m['id']: {'model_id': m['id'], 'name': m['name'], 'papers': len(m['paperIds']),
                      'paper_ids': sorted(m['paperIds'])} for m in data['entries']}
    if audit is not None:
        complete_papers = {p['id'] for p in data['papers'] if p['entryIds']
                           and (record := metadata.get(p['id'])) and record['arxiv'] == p.get('arxiv')
                           and record.get('title') and record.get('abstract')}
        del metadata
    taxonomies = {}
    for kind in ['problems', 'mechanisms']:
        print('Preparing published', kind, flush=True)
        if manifest:
            payload = asset(manifest['annotations'][kind])
            if audit is not None:
                assert metadata_hash == payload['metadataSha256']
                consolidate_topics(payload, redirect, rows, complete_papers)
        else:
            file = checkout / 'website' / ('problem-data.js' if kind == 'problems' else 'mechanism-data.js')
            raw = file.read_bytes()
            inputs[str(file.relative_to(checkout))] = sha256(raw).hexdigest()
            text = raw.decode()
            payload = json.loads(text[text.index('=') + 1:].strip().removesuffix(';'))
            assert payload['currentCatalogueSha256'] == descriptor['sources']['catalogue.json']['sha256']
            assert payload['literatureLinksSha256'] == descriptor['sources']['literature_links.json']['sha256']
        keyword_topics = payload.get('method') == 'title-abstract-keywords-1'
        assessed = set(payload['assessed'])
        assert assessed <= set(rows) and set(payload['links']) <= set(rows)
        if not keyword_topics:
            assert set(payload['links']) <= assessed
        taxonomies[kind] = payload[kind]
        allowed = {term['id'] for term in payload[kind]}
        for key, row in rows.items():
            terms = sorted(payload['links'].get(key, {})) if keyword_topics or key in assessed else None
            assert terms is None or set(terms) <= allowed
            row[kind + '_ids'] = terms
            if keyword_topics:
                row['topic_coverage'] = payload['coverage'][key]
        print(kind, 'assessed entries:', len(assessed), flush=True)
    if audit is not None:
        (HERE / 'data/abelian_basis_audit.json').write_bytes(audit_bytes)
    if manifest:
        (HERE / 'data/website_manifest.json').write_bytes(manifest_bytes)
        if keyword_topics:
            dictionary = (checkout / 'atlas/topic-keywords.json').read_bytes()
            assert sha256(dictionary).hexdigest() == payload['dictionarySha256']
            (HERE / 'data/topic-keywords.json').write_bytes(dictionary)
    papers = [{'paper_id': p['id'], 'arxiv': p['arxiv'], 'title': p['title'],
               'entry_ids': sorted(p['entryIds']), 'models': len(p['entryIds'])}
              for p in data['papers'] if p['entryIds']]
    frozen = {'schema_version': 'paper-catalogue-statistics-inputs-1', 'snapshot': descriptor,
              'snapshot_access_date': args.date, 'input_sha256': inputs,
              'models': list(rows.values()), 'papers': papers, 'taxonomies': taxonomies}
    if keyword_topics:
        frozen['topic_method'] = payload['method']
        frozen['topic_summary'] = payload['summary']
        frozen['dictionary_sha256'] = payload['dictionarySha256']
        frozen['metadata_sha256'] = payload['metadataSha256']
    (HERE / 'data/catalogue_statistics_inputs.json').write_text(json.dumps(frozen, ensure_ascii=False, indent=2) + '\n')
    (HERE / 'data/catalogue_snapshot.json').write_text(json.dumps(descriptor, indent=2) + '\n')
    (HERE / 'census.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    write_generated_tex(result)
    print('Saved verified manuscript inputs.', flush=True)


if __name__ == '__main__':
    main()
