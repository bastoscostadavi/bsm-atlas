#!/usr/bin/env python3
"""Reuse fully checked catalogue results; regenerate runtime files for every site build.

The cache excludes HTML, CSS, JavaScript, manifests and data chunks. Its key
covers the pinned sources, backend, Python tests, build/check scripts and Python
environment. A fresh build records input/output hashes so the full check can
verify its exports without repeating property calculations. Only a successful
full check saves a reusable validation cache.
"""
import argparse
from hashlib import sha256
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SCHEMA = 'atlas-validated-catalogue-1'
CALCULATION_SCHEMA = 'atlas-calculated-catalogue-1'
EXPORTS = ('website/field-catalogue.json', 'website/problem-data.js',
           'website/mechanism-data.js')
DEFAULT_CACHE = ROOT / '.build/validated-catalogue'


class CacheMiss(ValueError):
    """A missing, incompatible or damaged cache requires the full path."""


def environment():
    try:
        sympy = importlib.metadata.version('sympy')
    except importlib.metadata.PackageNotFoundError:
        sympy = None
    return {'python': list(sys.version_info[:3]), 'implementation': sys.implementation.name,
            'system': platform.system(), 'machine': platform.machine(),
            'sqlite': sqlite3.sqlite_version, 'sympy': sympy}


def input_paths(root=ROOT):
    root = Path(root)
    tracked = subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode().split('\0')
    # Conservatively include every tracked non-website input, including docs
    # or benchmark fixtures read by Python tests. Only runtime website files
    # and frontend test files may reuse a previously passed numerical suite.
    paths = {name for name in tracked if name and not name.startswith('website/') and not (
        name.startswith('tests/') and name.endswith(('.mjs', '.js', '.html', '.css')))}
    # Include new Python modules/tests before they have been staged, too.
    for directory in ('bsm_atlas', 'scripts', 'tests'):
        paths.update(str(path.relative_to(root)) for path in (root / directory).rglob('*.py'))
    return sorted(paths)


def checksum(path):
    digest = sha256()
    size = 0
    with Path(path).open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            size += len(chunk)
            digest.update(chunk)
    return {'bytes': size, 'sha256': digest.hexdigest()}


def cache_key(root=ROOT):
    root = Path(root)
    inputs = {name: checksum(root / name) if (root / name).is_file() else None
              for name in input_paths(root)}
    payload = {'schema': SCHEMA, 'environment': environment(), 'inputs': inputs}
    return sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def cached_paths(root=ROOT):
    from bsm_atlas.snapshot import read_descriptor
    descriptor = read_descriptor(root)
    if descriptor is None:
        raise ValueError('A pinned snapshot is required for deployment')
    return [*(f'atlas/{name}' for name in descriptor['sources']), *EXPORTS]


def validate_cache(cache=DEFAULT_CACHE, root=ROOT):
    """Check the exact key, complete file set and every byte before reusing it."""
    from bsm_atlas.snapshot import read_descriptor
    cache, root = Path(cache), Path(root)
    try:
        manifest = json.loads((cache / 'validation.json').read_text())
        if manifest['schema_version'] != SCHEMA or manifest['key'] != cache_key(root):
            raise CacheMiss('catalogue inputs or calculation/check environment changed')
        if set(manifest['files']) != set(cached_paths(root)):
            raise CacheMiss('incomplete cache file set')
        descriptor = read_descriptor(root)
        for name, expected in manifest['files'].items():
            path = cache / name
            if path.is_symlink() or checksum(path) != expected:
                raise CacheMiss('cached file changed: ' + name)
            if name.startswith('atlas/'):
                pinned = descriptor['sources'][name.removeprefix('atlas/')]
                if expected != {key: pinned[key] for key in ('bytes', 'sha256')}:
                    raise CacheMiss('cached source differs from the pinned snapshot: ' + name)
        return manifest
    except (OSError, KeyError, TypeError, ValueError) as error:
        if isinstance(error, CacheMiss):
            raise
        raise CacheMiss('cache unavailable or invalid: ' + str(error)) from error


def restore_cache(cache=DEFAULT_CACHE, root=ROOT):
    """Install only checked inputs/exports, never runtime code or live ingestion."""
    cache, root = Path(cache), Path(root)
    manifest = validate_cache(cache, root)
    from bsm_atlas.catalogue import source_lock
    from bsm_atlas.snapshot import OPTIONAL_SOURCES, read_descriptor
    with source_lock(root / 'atlas/catalogue.json', wait=True):
        # Complete every check before writing anything. Existing live sources
        # are never replaced, including files whose bytes already match.
        for name in manifest['files']:
            destination = root / name
            if name.startswith('atlas/') and destination.exists() and checksum(destination) != manifest['files'][name]:
                raise ValueError('Refusing to overwrite a working source: ' + name)
        pinned = read_descriptor(root)['sources']
        if any((root / 'atlas' / name).exists() and name not in pinned for name in OPTIONAL_SOURCES):
            raise ValueError('Refusing to reuse a publication cache with unpinned working sources')
        for name in manifest['files']:
            destination = root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            if name.startswith('atlas/'):
                if destination.exists():
                    continue
                # Atomic install without replacement also protects optional
                # research stores whose writers use their own atomic saves.
                with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as handle:
                    temporary = Path(handle.name)
                try:
                    shutil.copyfile(cache / name, temporary)
                    try:
                        os.link(temporary, destination)
                    except FileExistsError:
                        if checksum(destination) != manifest['files'][name]:
                            raise ValueError('Working source appeared during cache restoration: ' + name)
                finally:
                    temporary.unlink(missing_ok=True)
            else:
                shutil.copyfile(cache / name, destination)


def refresh_exports(root=ROOT, *, check=False):
    """Rebuild the web bundle/exports from checked results without main_data()."""
    from bsm_atlas import build
    root = Path(root)
    if build.ROOT.resolve() != root.resolve():
        raise ValueError('Export builder and deployment root must match')
    data = json.loads((root / 'website/field-catalogue.json').read_bytes())
    build.write_outputs(data, check=check)


def check_cached_build(cache=DEFAULT_CACHE, root=ROOT):
    from bsm_atlas.snapshot import verify
    manifest = validate_cache(cache, root)
    verify(root)
    for name, expected in manifest['files'].items():
        if checksum(Path(root) / name) != expected:
            raise ValueError('Working export differs from the checked cache: ' + name)
    # Check current manifests, worker code, cache tokens, CSV and SQLite using
    # the checked results, without repeating numerical property calculations.
    refresh_exports(root, check=True)


def calculation_receipt(root=ROOT):
    return Path(root) / '.build/calculated-catalogue.json'


def record_calculation(root=ROOT, *, expected_key):
    """Bind a successful fresh calculation to its exact inputs and outputs.

    This receipt is local to the build, not a reusable validation certificate.
    The complete scientific and interface test suites must still pass before
    these results can be saved to the validated cache or deployed.
    """
    from bsm_atlas.snapshot import verify
    root = Path(root)
    descriptor = verify(root)
    files = {name: checksum(root / name) for name in cached_paths(root)}
    for name, pinned in descriptor['sources'].items():
        if files['atlas/' + name] != {key: pinned[key] for key in ('bytes', 'sha256')}:
            raise ValueError('Pinned source changed during calculation: ' + name)
    if cache_key(root) != expected_key:
        raise ValueError('Catalogue inputs or calculation environment changed during build')
    receipt = calculation_receipt(root)
    receipt.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=receipt.parent, delete=False) as handle:
        temporary = Path(handle.name)
        json.dump({'schema_version': CALCULATION_SCHEMA, 'key': expected_key, 'files': files},
                  handle, sort_keys=True, indent=2)
        handle.write('\n')
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(receipt)


def validate_calculation(root=ROOT):
    """Reject missing, stale or changed fresh-build results before reusing them."""
    from bsm_atlas.snapshot import verify
    root = Path(root)
    try:
        receipt = calculation_receipt(root)
        if receipt.is_symlink():
            raise ValueError('Calculation receipt must be a regular file')
        manifest = json.loads(receipt.read_text())
        if manifest['schema_version'] != CALCULATION_SCHEMA or manifest['key'] != cache_key(root):
            raise ValueError('Calculation inputs or environment changed; rebuild the catalogue')
        if set(manifest['files']) != set(cached_paths(root)):
            raise ValueError('Incomplete calculation receipt')
        verify(root)
        for name, expected in manifest['files'].items():
            path = root / name
            if path.is_symlink() or checksum(path) != expected:
                raise ValueError('Calculated source or export changed: ' + name)
        return manifest
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise ValueError('Fresh calculation unavailable or invalid: ' + str(error)) from error


def check_calculated_build(root=ROOT):
    """Verify every generated export using the freshly calculated properties."""
    manifest = validate_calculation(root)
    refresh_exports(root, check=True)
    return manifest


def save_cache(cache=DEFAULT_CACHE, root=ROOT, *, expected_key=None):
    """Called only after the full check command has succeeded."""
    from bsm_atlas.snapshot import verify
    root, cache = Path(root), Path(cache)
    verify(root)
    key = cache_key(root)
    if expected_key is not None and key != expected_key:
        raise ValueError('Inputs changed since the full checks; refusing to certify results')
    files = {name: checksum(root / name) for name in cached_paths(root)}
    from bsm_atlas.snapshot import read_descriptor
    for name, pinned in read_descriptor(root)['sources'].items():
        if files['atlas/' + name] != {key: pinned[key] for key in ('bytes', 'sha256')}:
            raise ValueError('Pinned source changed while preparing the cache: ' + name)
    cache.mkdir(parents=True, exist_ok=True)
    (cache / 'validation.json').unlink(missing_ok=True)
    for name in files:
        destination = cache / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, destination)
        if checksum(destination) != files[name]:
            raise ValueError('Cache copy changed: ' + name)
    if cache_key(root) != key:
        raise ValueError('Inputs changed while saving the validated cache')
    manifest = {'schema_version': SCHEMA, 'key': key, 'files': files}
    # A partial save has no validation marker and cannot be reused.
    with tempfile.NamedTemporaryFile(mode='w', dir=cache, delete=False) as handle:
        temporary = Path(handle.name)
        json.dump(manifest, handle, sort_keys=True, indent=2)
        handle.write('\n')
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(cache / 'validation.json')
    print('Saved fully checked catalogue cache:', key, flush=True)


def build_site(cache=DEFAULT_CACHE, root=ROOT, *, full=False):
    root = Path(root)
    if not full:
        try:
            restore_cache(cache, root)
        except CacheMiss as error:
            print('Full build required:', error, flush=True)
        else:
            from bsm_atlas.snapshot import verify
            verify(root)
            refresh_exports(root)
            print('Reused checked catalogue results; refreshed current website assets.', flush=True)
            return 'website'
    full_build(root)
    return 'full'


def full_build(root=ROOT):
    # A failed or interrupted build must never leave a reusable old receipt.
    calculation_receipt(root).unlink(missing_ok=True)
    expected_key = cache_key(root)
    subprocess.run([sys.executable, '-B', 'scripts/data_snapshot.py', 'restore'], cwd=root, check=True)
    subprocess.run([sys.executable, '-B', 'scripts/data_snapshot.py', 'verify'], cwd=root, check=True)
    subprocess.run(['make', 'build', 'PYTHON=' + sys.executable], cwd=root, check=True)
    record_calculation(root, expected_key=expected_key)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('key', 'build', 'verify'))
    parser.add_argument('--cache', type=Path, default=DEFAULT_CACHE)
    parser.add_argument('--full', action='store_true', help='Force the full build/check path')
    parser.add_argument('--github-output', type=Path)
    args = parser.parse_args(argv)
    if args.action == 'key':
        name, value = 'key', cache_key()
    elif args.action == 'build':
        name, value = 'mode', build_site(args.cache, full=args.full)
    else:
        check_cached_build(args.cache)
        return
    print(name + '=' + value, flush=True)
    if args.github_output:
        with args.github_output.open('a') as handle:
            handle.write(name + '=' + value + '\n')


if __name__ == '__main__':
    main()
