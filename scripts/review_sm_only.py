#!/usr/bin/env python3
"""Withdraw only the unextended SM inventory; retain papers and other models."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bsm_atlas.atlas_scope import standard_model_only, standard_model_fingerprints
from bsm_atlas.catalogue import identity, source_lock, validate, write_json

REASON = ('Unextended Standard Model gauge algebra and matter inventory, identical to R_SM; '
          'interaction or gravitational changes do not define another atlas inventory. '
          'This decision excludes the inventory, not its papers or their other models.')
AUDIT = '2026-12-01-unextended-sm-withdrawal.json'


def review(data, links, registry, baseline):
    entries = [e for e in data['entries'] if standard_model_only(e['specification'])]
    removed = {e['id'] for e in entries}
    owners = {key for e in entries for key in [e['id'], *[a['id'] for a in e.get('aliases', [])]]}
    result = {**data, 'entries': [e for e in data['entries'] if e['id'] not in removed]}
    annotations, records, frozen = deepcopy(links), deepcopy(registry), deepcopy(baseline)
    fingerprints = standard_model_fingerprints()
    detached = []
    for pid, receipt in annotations['papers'].items():
        for model in list(receipt['models']):
            if model['entry_id'] not in owners:
                continue
            fp = receipt.get('model_fingerprints', {}).get(model['entry_id'])
            if fp is not None and fp not in fingerprints:
                raise ValueError('Refusing to detach a separately bound BSM model: ' + model['entry_id'])
            fp = fp or identity(entries[0]['specification'])['fingerprint']
            saved = {'fingerprint': fp, 'model': deepcopy(model)}
            if saved not in receipt.setdefault('detached_models', []):
                receipt['detached_models'].append(saved)
            receipt['models'].remove(model)
            receipt.get('model_fingerprints', {}).pop(model['entry_id'], None)
            detached.append({'paper_id': pid, 'entry_id': model['entry_id']})
        for key in list(receipt.get('model_fingerprints', {})):
            if key in owners:
                if receipt['model_fingerprints'][key] not in fingerprints:
                    raise ValueError('Conflicting inventory binding: ' + key)
                del receipt['model_fingerprints'][key]
    updated_records = []
    for entry in entries:
        for ref in entry['references']:
            pid = ref['paper_id']
            if pid not in records['papers']:
                continue
            record = records['papers'][pid]
            exclusions = record.setdefault('manual_exclusions', [])
            for fp in sorted(fingerprints):
                if not any(item['fingerprint'] == fp for item in exclusions):
                    exclusions.append({'fingerprint': fp, 'entry_id': entry['id'],
                                       'reason': REASON, 'review': AUDIT})
            updated_records.append(pid)
    for key in owners:
        frozen.get('entry_fingerprints', {}).pop(key, None)
    for kind in ('problems', 'mechanisms'):
        if kind not in frozen:
            continue
        frozen[kind]['assessed'] = [key for key in frozen[kind].get('assessed', []) if key not in owners]
        for key in owners:
            frozen[kind].get('links', {}).pop(key, None)
    report = {'schema_version': 'atlas-unextended-sm-withdrawal-1', 'date': '2026-12-01',
              'reason': REASON, 'superseded_entries': deepcopy(entries),
              'before': {'entries': len(data['entries']), 'papers': len(data['papers'])},
              'after': {'entries': len(result['entries']), 'papers': len(result['papers'])},
              'excluded_coordinate_fingerprints': sorted(fingerprints),
              'detached_annotation_models': detached,
              'updated_existing_review_records': sorted(set(updated_records)),
              'bibliography_and_other_inventory_links_preserved': True}
    return result, annotations, records, frozen, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    names = ['catalogue.json', 'literature_links.json', 'extraction_reviews.json', 'literature_baseline.json']
    args.output.mkdir(parents=True, exist_ok=True)
    with source_lock(args.root/'atlas/catalogue.json', wait=True):
        raw = {name: (args.root/'atlas'/name).read_bytes() for name in names}
        inputs = [json.loads(raw[name]) for name in names]
        changed = review(*inputs)
        validate(changed[0])
        report = changed[-1]
        report['input_sha256'] = {name: sha256(value).hexdigest() for name, value in raw.items()}
        report['applied'] = args.write
        if args.write and report['superseded_entries']:
            for name, value in raw.items():
                backup = args.output/(name+'.before.gz')
                if backup.exists():
                    raise ValueError('Preserve the prior backup: ' + str(backup))
                compressed = gzip.compress(value, mtime=0)
                backup.write_bytes(compressed)
                assert sha256(gzip.decompress(backup.read_bytes())).hexdigest() == report['input_sha256'][name]
            report['at'] = datetime.now(timezone.utc).isoformat()
            # Save the decision before modifying any store. All paid receipts
            # remain intact, with exclusions added to real existing records only.
            write_json(args.output/AUDIT, report)
            for name, value in zip(names, changed[:-1]):
                write_json(args.root/'atlas'/name, value)
        write_json(args.output/'report.json', report)
    print(json.dumps({'applied': report['applied'], 'before': report['before'], 'after': report['after'],
                      'removed_ids': [e['id'] for e in report['superseded_entries']]}, indent=2))


if __name__ == '__main__':
    main()
