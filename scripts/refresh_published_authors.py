#!/usr/bin/env python3
"""Refresh author records in a checked site without changing scientific records."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bsm_atlas.paper_authorship import attach, data as authorship_data
from bsm_atlas.author_directory import directory
from bsm_atlas.web_bundle import Bundle, encoded, pages
from bsm_atlas.build import version_script_assets


def refresh(site, source_path, snapshot_path):
    site = Path(site)
    raw = Path(source_path).read_bytes()
    snapshot = json.loads(Path(snapshot_path).read_bytes())
    boot = (site / 'atlas-bootstrap.js').read_text()
    old_path = json.loads(boot.split(' = ', 1)[1].strip().removesuffix(';'))
    manifest = json.loads((site / old_path).read_bytes())
    source_hash = sha256(raw).hexdigest()
    if source_hash != snapshot['sources']['catalogue.json']['sha256'] or source_hash != manifest['sourceSha256']:
        raise ValueError('Author refresh requires the exact currently published catalogue')
    source = json.loads(raw)
    summary = json.loads((site / manifest['catalogue']).read_bytes())
    if {e['id'] for e in summary['entries']} != {e['id'] for e in source['entries']}:
        raise ValueError('Published entries differ from source entries')
    papers = {p['id']: p for p in source['papers']}
    entries = {e['id']: e for e in source['entries']}
    for entry in entries.values():
        attach(entry, papers)
    data = {'entries': list(entries.values()), **authorship_data(entries.values())}
    index, entry_rows = directory(data)
    bundle = Bundle()
    records = {}
    for author in index:
        chunks = pages(entry_rows[author['id']])
        author['pageCount'] = len(chunks)
        for number, rows in enumerate(chunks, 1):
            records[author['id'] + '\n' + str(number)] = {
                'author': author, 'rows': rows, 'page': number,
                'pages': len(chunks), 'total': author['entryCount']}
    manifest['authors'] = bundle.blob(index)
    manifest['records']['author_credits'] = bundle.blob(bundle.shards(records))
    # Only replace author metadata inside entry bodies. Everything describing
    # the model, its properties, literature and addition history stays identical.
    routes = json.loads((site / manifest['records']['entries']).read_bytes())
    updated = {}
    for prefix, path in routes.items():
        bodies = json.loads((site / path).read_bytes())
        for identifier, body in bodies.items():
            body['author_credit'] = entries[identifier]['author_credit']
        updated[prefix] = bundle.blob(bodies)
    manifest['records']['entries'] = bundle.blob(updated)
    summary['downloads'] = snapshot['downloads']
    manifest['catalogue'] = bundle.blob(summary)
    name = 'data/manifest-' + sha256(encoded(manifest)).hexdigest() + '.json'
    bundle.files[name] = encoded(manifest)
    bootstrap = ('window.ATLAS_MANIFEST_URL = ' + json.dumps(name) + ';\n').encode()
    for path, value in bundle.files.items():
        destination = site / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(value)
    (site / 'atlas-bootstrap.js').write_bytes(bootstrap)
    html = site / 'index.html'
    text = re.sub(r'(<a data-download="(catalogue|field-catalogue)" href=")[^"]*(")',
                  lambda match: match[1] + snapshot['downloads'].get(match[2], '') + match[3], html.read_text())
    html.write_text(version_script_assets(text, {'atlas-bootstrap.js': bootstrap}))
    # Retain only content-addressed files reachable from the current manifest.
    reachable = {name}
    pending = [manifest]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
        elif isinstance(value, str) and value.startswith('data/') and value not in reachable:
            reachable.add(value)
            if value.endswith('.json'):
                pending.append(json.loads((site / value).read_bytes()))
    for path in (site / 'data').rglob('*'):
        if path.is_file() and path.relative_to(site).as_posix() not in reachable:
            path.unlink()
    print(f"Refreshed {len(index)} authors and {len(data['entry_authors'])} direct entry links; scientific records retained.")
    return data


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('site', type=Path)
    parser.add_argument('source', type=Path)
    parser.add_argument('--snapshot', type=Path, default=Path('atlas/snapshot.json'))
    args = parser.parse_args()
    refresh(args.site, args.source, args.snapshot)
