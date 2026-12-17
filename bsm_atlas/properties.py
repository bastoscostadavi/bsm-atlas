"""Derived, versioned entry properties. Source specifications remain untouched.

Run ``python3 -m bsm_atlas.properties --output output/entry-properties.json``.
The build uses the same assessment, so new entries acquire results automatically.
"""
import argparse
from collections import Counter
from functools import partial
from hashlib import sha256
import json
from pathlib import Path

from .anomalies import assess as assess_anomalies
from .catalogue import identity
from .parameter_counts import assess as assess_parameters
from .spacetime import SUPER, audit, declared, review_records


def json_safe_counts(value):
    """Preserve exact counts in browser JSON, even above Number.MAX_SAFE_INTEGER."""
    if type(value) is int and abs(value) > 2 ** 53 - 1:
        return str(value)
    if isinstance(value, dict):
        return {key: json_safe_counts(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe_counts(item) for item in value]
    return value


def assess(spec, fingerprint=None, *, spacetime=None):
    """Count unrestricted component operators unless given a spacetime constraint."""
    if spacetime and spacetime.get('algebra') == SUPER:
        # Public matter tables omit vector multiplets. Reconstruct the complete
        # assignment from the source fields before counting or checking anomalies.
        spacetime = declared(spec, {'algebra': SUPER, 'N': spacetime['N']})
    fingerprint = fingerprint or identity(spec)['fingerprint']
    anomalies = assess_anomalies(spec, spacetime)
    parameters = assess_parameters(spec, fingerprint, spacetime)
    return {'fingerprint': fingerprint, 'anomalies': anomalies, 'parameters': json_safe_counts(parameters)}


def summary(entries):
    return {name: dict(sorted(Counter(extract(entry['properties']) for entry in entries).items()))
            for name, extract in (
                ('perturbative', lambda p: p['anomalies']['perturbative']['status']),
                ('global', lambda p: p['anomalies']['global']['status']),
                ('total_parameters', lambda p: p['parameters']['total']['status']))}


def assess_entry(entry, *, exact_susy=False):
    assignment = entry.get('spacetime') if exact_susy else None
    return {'id': entry['id'], 'properties': assess(entry['specification'], spacetime=assignment)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalogue', type=Path, default=Path(__file__).resolve().parent.parent / 'atlas/catalogue.json')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--exact-susy', action='store_true',
                        help='Impose exact supersymmetry for theories with a super-Poincaré assignment.')
    parser.add_argument('--workers', type=int, default=1, help='Independent assessment processes; output order is deterministic.')
    args = parser.parse_args()
    raw = args.catalogue.read_bytes()
    source = json.loads(raw)
    if args.workers < 1 or args.workers > 8:
        parser.error('--workers must be between 1 and 8')
    inputs = [{'id': e['id'], 'specification': e['specification']} for e in source['entries']]
    if args.exact_susy:
        papers = {paper['id']: paper for paper in source.get('papers', [])}
        reviews = review_records(Path(__file__).resolve().parent.parent)
        for row, entry in zip(inputs, source['entries']):
            row['spacetime'] = (audit(entry, papers, reviews.get(entry['id']))
                                if 'name' in entry and 'references' in entry else entry.get('spacetime'))
    calculate = partial(assess_entry, exact_susy=args.exact_susy)
    if args.workers == 1:
        entries = list(map(calculate, inputs))
    else:
        import sys
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=args.workers) as executor:
            entries = []
            for entry in executor.map(calculate, inputs, chunksize=1):
                entries.append(entry)
                if len(entries) % 100 == 0:
                    print(f'Assessed {len(entries)}/{len(inputs)} entries', file=sys.stderr, flush=True)
    result = {'schema_version': 'atlas-properties-1', 'source_sha256': sha256(raw).hexdigest(),
              'entry_count': len(entries), 'summary': summary(entries), 'entries': entries}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({key: value for key, value in result.items() if key != 'entries'}, indent=2))


if __name__ == '__main__':
    main()
