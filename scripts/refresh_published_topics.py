#!/usr/bin/env python3
"""Refresh navigation topics while retaining the exact checked scientific data."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bsm_atlas import topics
from bsm_atlas.web_bundle import Bundle, annotation_layers, encoded, paper_order
from bsm_atlas.build import version_script_assets


def refresh(site, source_path, snapshot_path, *, root=ROOT):
    site, root = Path(site), Path(root)
    source_raw = Path(source_path).read_bytes()
    source_hash = sha256(source_raw).hexdigest()
    snapshot = json.loads(Path(snapshot_path).read_bytes())
    bootstrap = (site/'atlas-bootstrap.js').read_text()
    old_path = json.loads(bootstrap.split(' = ', 1)[1].strip().removesuffix(';'))
    old_manifest = json.loads((site/old_path).read_bytes())
    if source_hash != snapshot['sources']['catalogue.json']['sha256'] or source_hash != old_manifest['sourceSha256']:
        raise ValueError('Topic refresh requires the exact checked published catalogue')
    source = json.loads(source_raw)
    summary = json.loads((site/old_manifest['catalogue']).read_bytes())
    if {e['id'] for e in source['entries']} != {e['id'] for e in summary['entries']}:
        raise ValueError('Published entries differ from the pinned catalogue')
    annotations = {kind: topics.preview(kind, source_path,
        root/'atlas/topic-metadata.json.gz', root/'atlas/topic-keywords.json')
        for kind in ('problems', 'mechanisms')}
    bundle = Bundle()
    ordered = sorted(source['papers'], key=paper_order)
    urls, routes = annotation_layers(bundle, annotations, {p['id']: i for i, p in enumerate(ordered)})
    manifest = {**old_manifest, 'annotations': urls, 'records': dict(old_manifest['records'])}
    for key, records in routes.items():
        manifest['records'][key] = bundle.blob(records)
    # These references bind the exact science, identities, memberships, paper
    # records, authors, properties and search indexes from the checked artifact.
    for key, value in old_manifest.items():
        if key not in ('annotations', 'records') and manifest[key] != value:
            raise ValueError('Topic refresh changed protected catalogue metadata')
    for key, value in old_manifest['records'].items():
        if not key.startswith('evidence_') and manifest['records'][key] != value:
            raise ValueError('Topic refresh changed scientific records')
    name = 'data/manifest-'+sha256(encoded(manifest)).hexdigest()+'.json'
    bundle.files[name] = encoded(manifest)
    for path, value in bundle.files.items():
        destination = site/path
        if destination.exists() and destination.read_bytes() != value:
            raise ValueError('Content-addressed record collision')
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(value)
    assets = {}
    for script in ('problem-explorer.js', 'connection-explorer.js'):
        raw = (root/'website'/script).read_bytes()
        (site/script).write_bytes(raw)
        subprocess.run(['node', '--check', str(site/script)], check=True)
        assets[script] = raw
    raw = ('window.ATLAS_MANIFEST_URL = '+json.dumps(name)+';\n').encode()
    (site/'atlas-bootstrap.js').write_bytes(raw)
    assets['atlas-bootstrap.js'] = raw
    html = site/'index.html'
    html.write_text(version_script_assets(html.read_text(), assets))
    # Drop old topic records only when unreachable from the new immutable root.
    reachable, pending = {name}, [manifest]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
        elif isinstance(value, str) and value.startswith('data/') and value not in reachable:
            reachable.add(value)
            if value.endswith('.json'):
                pending.append(json.loads((site/value).read_bytes()))
    for path in (site/'data').rglob('*'):
        if path.is_file() and path.relative_to(site).as_posix() not in reachable:
            path.unlink()
    for kind, payload in annotations.items():
        print(kind, json.dumps(payload['summary']), flush=True)
    print('Scientific records and catalogue checksum retained:', source_hash, flush=True)
    return manifest


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('site', type=Path)
    parser.add_argument('source', type=Path)
    parser.add_argument('--snapshot', type=Path, default=ROOT/'atlas/snapshot.json')
    args = parser.parse_args()
    refresh(args.site, args.source, args.snapshot)
