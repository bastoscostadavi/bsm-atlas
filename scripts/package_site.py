#!/usr/bin/env python3
"""Package the runtime, static chunks and matching public download assets."""
from hashlib import file_digest
from pathlib import Path
import json
import shutil
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bsm_atlas.snapshot import verify
from bsm_atlas.site_downloads import compressed_exports, download_urls, local_files

FILES = ['index.html', 'field-catalogue.css', 'atlas-bootstrap.js', 'atlas-store.js',
         'field-catalogue.js', 'field-matrix.js', 'representation-diagrams.js',
         'problem-explorer.js', 'connection-explorer.js', 'atlas-map.js', 'favicon.svg', 'favicon-dark.svg',
         'social-preview.svg', 'social-preview.png', 'entry.schema.json', 'catalogue.schema.json']


def package(root=ROOT, output=None):
    root = Path(root)
    snapshot = verify(root)
    output = Path(output or root / '.build/site')
    website = root / 'website'
    boot = (website / 'atlas-bootstrap.js').read_text()
    manifest_path = json.loads(boot.split(' = ', 1)[1].strip().removesuffix(';'))
    manifest = json.loads((website / manifest_path).read_text())
    if manifest['sourceSha256'] != snapshot['sources']['catalogue.json']['sha256']:
        raise ValueError('Public bundle does not match pinned source snapshot')
    summary = json.loads((website / manifest['catalogue']).read_bytes())
    downloads = download_urls(snapshot.get('downloads', {}))
    if summary['downloads'] != downloads:
        raise ValueError('Public download links do not match the pinned snapshot')
    local = list(local_files(website, downloads))
    if any(raw == website / 'catalogue.json' for raw, _ in local):
        with (website / 'catalogue.json').open('rb') as handle:
            if file_digest(handle, 'sha256').hexdigest() != manifest['sourceSha256']:
                raise ValueError('Catalogue download differs from the public bundle')
    compressed_exports(website, downloads, check=True)
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    for name in FILES:
        shutil.copyfile(website / name, output / name)
    for name in ('data', 'vendor'):
        shutil.copytree(website / name, output / name)
    for _, relative in local:
        (output / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(website / relative, output / relative)
    size = sum(path.stat().st_size for path in output.rglob('*') if path.is_file())
    print(f'Public site: {size / 1024**2:.2f} MiB')
    return output


if __name__ == '__main__':
    package()
