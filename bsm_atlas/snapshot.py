"""Pinned source snapshots and complete downloads outside ordinary Git blobs."""
import gzip
from hashlib import sha256
import io
import json
import os
import re
from pathlib import Path
import subprocess
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DESCRIPTOR = ROOT / 'atlas/snapshot.json'
REPOSITORY = 'bastoscostadavi/bsm-atlas'
SOURCES = ['catalogue.json', 'literature_links.json']
OPTIONAL_SOURCES = ['attributions.json', 'attribution_reviews.json', 'extraction_reviews.json']
DOWNLOAD_FILES = {'catalogue': 'catalogue.json.gz', 'sqlite': 'field-catalogue.sqlite.gz',
                  'field-catalogue': 'field-catalogue.csv.gz', 'nonabelian-cores': 'nonabelian-cores.csv.gz',
                  'semisimple-algebras': 'semisimple-algebras.csv.gz', 'full-gauge-algebras': 'full-gauge-algebras.csv.gz'}
OPTIONAL_DOWNLOAD_FILES = {'authors': 'authors.csv.gz', 'entry-authors': 'entry-authors.csv.gz',
                           'attributions': 'attributions.json.gz',
                           'attribution-reviews': 'attribution_reviews.json.gz',
                           'entry-reviews':'extraction_reviews.json.gz'}


def _source_names(root):
    retired={'attributions.json','attribution_reviews.json'} if (Path(root)/'atlas/authorship-policy.json').exists() else set()
    return [*SOURCES, *(name for name in OPTIONAL_SOURCES if name not in retired and (Path(root) / 'atlas' / name).exists())]


def _publication_sources(raw):
    """Project captured research records before building any public exports."""
    from .publication_provenance import public_attribution_sources, public_inventory_reviews
    if not any(name in raw for name in OPTIONAL_SOURCES):
        return dict(raw)
    public = dict(raw)
    if 'extraction_reviews.json' in raw:
        original=json.loads(raw['extraction_reviews.json']);cleaned=public_inventory_reviews(original)
        if cleaned!=original:public['extraction_reviews.json']=(json.dumps(cleaned,indent=2,ensure_ascii=False)+'\n').encode()
    luna = json.loads(raw['attributions.json']) if 'attributions.json' in raw else {'entries': []}
    reviews = json.loads(raw['attribution_reviews.json']) if 'attribution_reviews.json' in raw else None
    clean_luna, clean_reviews = public_attribution_sources(luna, reviews)
    for name, original, cleaned in [('attributions.json', luna, clean_luna),
                                     ('attribution_reviews.json', reviews, clean_reviews)]:
        if name in raw and original is not None and cleaned != original:
            public[name] = (json.dumps(cleaned, indent=2, ensure_ascii=False) + '\n').encode()
    return public


def _asset_names(data):
    downloads = data.get('downloads', {})
    known = {**DOWNLOAD_FILES, **OPTIONAL_DOWNLOAD_FILES}
    if not set(DOWNLOAD_FILES) <= downloads.keys() or not downloads.keys() <= known.keys():
        raise ValueError('Unexpected prepared download names')
    if not set(SOURCES) <= data['sources'].keys() or not data['sources'].keys() <= {*SOURCES, *OPTIONAL_SOURCES}:
        raise ValueError('Unexpected prepared source names')
    return {*(known[key] for key in downloads), *(name + '.gz' for name in data['sources'])}


def read_descriptor(root=ROOT):
    path = Path(root) / 'atlas/snapshot.json'
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    derived = data.get('schema_version') == 'atlas-derived-snapshot-1'
    if (not derived and data.get('schema_version') != 'atlas-data-snapshot-1') or data.get('repository') != REPOSITORY:
        raise ValueError('Unsupported data snapshot descriptor')
    release = data.get('derivation', {}) if derived else data
    tag = release.get('tag')
    if not isinstance(tag, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', tag):
        raise ValueError('Invalid snapshot tag')
    source_names = set(data.get('sources', {}))
    if not set(SOURCES) <= source_names or not source_names <= {*SOURCES, *OPTIONAL_SOURCES}:
        raise ValueError('Snapshot must pin both required source files and only supported optional sources')
    if derived:
        if (release.get('algorithm') != 'abelian-basis-1' or not isinstance(data.get('id'), str)
                or set(release.get('sources', {})) != source_names or source_names != {*SOURCES, 'extraction_reviews.json'}
                or data.get('downloads') != {} or not re.fullmatch(r'[0-9a-f]{64}', str(release.get('audit_sha256', '')))):
            raise ValueError('Invalid derived Abelian-basis snapshot')
        for name, item in release['sources'].items():
            expected_url = f'https://github.com/{REPOSITORY}/releases/download/{tag}/{name}.gz'
            if item.get('url') != expected_url:
                raise ValueError('Unexpected parent snapshot download origin or tag')
    pin_sets = [(data['sources'], not derived)]
    if derived:
        pin_sets.append((release['sources'], True))
    for sources, compressed in pin_sets:
        for item in sources.values():
            for key in (('bytes', 'compressedBytes') if compressed else ('bytes',)):
                if type(item.get(key)) is not int or item[key] < 0:
                    raise ValueError('Invalid snapshot byte count')
            for key in (('sha256', 'compressedSha256') if compressed else ('sha256',)):
                if not isinstance(item.get(key), str) or not re.fullmatch(r'[0-9a-f]{64}', item[key]):
                    raise ValueError('Invalid snapshot checksum')
    return data


def download_links(root=ROOT):
    data = read_descriptor(root)
    if not data or not data.get('downloads'):
        return {}
    for name in set(_source_names(root)) | data['sources'].keys():
        path = Path(root) / 'atlas' / name
        if (name not in data['sources'] or not path.exists() or
                sha256(path.read_bytes()).hexdigest() != data['sources'][name]['sha256']):
            return {}
    return data['downloads']


def _release_bytes(name, expected, source_dir):
    """Read one bounded release asset, authenticating compressed and decoded bytes."""
    if not expected['url'].startswith('https://github.com/' + REPOSITORY + '/releases/download/'):
        raise ValueError('Unexpected snapshot download origin')
    if expected['compressedBytes'] > 256 * 1024**2 or expected['bytes'] > 2 * 1024**3:
        raise ValueError('Snapshot exceeds restoration bound')
    plain = source_dir / name if source_dir else None
    if plain is not None and plain.is_file():
        with plain.open('rb') as stream:
            raw = stream.read(expected['bytes'] + 1)
    else:
        if source_dir is None:
            request = urllib.request.Request(expected['url'], headers={'User-Agent': 'BSM-Atlas-snapshot'})
            stream = urllib.request.urlopen(request, timeout=60)
        else:
            stream = (source_dir / (name + '.gz')).open('rb')
        with stream:
            compressed = stream.read(expected['compressedBytes'] + 1)
        if len(compressed) != expected['compressedBytes'] or sha256(compressed).hexdigest() != expected['compressedSha256']:
            raise ValueError('Snapshot compressed hash/length mismatch: ' + name)
        with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as decoded:
            raw = decoded.read(expected['bytes'] + 1)
    if len(raw) != expected['bytes'] or sha256(raw).hexdigest() != expected['sha256']:
        raise ValueError('Snapshot source hash/length mismatch: ' + name)
    return raw


def _validate_source(name, path):
    parsed = json.loads(path.read_bytes())
    if name == 'catalogue.json':
        from .catalogue import validate
        validate(parsed)
    elif name == 'extraction_reviews.json':
        from .publication_provenance import public_inventory_reviews
        if public_inventory_reviews(parsed) != parsed:
            raise ValueError('Inventory review snapshot contains private working artifacts')
    elif name == 'attributions.json':
        from .attribution_research import load_attributions
        if parsed.get('schema_version') != 'bsm-atlas-attributions-1' or not isinstance(parsed.get('entries'), list):
            raise ValueError('Invalid attribution snapshot')
        load_attributions(path)
    elif name == 'attribution_reviews.json':
        from .attribution_review import load_reviews
        load_reviews(path)
    elif parsed.get('schema_version') != 'atlas-literature-links-1':
        raise ValueError('Invalid literature snapshot')


def _verify_source(path, expected):
    from .derived_snapshot import digest
    if path.stat().st_size != expected['bytes'] or digest(path) != expected['sha256']:
        raise ValueError('Working source differs from pinned publication: ' + path.name)


def restore(root=ROOT, *, source_dir=None):
    """Restore missing inputs only. Verify the complete derivation before installing any files."""
    from .catalogue import source_lock
    root = Path(root)
    atlas = root / 'atlas'
    source_dir = Path(source_dir) if source_dir is not None else None
    descriptor = read_descriptor(root)
    names = descriptor['sources'] if descriptor else SOURCES
    if (atlas / 'authorship-policy.json').exists():
        names = [name for name in names if name not in {'attributions.json', 'attribution_reviews.json'}]
    if all((atlas / name).exists() for name in names):
        return
    if descriptor is None:
        raise ValueError('No pinned source snapshot; supply atlas/snapshot.json')
    with source_lock(atlas / 'catalogue.json', wait=True), tempfile.TemporaryDirectory(dir=atlas) as temp:
        stage = Path(temp)
        missing = [name for name in names if not (atlas / name).exists()]
        if not missing:
            return
        if descriptor.get('derivation'):
            from .derived_snapshot import derive
            # Never attach pinned sidecars to a different working catalogue.
            for name in set(names) - set(missing):
                _verify_source(atlas / name, descriptor['sources'][name])
            parent = descriptor['derivation']
            incoming = stage / 'parent'
            incoming.mkdir()
            files = {}
            for name, expected in parent['sources'].items():
                files[name] = incoming / name
                files[name].write_bytes(_release_bytes(name, expected, source_dir))
            _, hashes = derive(files, stage, {n: v['sha256'] for n, v in parent['sources'].items()})
            if hashes['abelian_basis_audit.json'] != parent['audit_sha256']:
                raise ValueError('Derived Abelian-basis audit differs from its pinned checksum')
            for name in names:
                _verify_source(stage / name, descriptor['sources'][name])
        else:
            for name in missing:
                (stage / name).write_bytes(_release_bytes(name, descriptor['sources'][name], source_dir))
        for name in missing:
            _validate_source(name, stage / name)
        for name in missing:
            try:
                os.link(stage / name, atlas / name)
            except FileExistsError:
                _verify_source(atlas / name, descriptor['sources'][name])


def verify(root=ROOT):
    descriptor = read_descriptor(root)
    if descriptor is None:
        raise ValueError('Missing snapshot descriptor')
    unpinned = set(_source_names(root)) - descriptor['sources'].keys()
    if unpinned:
        raise ValueError('Working source differs from pinned publication: unpinned ' + ', '.join(sorted(unpinned)))
    for name in descriptor['sources']:
        _verify_source(Path(root) / 'atlas' / name, descriptor['sources'][name])
    return descriptor


def prepare(root=ROOT, output=None, *, freeze=False, target=None, terra_reviewed_luna=False):
    from .spacetime import public_catalogue_bytes
    root = Path(root)
    output = Path(output or root / '.build/data-release').resolve()
    output.mkdir(parents=True, exist_ok=True)
    if terra_reviewed_luna and not freeze:
        raise ValueError('Terra-reviewed Luna publication requires --freeze')
    if freeze:
        # Freeze catalogue/literature under their shared writer lock. Attribution
        # checkpoints use atomic replacement, so one read captures complete bytes.
        from .catalogue import source_lock
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip()
        archive = subprocess.check_output(['git', 'archive', commit], cwd=root)
        with tempfile.TemporaryDirectory(prefix='atlas-publication-') as temporary:
            checkout = Path(temporary)
            with tarfile.open(fileobj=io.BytesIO(archive)) as source:
                source.extractall(checkout, filter='data')
            with source_lock(root / 'atlas/catalogue.json', wait=True):
                raw = {name: (root / 'atlas' / name).read_bytes() for name in _source_names(root)}
                public_raw = _publication_sources(raw)
                if terra_reviewed_luna:
                    from .catalogue import write_json
                    from .publication_filter import reviewed_luna_snapshot
                    review_bytes = (root / 'atlas/extraction_reviews.json').read_bytes()
                    catalogue, literature, report = reviewed_luna_snapshot(
                        json.loads(raw['catalogue.json']), json.loads(raw['literature_links.json']),
                        json.loads(review_bytes))
                    write_json(checkout / 'atlas/catalogue.json', catalogue)
                    write_json(checkout / 'atlas/literature_links.json', literature)
                    report['input_sha256'] = {name: sha256(value).hexdigest() for name, value in raw.items()}
                    report['review_registry_sha256'] = sha256(review_bytes).hexdigest()
                    for name in OPTIONAL_SOURCES:
                        if name in public_raw:
                            (checkout / 'atlas' / name).write_bytes(public_raw[name])
                else:
                    for name, payload in public_raw.items():
                        (checkout / 'atlas' / name).write_bytes(payload)
                for name in OPTIONAL_SOURCES:
                    if name not in raw:
                        (checkout / 'atlas' / name).unlink(missing_ok=True)
            catalogue_path = checkout / 'atlas/catalogue.json'
            selected = catalogue_path.read_bytes()
            publishable = public_catalogue_bytes(selected, root)
            catalogue_path.write_bytes(publishable)
            if terra_reviewed_luna:
                final_ids = {entry['id'] for entry in json.loads(publishable)['entries']}
                report['spacetime_excluded_entry_ids'] = sorted(
                    entry['id'] for entry in catalogue['entries'] if entry['id'] not in final_ids)
                report['after_spacetime_filter'] = {'entries': len(final_ids), 'papers': len(catalogue['papers'])}
                write_json(output / 'review-selection.json', report)
            import sys
            subprocess.run(['make', 'build', 'PYTHON=' + sys.executable], cwd=checkout, check=True)
            subprocess.run(['make', 'check', 'PYTHON=' + sys.executable], cwd=checkout, check=True)
            return prepare(checkout, output, target=commit)
    catalogue = public_catalogue_bytes((root / 'atlas/catalogue.json').read_bytes(), root)
    if (root / 'website/catalogue.json').read_bytes() != catalogue:
        raise ValueError('Build is stale. Use prepare --freeze while ingestion is running.')
    literature = (root / 'atlas/literature_links.json').read_bytes()
    sources = {'catalogue.json': catalogue, 'literature_links.json': literature}
    sources.update({name: (root / 'atlas' / name).read_bytes() for name in OPTIONAL_SOURCES
                    if (root / 'atlas' / name).exists()})
    if _publication_sources(sources) != sources:
        raise ValueError('Research records contain local artifacts. Use prepare --freeze to build public copies.')
    if 'attributions.json' in sources:
        from .attribution_research import load_attributions
        with tempfile.NamedTemporaryFile(suffix='.json') as captured:
            captured.write(sources['attributions.json']); captured.flush()
            attributions = load_attributions(captured.name)
        export = root / 'website/field-catalogue.json'
        if not export.exists():
            raise ValueError('Attribution build is stale. Rebuild before preparing a publication.')
        for entry in json.loads(export.read_bytes())['entries']:
            record = attributions.get(entry['id'])
            expected = record if record and record['fingerprint'] == entry['identity']['fingerprint'] else None
            if entry.get('attribution') != expected:
                raise ValueError('Attribution build is stale. Rebuild before preparing a publication.')
    if 'attribution_reviews.json' in sources:
        from .attribution_review import load_reviews
        from .authorship import attach_review
        with tempfile.NamedTemporaryFile(suffix='.json') as captured:
            captured.write(sources['attribution_reviews.json']); captured.flush()
            reviews = load_reviews(captured.name)
        export = root / 'website/field-catalogue.json'
        if not export.exists():
            raise ValueError('Attribution review build is stale. Rebuild before preparing a publication.')
        for entry in json.loads(export.read_bytes())['entries']:
            expected = dict(entry)
            attach_review(expected, reviews)
            if entry.get('attribution_review') != expected.get('attribution_review'):
                raise ValueError('Attribution review build is stale. Rebuild before preparing a publication.')
    from .build import VERSION
    tag = 'atlas-' + sha256(catalogue).hexdigest()[:12] + '-' + sha256(literature).hexdigest()[:8] + '-' + VERSION
    if 'attributions.json' in sources:
        tag += '-authors-' + sha256(sources['attributions.json']).hexdigest()[:12]
    if 'attribution_reviews.json' in sources:
        tag += '-review-' + sha256(sources['attribution_reviews.json']).hexdigest()[:12]
    if 'extraction_reviews.json' in sources:
        tag += '-entry-review-' + sha256(sources['extraction_reviews.json']).hexdigest()[:12]
    downloads = dict(DOWNLOAD_FILES)
    for key, filename in OPTIONAL_DOWNLOAD_FILES.items():
        source_downloads = {'attributions': 'attributions.json', 'attribution-reviews': 'attribution_reviews.json', 'entry-reviews':'extraction_reviews.json'}
        if ((key in source_downloads and source_downloads[key] in sources) or
                (key not in source_downloads and (root / 'website/downloads' / filename.removesuffix('.gz')).exists())):
            downloads[key] = filename
    base = 'https://github.com/' + REPOSITORY + '/releases/download/' + tag + '/'
    descriptor = {'schema_version': 'atlas-data-snapshot-1', 'repository': REPOSITORY,
                  'tag': tag, 'target': target, 'sources': {},
                  'downloads': {key: base + value for key, value in downloads.items()}}
    for name, raw in sources.items():
        compressed = gzip.compress(raw, mtime=0)
        (output / (name + '.gz')).write_bytes(compressed)
        descriptor['sources'][name] = {'url': base + name + '.gz', 'bytes': len(raw), 'sha256': sha256(raw).hexdigest(),
                                       'compressedBytes': len(compressed), 'compressedSha256': sha256(compressed).hexdigest()}
    for filename in downloads.values():
        if filename in {name + '.gz' for name in sources}:
            continue
        raw = (root / 'website/downloads' / filename.removesuffix('.gz')).read_bytes()
        (output / filename).write_bytes(gzip.compress(raw, mtime=0))
    data = json.loads(catalogue)
    descriptor['counts'] = {'papers': len(data['papers']), 'entries': len(data['entries'])}
    descriptor['assets'] = {name: {'bytes': (output / name).stat().st_size, 'sha256': sha256((output / name).read_bytes()).hexdigest()} for name in sorted(_asset_names(descriptor))}
    (output / 'snapshot.json').write_text(json.dumps(descriptor, indent=2) + '\n')
    return descriptor


def upload(output, *, root=ROOT):
    output = Path(output).resolve()
    snapshot_bytes = (output / 'snapshot.json').read_bytes()
    snapshot_size = len(snapshot_bytes)
    data = json.loads(snapshot_bytes)
    tag = data['tag']
    command = ['gh', 'release']
    result = subprocess.run([*command, 'view', tag, '--repo', REPOSITORY, '--json', 'isDraft,assets'], capture_output=True, text=True)
    expected_assets = _asset_names(data)
    if set(data['assets']) != expected_assets:
        raise ValueError('Unexpected prepared asset names')
    assets = [output / name for name in sorted(expected_assets)] + [output / 'snapshot.json']
    for asset in assets:
        if asset.suffix == '.gz':
            expected = data['assets'][asset.name]
            if asset.stat().st_size != expected['bytes'] or sha256(asset.read_bytes()).hexdigest() != expected['sha256']:
                raise ValueError('Prepared asset was changed: ' + asset.name)
    if result.returncode:
        if 'release not found' not in result.stderr.lower() and '404' not in result.stderr:
            raise RuntimeError(result.stderr.strip() or 'Could not inspect data release')
        notes = output / 'release-notes.txt'
        notes.write_text(f"Complete gauge–matter catalogue: {data['counts']['entries']:,} entries and {data['counts']['papers']:,} paper records.\n\nJSON, CSV and SQLite downloads are gzip-compressed. Source and asset hashes and immutable download URLs are recorded in snapshot.json.\n")
        create = [*command, 'create', tag, '--repo', REPOSITORY, '--draft', '--title', 'BSM Atlas data · ' + tag,
                  '--notes-file', str(notes), *map(str, assets)]
        if data.get('target'):
            create += ['--target', data['target']]
        subprocess.run(create, check=True)
    else:
        existing = json.loads(result.stdout)
        sizes = {asset['name']: asset['size'] for asset in existing['assets']}
        if not existing['isDraft']:
            published_text = subprocess.check_output([*command, 'download', tag, '--repo', REPOSITORY,
                                                      '--pattern', 'snapshot.json', '--output', '-'], text=True)
            snapshot_size = len(published_text.encode())
            published = json.loads(published_text)
            if (set(published['sources']) != set(data['sources']) or any(
                    published['sources'][name]['sha256'] != data['sources'][name]['sha256'] for name in data['sources'])):
                raise ValueError('Existing published snapshot has different source data')
            if published['downloads'] != data['downloads']:
                raise ValueError('Existing published snapshot has different download URLs')
            if any(sizes.get(name) != item['bytes'] for name, item in published['assets'].items()):
                raise ValueError('Published snapshot is incomplete; refusing to change it')
            # Reuse the published bytes and checksums across Python/SQLite
            # versions instead of replacing an immutable release in place.
            data = published
        else:
            for asset in assets:
                if asset.name in sizes and sizes[asset.name] != asset.stat().st_size:
                    raise ValueError('Existing draft asset differs; use its original prepared build: ' + asset.name)
            missing = [str(asset) for asset in assets if asset.name not in sizes]
            if missing:
                subprocess.run([*command, 'upload', tag, '--repo', REPOSITORY, *missing], check=True)
    state = json.loads(subprocess.check_output([*command, 'view', tag, '--repo', REPOSITORY, '--json', 'isDraft,assets'], text=True))
    sizes = {asset['name']: asset['size'] for asset in state['assets']}
    expected_sizes = {name: item['bytes'] for name, item in data['assets'].items()}
    expected_sizes['snapshot.json'] = snapshot_size
    if any(sizes.get(name) != size for name, size in expected_sizes.items()):
        raise ValueError('Release upload is incomplete; draft kept for resume')
    if state['isDraft']:
        subprocess.run([*command, 'edit', tag, '--repo', REPOSITORY, '--draft=false'], check=True)
    target = Path(root) / 'atlas/snapshot.json'
    from .catalogue import write_json
    write_json(target, data)
    return data
