#!/usr/bin/env python3
"""Reproduce the paper's Abelian-basis census from its three frozen release sources."""
import argparse
import gzip
import json
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
from bsm_atlas.catalogue import exclusive_lock
from bsm_atlas.derived_snapshot import derive, digest


def release_file(directory, name, expected, staging):
    plain = directory / name
    if not plain.is_file():
        plain = staging / name
        with gzip.open(directory / (name + '.gz'), 'rb') as compressed, plain.open('wb') as output:
            shutil.copyfileobj(compressed, output)
    if digest(plain) != expected:
        raise ValueError(f'{name} differs from the release pinned in the manuscript')
    return plain


def prepare(source_dir, out, supplied_plan):
    descriptor = json.loads((HERE / 'data/catalogue_snapshot.json').read_bytes())
    original = {name: info['sha256'] for name, info in descriptor['sources'].items()}
    if source_dir.resolve() == out.resolve():
        raise ValueError('Select a separate output directory to preserve the frozen inputs')
    out.mkdir(parents=True, exist_ok=True)
    with exclusive_lock(out / '.consolidation.lock'), tempfile.TemporaryDirectory(dir=out) as temp:
        stage = Path(temp)
        incoming = stage / 'inputs'
        incoming.mkdir()
        files = {name: release_file(source_dir, name, sha, incoming) for name, sha in original.items()}
        report, hashes = derive(files, stage, original, supplied_plan)
        # Complete or resume only an identical build. Check existing files before
        # installing any new ones, and publish the verifying report last.
        for name, sha in hashes.items():
            destination = out / name
            if destination.exists() and digest(destination) != sha:
                raise ValueError(f'Output already contains a different {name}')
        for name in hashes:
            if not (out / name).exists():
                (stage / name).replace(out / name)
        return report, hashes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-dir', required=True, type=Path,
                        help='Release directory containing catalogue, literature_links and extraction_reviews (.json or .json.gz)')
    parser.add_argument('--output-dir', required=True, type=Path, help='Separate directory for the three derived sources and audit')
    parser.add_argument('--plan', type=Path, help='Optional previously saved plan or audit to verify')
    args = parser.parse_args()
    report, hashes = prepare(args.source_dir, args.output_dir, args.plan)
    print(json.dumps({'before': report['before'], 'after': report['after'], 'sha256': hashes}, indent=2))


if __name__ == '__main__':
    main()
