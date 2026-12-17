#!/usr/bin/env python3
"""Run catalogue validation, export consistency and interface checks."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--built', action='store_true',
                        help='Check a fresh site_pipeline build without repeating its property calculations')
    mode.add_argument('--website', action='store_true',
                        help='Check current website against a fully validated catalogue cache')
    parser.add_argument('--cache', type=Path, default=ROOT / '.build/validated-catalogue')
    parser.add_argument('--save-cache', type=Path,
                        help='Save checked catalogue results only after the full suite succeeds')
    args = parser.parse_args(argv)
    if args.website and args.save_cache:
        parser.error('Website-only checks cannot certify a new catalogue cache')
    if args.website:
        from scripts.site_pipeline import check_cached_build
        check_cached_build(args.cache)
    calculation = None
    if args.built:
        from scripts.site_pipeline import check_calculated_build
        calculation = check_calculated_build()
    python = [sys.executable, '-B']
    commands = [['node', '--check', str(p.relative_to(ROOT))]
                for p in sorted((ROOT / 'website').glob('*.js'))
                if not args.website or p.name not in {'field-catalogue-data.js', 'problem-data.js', 'mechanism-data.js'}]
    if not args.website:
        commands += [
            python + ['scripts/build_problem_preview.py', '--check'],
            python + ['scripts/build_mechanism_preview.py', '--check'],
        ]
        if not args.built:
            commands.append(python + ['-m', 'bsm_atlas', 'build', '--check'])
        commands.append(python + ['-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_*.py'])
    else:
        commands += [python + ['-m', 'unittest', 'discover', '-s', 'tests', '-p', pattern]
                     for pattern in ('test_site_pipeline.py', 'test_build_assets.py', 'test_package_site.py')]
    commands += [
        ['node', 'tests/check_assets.mjs'],
        ['node', 'tests/atlas-store.test.mjs'],
        ['node', 'tests/field-catalogue.test.mjs'],
        ['node', 'tests/problem-explorer.test.mjs'],
        ['node', 'tests/connection-explorer.test.mjs'],
        ['node', 'tests/representation-diagrams.test.mjs'],
        ['node', 'tests/atlas-map.test.mjs'],
    ]
    env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
    for command in commands:
        print('> ' + ' '.join(command), flush=True)
        subprocess.run(command, cwd=ROOT, env=env, check=True)
    if args.built:
        from scripts.site_pipeline import validate_calculation
        validate_calculation()
    if args.save_cache:
        from scripts.site_pipeline import save_cache
        if calculation is None:
            save_cache(args.save_cache)
        else:
            save_cache(args.save_cache, expected_key=calculation['key'])
    print('All website checks passed (checked catalogue reused).' if args.website else 'All catalogue checks passed.')


if __name__ == '__main__':
    try:
        main()
    except (subprocess.CalledProcessError, FileNotFoundError, ValueError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
