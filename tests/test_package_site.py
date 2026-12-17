"""The Pages artifact serves downloads from its own verified snapshot."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from scripts.package_site import package, FILES
from bsm_atlas.snapshot import REPOSITORY
from bsm_atlas.site_downloads import PUBLIC_EXPORTS, compressed_exports, download_urls, local_files


class PackageTests(unittest.TestCase):
    def fixture(self, root, *, local=False):
        (root / 'atlas').mkdir();(root / 'website/data').mkdir(parents=True);(root / 'website/vendor').mkdir()
        raw = b'{"schema_version":"bsm-atlas-1","papers":[],"entries":[]}'
        metadata = {'bytes': len(raw), 'sha256': sha256(raw).hexdigest(), 'compressedBytes': 1,
                    'compressedSha256': '0' * 64, 'url': 'https://github.com/' + REPOSITORY + '/releases/download/fixture/source.gz'}
        for name in ['catalogue.json', 'literature_links.json']:
            (root / 'atlas' / name).write_bytes(raw)
        descriptor = {'schema_version': 'atlas-data-snapshot-1', 'repository': REPOSITORY,
                      'tag': 'fixture', 'sources': {name: metadata for name in ['catalogue.json', 'literature_links.json']}}
        descriptor['downloads'] = {} if local else {key: 'https://github.com/' + REPOSITORY
            + '/releases/download/fixture/' + filename for key, filename in PUBLIC_EXPORTS.items()}
        (root / 'atlas/snapshot.json').write_text(json.dumps(descriptor))
        for name in FILES:
            (root / 'website' / name).write_text('runtime asset')
        (root / 'website/atlas-bootstrap.js').write_text('window.ATLAS_MANIFEST_URL = "data/manifest-fixture.json";')
        urls = download_urls(descriptor['downloads'])
        (root / 'website/data/manifest-fixture.json').write_text(json.dumps({
            'sourceSha256': metadata['sha256'], 'catalogue': 'data/summary.json'}))
        (root / 'website/data/summary.json').write_text(json.dumps({'downloads': urls}))
        (root / 'website/vendor/library.js').write_text('vendored code')
        for name in ['catalogue.json', 'field-catalogue.json', 'field-catalogue-data.js', 'problem-data.js', 'mechanism-data.js']:
            (root / 'website' / name).write_text('bulk local research export')
        (root / 'website/downloads').mkdir();(root / 'website/downloads/catalogue.sqlite').write_text('bulk database')
        if any(local_files(root / 'website', urls)):
            for path, _ in local_files(root / 'website', urls):
                path.write_bytes(raw if path.name == 'catalogue.json' else path.name.encode())
            compressed_exports(root / 'website', urls, check=False)

    def test_only_runtime_assets_chunks_and_recalculated_exports_are_packaged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory);self.fixture(root);output = package(root)
            self.assertTrue((output / 'data/manifest-fixture.json').exists())
            self.assertTrue((output / 'vendor/library.js').exists())
            self.assertEqual({p.name for p in (output / 'downloads').iterdir()},
                             {'field-catalogue.csv.gz', 'field-catalogue.sqlite.gz'})
            urls = json.loads((output / 'data/summary.json').read_text())['downloads']
            self.assertTrue(urls['catalogue'].startswith('https://github.com/'))
            self.assertFalse((output / 'catalogue.json').exists())
            self.assertFalse((output / 'field-catalogue-data.js').exists())
            self.assertFalse((output / 'problem-data.js').exists())

    def test_a_different_snapshot_cannot_be_packaged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory);self.fixture(root)
            (root / 'website/data/manifest-fixture.json').write_text(json.dumps({'sourceSha256': '1' * 64}))
            with self.assertRaisesRegex(ValueError, 'does not match pinned'):
                package(root)

    def test_derived_snapshot_serves_all_compressed_downloads(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root, local=True)
            output = package(root)
            urls = json.loads((output / 'data/summary.json').read_text())['downloads']
            self.assertEqual(set(urls), set(PUBLIC_EXPORTS))
            for source, relative in local_files(root / 'website', urls):
                self.assertEqual(gzip.decompress((output / relative).read_bytes()), source.read_bytes())
                self.assertFalse((output / relative.with_suffix('')).exists())
            bad = root / 'website' / urls['sqlite']
            bad.write_bytes(gzip.compress(b'wrong database'))
            with self.assertRaisesRegex(ValueError, 'Stale compressed export'):
                package(root)

    def test_stale_release_link_cannot_override_local_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root, local=True)
            path = root / 'website/data/summary.json'
            summary = json.loads(path.read_text())
            summary['downloads']['sqlite'] = 'https://example.com/previous-release.sqlite.gz'
            path.write_text(json.dumps(summary))
            with self.assertRaisesRegex(ValueError, 'download links'):
                package(root)
