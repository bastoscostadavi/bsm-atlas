"""Pinned downloads are checked before restoring, and never overwrite ingestion."""
from copy import deepcopy
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from bsm_atlas.snapshot import restore, verify, REPOSITORY


class SnapshotTests(unittest.TestCase):
    def test_bibliographic_policy_does_not_restore_retired_author_commentary(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);descriptor,compressed=self.fixture(root)
            raw=json.dumps({'schema_version':'bsm-atlas-attributions-1','entries':[]}).encode();zipped=gzip.compress(raw)
            descriptor['sources']['attributions.json']={'url':'https://example.org/attributions.json.gz','bytes':len(raw),'sha256':sha256(raw).hexdigest(),
                'compressedBytes':len(zipped),'compressedSha256':sha256(zipped).hexdigest()}
            (root/'atlas/snapshot.json').write_text(json.dumps(descriptor))
            (root/'atlas/authorship-policy.json').write_text('{"schema_version":"atlas-authorship-policy-1","credit":"oldest_associated_paper"}')
            with patch('bsm_atlas.snapshot.urllib.request.urlopen',side_effect=self.response(compressed)):
                restore(root)
            self.assertFalse((root/'atlas/attributions.json').exists())

    def test_optional_review_source_is_restored_and_verified(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); descriptor, compressed = self.fixture(root)
            raw = json.dumps({'schema_version': 'bsm-atlas-attribution-reviews-1', 'entries': []}).encode()
            zipped = gzip.compress(raw, mtime=0)
            compressed['attribution_reviews.json'] = zipped
            descriptor['sources']['attribution_reviews.json'] = {
                'url': 'https://github.com/' + REPOSITORY + '/releases/download/fixture/attribution_reviews.json.gz',
                'bytes': len(raw), 'sha256': sha256(raw).hexdigest(),
                'compressedBytes': len(zipped), 'compressedSha256': sha256(zipped).hexdigest()}
            (root / 'atlas/snapshot.json').write_text(json.dumps(descriptor))
            with patch('bsm_atlas.snapshot.urllib.request.urlopen', side_effect=self.response(compressed)):
                restore(root)
            self.assertEqual((root / 'atlas/attribution_reviews.json').read_bytes(), raw)
            self.assertEqual(verify(root), descriptor)

    def test_inventory_review_source_is_projected_restored_and_verified(self):
        from bsm_atlas.snapshot import _publication_sources
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); descriptor, compressed = self.fixture(root)
            native = {'schema_version': 'luna-terra-entry-review-1', 'papers': {'p': {
                'state': 'agreement', 'checked': True, 'job': '/tmp/private'}}}
            raw = _publication_sources({'extraction_reviews.json': json.dumps(native).encode()})['extraction_reviews.json']
            self.assertTrue(json.loads(raw)['publication_only'])
            zipped = gzip.compress(raw, mtime=0)
            compressed['extraction_reviews.json'] = zipped
            descriptor['sources']['extraction_reviews.json'] = {
                'url': 'https://github.com/' + REPOSITORY + '/releases/download/fixture/extraction_reviews.json.gz',
                'bytes': len(raw), 'sha256': sha256(raw).hexdigest(),
                'compressedBytes': len(zipped), 'compressedSha256': sha256(zipped).hexdigest()}
            (root / 'atlas/snapshot.json').write_text(json.dumps(descriptor))
            with patch('bsm_atlas.snapshot.urllib.request.urlopen', side_effect=self.response(compressed)):
                restore(root)
            self.assertEqual((root / 'atlas/extraction_reviews.json').read_bytes(), raw)
            self.assertEqual(verify(root), descriptor)

    def fixture(self, root):
        (root / 'atlas').mkdir()
        records = {'catalogue.json': {'schema_version': 'bsm-atlas-1', 'papers': [], 'entries': []},
                   'literature_links.json': {'schema_version': 'atlas-literature-links-1', 'papers': {}}}
        descriptor = {'schema_version': 'atlas-data-snapshot-1', 'repository': REPOSITORY,
                      'tag': 'fixture', 'sources': {}}
        compressed = {}
        for name, value in records.items():
            raw = json.dumps(value).encode(); zipped = gzip.compress(raw, mtime=0); compressed[name] = zipped
            descriptor['sources'][name] = {'url': 'https://github.com/' + REPOSITORY + '/releases/download/fixture/' + name + '.gz',
                'bytes': len(raw), 'sha256': sha256(raw).hexdigest(), 'compressedBytes': len(zipped), 'compressedSha256': sha256(zipped).hexdigest()}
        (root / 'atlas/snapshot.json').write_text(json.dumps(descriptor))
        return descriptor, compressed

    def response(self, compressed):
        return lambda request, **_kwargs: io.BytesIO(compressed[request.full_url.split('/')[-1].removesuffix('.gz')])

    def test_restore_verifies_both_sources_and_preserves_existing_work(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); _, compressed = self.fixture(root)
            with patch('bsm_atlas.snapshot.urllib.request.urlopen', side_effect=self.response(compressed)) as fetch:
                restore(root); self.assertEqual(fetch.call_count, 2)
                self.assertEqual(verify(root)['tag'], 'fixture')
                current = root / 'atlas/catalogue.json'; current.write_text('new ingestion data')
                restore(root); self.assertEqual(fetch.call_count, 2)
                self.assertEqual(current.read_text(), 'new ingestion data')
                with self.assertRaisesRegex(ValueError, 'differs from pinned'):
                    verify(root)

    def test_wrong_compressed_bytes_never_become_a_catalogue(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); _, compressed = self.fixture(root)
            compressed['catalogue.json'] = b'corrupt payload'
            with patch('bsm_atlas.snapshot.urllib.request.urlopen', side_effect=self.response(compressed)):
                with self.assertRaisesRegex(ValueError, 'compressed hash/length'):
                    restore(root)
            self.assertFalse((root / 'atlas/catalogue.json').exists())

    def test_declared_expansion_bound_and_raw_hash_are_enforced(self):
        for change in ['length', 'hash']:
            with self.subTest(change=change), tempfile.TemporaryDirectory() as directory:
                root = Path(directory); descriptor, compressed = self.fixture(root)
                source = descriptor['sources']['catalogue.json']
                if change == 'length':
                    source['bytes'] -= 1
                else:
                    source['sha256'] = '0' * 64
                (root / 'atlas/snapshot.json').write_text(json.dumps(descriptor))
                with patch('bsm_atlas.snapshot.urllib.request.urlopen', side_effect=self.response(compressed)):
                    with self.assertRaises(ValueError):
                        restore(root)
                self.assertFalse((root / 'atlas/catalogue.json').exists())

    def test_unexpected_download_origin_is_rejected_before_fetch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); descriptor, compressed = self.fixture(root)
            descriptor['sources']['catalogue.json']['url'] = 'https://example.com/catalogue.json.gz'
            (root / 'atlas/snapshot.json').write_text(json.dumps(descriptor))
            with patch('bsm_atlas.snapshot.urllib.request.urlopen') as fetch:
                with self.assertRaisesRegex(ValueError, 'origin'):
                    restore(root)
                fetch.assert_not_called()

    def test_optional_attribution_source_is_restored_and_verified(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); descriptor, compressed = self.fixture(root)
            raw = json.dumps({'schema_version': 'bsm-atlas-attributions-1', 'entries': []}).encode()
            zipped = gzip.compress(raw, mtime=0)
            compressed['attributions.json'] = zipped
            descriptor['sources']['attributions.json'] = {
                'url': 'https://github.com/' + REPOSITORY + '/releases/download/fixture/attributions.json.gz',
                'bytes': len(raw), 'sha256': sha256(raw).hexdigest(),
                'compressedBytes': len(zipped), 'compressedSha256': sha256(zipped).hexdigest()}
            (root / 'atlas/snapshot.json').write_text(json.dumps(descriptor))
            with patch('bsm_atlas.snapshot.urllib.request.urlopen', side_effect=self.response(compressed)) as fetch:
                restore(root)
                self.assertEqual(fetch.call_count, 3)
            self.assertEqual((root / 'atlas/attributions.json').read_bytes(), raw)
            self.assertEqual(verify(root), descriptor)
            (root / 'atlas/attributions.json').write_text('{}')
            with self.assertRaisesRegex(ValueError, 'attributions.json'):
                verify(root)

class DerivedSnapshotTests(unittest.TestCase):
    def fixture(self, root):
        from bsm_atlas.derived_snapshot import derive
        atlas = root / 'atlas'
        atlas.mkdir()
        inputs = root / 'release'
        inputs.mkdir()
        results = root / 'expected'
        results.mkdir()
        records = {'catalogue.json': {'schema_version': 'bsm-atlas-1', 'papers': [], 'entries': []},
                   'literature_links.json': {'schema_version': 'atlas-literature-links-1', 'papers': {}},
                   'extraction_reviews.json': {'schema_version': 'luna-terra-entry-review-1', 'papers': {}, 'publication_only': True}}
        info, paths, compressed = {}, {}, {}
        for name, record in records.items():
            raw = json.dumps(record).encode()
            paths[name] = inputs / name
            paths[name].write_bytes(raw)
            zipped = gzip.compress(raw, mtime=0)
            compressed[name] = zipped
            info[name] = {'url': f'https://github.com/{REPOSITORY}/releases/download/parent/{name}.gz',
                          'bytes': len(raw), 'sha256': sha256(raw).hexdigest(),
                          'compressedBytes': len(zipped), 'compressedSha256': sha256(zipped).hexdigest()}
        _, hashes = derive(paths, results, {name: row['sha256'] for name, row in info.items()})
        desc = {'schema_version': 'atlas-derived-snapshot-1', 'id': 'test', 'repository': REPOSITORY,
                'sources': {name: {'bytes': (results / name).stat().st_size, 'sha256': hashes[name]} for name in records},
                'downloads': {}, 'derivation': {'algorithm': 'abelian-basis-1', 'tag': 'parent', 'sources': info,
                                                'audit_sha256': hashes['abelian_basis_audit.json']}}
        (atlas / 'snapshot.json').write_text(json.dumps(desc))
        return desc, inputs, results, compressed

    def test_fresh_download_then_resume_and_preserve_live_changes(self):
        from bsm_atlas.snapshot import download_links
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            descriptor, inputs, _, compressed = self.fixture(root)
            with patch('bsm_atlas.snapshot.urllib.request.urlopen', side_effect=SnapshotTests().response(compressed)) as fetch:
                restore(root)
            self.assertEqual(fetch.call_count, 3)
            self.assertEqual(verify(root), descriptor)
            self.assertEqual(download_links(root), {})
            catalogue = root / 'atlas/catalogue.json'
            inode = catalogue.stat().st_ino
            (root / 'atlas/extraction_reviews.json').unlink()
            restore(root, source_dir=inputs)
            self.assertEqual(verify(root), descriptor)
            self.assertEqual(catalogue.stat().st_ino, inode)
            catalogue.write_text('future research')
            restore(root)
            self.assertEqual(catalogue.read_text(), 'future research')
            (root / 'atlas/literature_links.json').unlink()
            with self.assertRaisesRegex(ValueError, 'differs from pinned'):
                restore(root, source_dir=inputs)
            self.assertFalse((root / 'atlas/literature_links.json').exists())
            self.assertEqual(catalogue.read_text(), 'future research')

    def test_bad_derived_pin_installs_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            desc, inputs, _, _ = self.fixture(root)
            for field in ('outputs', 'audit'):
                with self.subTest(field=field):
                    invalid = deepcopy(desc)
                    if field == 'audit':
                        invalid['derivation']['audit_sha256'] = '1' * 64
                    else:
                        invalid['sources']['extraction_reviews.json']['sha256'] = '2' * 64
                    (root / 'atlas/snapshot.json').write_text(json.dumps(invalid))
                    with self.assertRaises(ValueError):
                        restore(root, source_dir=inputs)
                    self.assertTrue(all(not (root / 'atlas' / name).exists() for name in desc['sources']))


class SnapshotPublicationTests(unittest.TestCase):
    def test_publication_projects_research_before_exports_and_refuses_raw_prepare(self):
        from bsm_atlas.snapshot import _publication_sources, prepare
        from bsm_atlas.attribution_review import digest
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); output, _, _ = self.prepare_fixture(root)
            luna = {'schema_version': 'bsm-atlas-attributions-1', 'entries': [{
                'entry_id': 'e', 'fingerprint': 'a' * 64, 'status': 'unresolved',
                'notes': 'Read /Users/davicosta/local/source', 'corpus_meta': {'path': '/tmp/source'}}]}
            original = deepcopy(luna)
            path = root / 'atlas/attributions.json'; path.write_text(json.dumps(luna))
            raw = {'attributions.json': path.read_bytes(), 'catalogue.json': b'unchanged'}
            clean = _publication_sources(raw)
            self.assertEqual(luna, original)
            self.assertEqual(clean['catalogue.json'], raw['catalogue.json'])
            self.assertNotIn(b'/Users/', clean['attributions.json'])
            self.assertNotEqual(digest(json.loads(clean['attributions.json'])), digest(luna))
            self.assertEqual(_publication_sources(clean), clean)
            with self.assertRaisesRegex(ValueError, 'Use prepare --freeze'):
                prepare(root, output)
            self.assertEqual(json.loads(path.read_bytes()), original)

    def test_review_source_is_pinned_and_changes_release_tag(self):
        from bsm_atlas.snapshot import prepare, download_links
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); output, legacy, _ = self.prepare_fixture(root)
            source = root / 'atlas/attribution_reviews.json'
            source.write_text(json.dumps({'schema_version':'bsm-atlas-attribution-reviews-1','entries':[]}))
            (root / 'website/field-catalogue.json').write_text(json.dumps({'entries':[]}))
            first = prepare(root, output)
            self.assertIn('attribution_reviews.json', first['sources'])
            self.assertIn('attribution-reviews', first['downloads'])
            self.assertNotEqual(first['tag'], legacy['tag'])
            self.assertEqual(gzip.decompress((output / 'attribution_reviews.json.gz').read_bytes()), source.read_bytes())
            (root / 'atlas/snapshot.json').write_text(json.dumps(first))
            self.assertEqual(download_links(root), first['downloads'])
            source.write_text(json.dumps({'schema_version':'bsm-atlas-attribution-reviews-1','entries':[]}, indent=2))
            self.assertEqual(download_links(root), {})
            self.assertNotEqual(prepare(root, output)['tag'], first['tag'])

    def prepare_fixture(self, root):
        from bsm_atlas.snapshot import prepare, DOWNLOAD_FILES
        (root / 'atlas').mkdir();(root / 'website/downloads').mkdir(parents=True)
        raw = json.dumps({'schema_version': 'bsm-atlas-1', 'papers': [], 'entries': []}).encode()
        (root / 'atlas/catalogue.json').write_bytes(raw);(root / 'website/catalogue.json').write_bytes(raw)
        (root / 'atlas/literature_links.json').write_text(json.dumps({'schema_version': 'atlas-literature-links-1', 'papers': {}}))
        for filename in DOWNLOAD_FILES.values():
            if filename != 'catalogue.json.gz':
                (root / 'website/downloads' / filename.removesuffix('.gz')).write_bytes(b'validated export fixture')
        output = root / 'prepared';data = prepare(root, output)
        state = {'isDraft': True, 'assets': [{'name': path.name, 'size': path.stat().st_size}
                                           for path in output.iterdir() if path.suffix in {'.gz', '.json'}]}
        return output, data, state

    def test_draft_is_published_only_after_all_assets_are_uploaded(self):
        from bsm_atlas.snapshot import upload
        from subprocess import CompletedProcess
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory);output, data, state = self.prepare_fixture(root)
            with patch('bsm_atlas.snapshot.subprocess.run', return_value=CompletedProcess([], 1, '', 'release not found')) as run, \
                 patch('bsm_atlas.snapshot.subprocess.check_output', return_value=json.dumps(state)):
                upload(output, root=root)
            commands = [call.args[0] for call in run.call_args_list]
            self.assertIn('--draft', commands[1]);self.assertIn('--draft=false', commands[-1])
            self.assertFalse(any('--clobber' in command for command in commands))
            self.assertEqual(json.loads((root / 'atlas/snapshot.json').read_text())['tag'], data['tag'])
            self.assertTrue((root / 'atlas/catalogue.json').exists())

    def test_incomplete_upload_stays_draft_and_does_not_update_descriptor(self):
        from bsm_atlas.snapshot import upload
        from subprocess import CompletedProcess
        for missing in ('catalogue.json.gz', 'snapshot.json'):
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as directory:
                root = Path(directory);output, data, state = self.prepare_fixture(root)
                state['assets'] = [asset for asset in state['assets'] if asset['name'] != missing]
                with patch('bsm_atlas.snapshot.subprocess.run', return_value=CompletedProcess([], 1, '', 'release not found')) as run, \
                     patch('bsm_atlas.snapshot.subprocess.check_output', return_value=json.dumps(state)):
                    with self.assertRaisesRegex(ValueError, 'incomplete'):
                        upload(output, root=root)
                self.assertFalse((root / 'atlas/snapshot.json').exists())
                self.assertFalse(any('--draft=false' in call.args[0] for call in run.call_args_list))

    def test_published_release_reuses_its_existing_descriptor(self):
        from bsm_atlas.snapshot import upload
        from subprocess import CompletedProcess
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory);output, data, state = self.prepare_fixture(root);state['isDraft'] = False
            published = deepcopy(data);published['sources']['catalogue.json']['compressedSha256'] = '1' * 64
            for asset in state['assets']:
                if asset['name'] == 'snapshot.json': asset['size'] = len(json.dumps(published).encode())
            with patch('bsm_atlas.snapshot.subprocess.run', return_value=CompletedProcess([], 0, json.dumps(state), '')) as run, \
                 patch('bsm_atlas.snapshot.subprocess.check_output', side_effect=[json.dumps(published), json.dumps(state)]):
                result = upload(output, root=root)
            self.assertEqual(result, published)
            self.assertEqual(len(run.call_args_list), 1)
            self.assertEqual(json.loads((root / 'atlas/snapshot.json').read_text()), published)

    def test_attribution_hash_changes_tag_and_invalidates_download_links(self):
        from bsm_atlas.snapshot import prepare, download_links
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); output, legacy, _ = self.prepare_fixture(root)
            (root / 'atlas/snapshot.json').write_text(json.dumps(legacy))
            self.assertEqual(download_links(root), legacy['downloads'])
            source = root / 'atlas/attributions.json'
            source.write_text(json.dumps({'schema_version': 'bsm-atlas-attributions-1', 'entries': []}))
            self.assertEqual(download_links(root), {})
            with self.assertRaisesRegex(ValueError, 'unpinned attributions.json'):
                verify(root)
            (root / 'website/field-catalogue.json').write_text(json.dumps({'entries': []}))
            (root / 'website/downloads/authors.csv').write_text('author_id,name\n')
            (root / 'website/downloads/entry-authors.csv').write_text('entry_id,author_id\n')
            first = prepare(root, output)
            self.assertNotEqual(first['tag'], legacy['tag'])
            self.assertIn('attributions.json', first['sources'])
            self.assertTrue({'authors', 'entry-authors', 'attributions'} <= first['downloads'].keys())
            self.assertEqual(gzip.decompress((output / 'attributions.json.gz').read_bytes()), source.read_bytes())
            (root / 'atlas/snapshot.json').write_text(json.dumps(first))
            self.assertEqual(download_links(root), first['downloads'])
            source.write_text(json.dumps({'schema_version': 'bsm-atlas-attributions-1', 'entries': []}, indent=2))
            self.assertEqual(download_links(root), {})
            second = prepare(root, output)
            self.assertNotEqual(first['tag'], second['tag'])
            self.assertNotEqual(first['sources']['attributions.json']['sha256'], second['sources']['attributions.json']['sha256'])

    def test_changed_attribution_requires_rebuilding_entry_exports(self):
        from bsm_atlas.snapshot import prepare
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); output, _, _ = self.prepare_fixture(root)
            record = {'entry_id': 'entry', 'fingerprint': '0' * 64, 'status': 'pending', 'original_proposal': None}
            (root / 'atlas/attributions.json').write_text(json.dumps({
                'schema_version': 'bsm-atlas-attributions-1', 'entries': [record]}))
            export = root / 'website/field-catalogue.json'
            entry = {'id': 'entry', 'identity': {'fingerprint': '0' * 64}, 'attribution': record}
            export.write_text(json.dumps({'entries': [entry]}))
            prepare(root, output)
            changed = deepcopy(record); changed['status'] = 'unresolved'
            (root / 'atlas/attributions.json').write_text(json.dumps({
                'schema_version': 'bsm-atlas-attributions-1', 'entries': [changed]}))
            with self.assertRaisesRegex(ValueError, 'Attribution build is stale'):
                prepare(root, output)
