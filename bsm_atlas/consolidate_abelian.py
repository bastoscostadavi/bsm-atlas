"""Audit complete inventories for equivalent Abelian charge bases.

Run without --write to print a source-hash-bound plan with a change-of-basis
certificate for each duplicate. Application rechecks each match and preserves
the retained charge coordinates, references, evidence bindings and alias URLs.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json

from . import abelian_basis
from . import consolidate_automorphisms as consolidation
from .catalogue import ROOT, SOURCE, identity
from .catalogue_identity import IncompleteContent
from .spacetime import declared


def spacetime_key(entry):
    assignment = entry.get('spacetime', {})
    if not assignment.get('algebra'):
        raise IncompleteContent('A definite spacetime assignment is needed for consolidation')
    # Supersymmetric matter multiplets here are uniquely reconstructed by
    # declared() from N and the oriented components, including the gauginos.
    declared(entry['specification'], assignment)
    return assignment['algebra'], assignment.get('N')


def audit(source=SOURCE):
    raw = Path(source).read_bytes()
    data = json.loads(raw)
    buckets = defaultdict(list)
    counts = Counter()
    blocked = []
    groups = []
    for entry in data['entries']:
        spec = entry['specification']
        if sum(f['family'] == 'U1' for f in spec['gauge_factors']) < 2:
            continue
        counts['symbolic' if spec.get('parameters') else 'fixed'] += 1
        try:
            key = spacetime_key(entry), abelian_basis.screening_key(spec)
        except IncompleteContent as exc:
            blocked.append({'id': entry['id'], 'reason': str(exc)})
            continue
        buckets[key].append(entry)
    for bucket in buckets.values():
        if len(bucket) < 2:
            continue
        representatives = []
        for entry in bucket:
            spec = entry['specification']
            for target, group in representatives:
                counts['comparisons'] += 1
                try:
                    witness = abelian_basis.match(spec, target['specification'])
                except IncompleteContent as exc:
                    blocked.append({'id': entry['id'], 'target': target['id'], 'reason': str(exc)})
                    continue
                if witness is not None:
                    group.append((entry, witness))
                    break
            else:
                group = [(entry, None)]
                representatives.append((entry, group))
        for target, group in representatives:
            if len(group) < 2:
                continue
            rows = []
            for entry, witness in group:
                row = {'id': entry['id'], 'name': entry['name'], 'references': len(entry['references']),
                       'fingerprint': identity(entry['specification'])['fingerprint']}
                if witness is not None:
                    row['basis_to_retained'] = witness
                rows.append(row)
            groups.append(rows)
    return {'source_sha256': sha256(raw).hexdigest(), 'entries': len(data['entries']),
            'fixed_multi_u1': counts['fixed'], 'symbolic_multi_u1': counts['symbolic'],
            'exact_comparisons': counts['comparisons'], 'blocked': blocked, 'groups': groups}


def check_pair(old, target):
    if (spacetime_key(old) != spacetime_key(target) or
            abelian_basis.match(old['specification'], target['specification']) is None):
        raise ValueError('No complete spacetime and gauge-representation match for ' + old['id'])


def consolidate(data, plan):
    return consolidation.consolidate(data, plan, check_pair=check_pair)


def remap_store(name, original, mapping):
    """Move live theory bindings without rewriting historical paper text or receipts."""
    def mapped(value):
        return mapping.get(value, value)

    def keyed(obj, transform):
        result = {}
        for key, value in obj.items():
            key, value = mapped(key), transform(value)
            result[key] = consolidation.merge_values(result[key], value) if key in result else value
        return result

    def bind(row):
        return {key: mapped(value) if key in ('entry_id', 'fingerprint') else value
                for key, value in row.items()}

    def fingerprints(record):
        if 'fingerprints' not in record:
            return record
        return {**record, 'fingerprints': list(dict.fromkeys(map(mapped, record['fingerprints'])))}

    if name == 'literature_baseline.json':
        result = deepcopy(original)
        result['entry_fingerprints'] = keyed(result['entry_fingerprints'], mapped)
        for kind in ('problems', 'mechanisms'):
            payload = result[kind]
            payload['assessed'] = list(dict.fromkeys(map(mapped, payload['assessed'])))
            payload['links'] = keyed(payload['links'], lambda links: links)
        return result
    if name not in ('literature_links.json', 'extraction_reviews.json'):
        return consolidation.remap_sidecar(original, mapping)
    result = {**original, 'papers': {}}
    for paper_id, old in original['papers'].items():
        receipt = old.copy()
        result['papers'][paper_id] = receipt
        if name == 'literature_links.json':
            models = {}
            for model in receipt['models']:
                key = mapped(model['entry_id'])
                model = {**model, 'entry_id': key}
                if key in models:
                    kinds = set(models[key].get('annotation_kinds', ('problems', 'mechanisms')))
                    kinds.update(model.get('annotation_kinds', ('problems', 'mechanisms')))
                    model = consolidation.merge_values(deepcopy(models[key]), model)
                    if 'annotation_kinds' in model:
                        model['annotation_kinds'] = sorted(kinds)
                models[key] = model
            receipt['models'] = list(models.values())
            if 'model_fingerprints' in old:
                receipt['model_fingerprints'] = keyed(old['model_fingerprints'], mapped)
            if 'preserved_model_producers' in old:
                receipt['preserved_model_producers'] = [bind(row) for row in old['preserved_model_producers']]
            if 'detached_models' in old:
                # A historical slug can also describe a superseded spectrum.
                receipt['detached_models'] = [
                    {**bind(row), 'model': bind(row['model'])} if row['fingerprint'] in mapping else row
                    for row in old['detached_models']]
        else:
            for role in ('baseline', 'terra'):
                if isinstance(old.get(role), dict):
                    receipt[role] = fingerprints(old[role])
            entries = []
            for item in old['entries']:
                row = bind(item)
                if row not in entries:
                    entries.append(row)
            receipt['entries'] = entries
            if 'sol' in old:
                receipt['sol'] = fingerprints(old['sol'])
                receipt['sol']['entries'] = list({row['entry_id']: row for row in
                    map(bind, old['sol']['entries'])}.values())
            if 'prior_publication_support' in old:
                prior = []
                for item in old['prior_publication_support']:
                    row = fingerprints(item)
                    if 'terra' in row:
                        row = {**row, 'terra': fingerprints(row['terra'])}
                    prior.append(row)
                receipt['prior_publication_support'] = prior
            for row in old.get('manual_exclusions', []):
                if row['fingerprint'] in mapping:
                    raise ValueError('An excluded spectrum needs its scope decision reconciled')
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=SOURCE)
    parser.add_argument('--plan', type=Path, help='Read a previously generated audit')
    parser.add_argument('--report', type=Path, help='Write the audit or applied consolidation report')
    parser.add_argument('--backup', type=Path, help='Directory for verified originals before --write')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_bytes()) if args.plan else audit(args.source)
    if args.write:
        suffix = plan['source_sha256'][:12]
        report = args.report or ROOT / f'atlas/reviews/abelian-bases-{suffix}.json'
        backup = args.backup or ROOT / f'output/abelian-basis-consolidation-{suffix}/backups'
        result = consolidation.apply(
            plan, args.source, report, backup,
            consolidator=consolidate, remap_store=remap_store,
            policy='A common invertible rational change of Abelian basis on the full inventory, constant over symbolic families, with the full spacetime assignment and declared Abelian rank preserved.')
        print(json.dumps({k: result[k] for k in ('before', 'after', 'merged_entries')}, indent=2))
    elif args.report:
        args.report.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + '\n')
    else:
        print(json.dumps(plan, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
