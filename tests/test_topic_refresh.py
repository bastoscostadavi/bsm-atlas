"""Topic-only publication preserves the immutable scientific catalogue."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from bsm_atlas.web_bundle import Bundle
from bsm_atlas.topics import DICTIONARY
from scripts.refresh_published_topics import refresh


class RefreshTests(unittest.TestCase):
    def fixture(self, root):
        site = root/'site'; site.mkdir()
        (root/'atlas').mkdir(); (root/'website').mkdir()
        shutil.copyfile(DICTIONARY, root/'atlas/topic-keywords.json')
        paper = {'id': 'p', 'arxiv': '2401.00001v1', 'title': 'Dark matter'}
        entry = {'id': 'model', 'references': [{'paper_id': 'p'}],
                 'specification': {'schema_version': 'field-content-2', 'inventory_complete': True,
                                   'gauge_factors': [], 'matter': []},
                 'spacetime': {'algebra': 'Poincaré'}}
        source = {'papers': [paper], 'entries': [entry]}
        raw = json.dumps(source).encode(); path = root/'source.json'; path.write_bytes(raw)
        fingerprint = sha256(raw).hexdigest()
        snapshot = root/'snapshot.json'
        snapshot.write_text(json.dumps({'sources': {'catalogue.json': {'sha256': fingerprint}}}))
        metadata = {'papers': {'p': {**paper, 'abstract': 'Thermal freeze-out sets the abundance.'}}}
        (root/'atlas/topic-metadata.json.gz').write_bytes(gzip.compress(json.dumps(metadata).encode()))
        bundle = Bundle()
        science = bundle.blob({'model': {'specification': 'checked', 'properties': 'checked'}})
        legacy = bundle.blob({'model': {'old_interpretation': 'implements'}})
        manifest = {'schema_version': 'atlas-static-1', 'sourceSha256': fingerprint,
            'catalogue': bundle.blob({'entries': [{'id': 'model'}]}),
            'annotations': {'problems': legacy, 'mechanisms': legacy},
            'records': {'entries': bundle.blob({'': science}), 'evidence_problems': bundle.blob({'': legacy})}}
        name = bundle.blob(manifest)
        for relative, value in bundle.files.items():
            destination = site/relative; destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(value)
        (site/'atlas-bootstrap.js').write_text('window.ATLAS_MANIFEST_URL = '+json.dumps(name)+';\n')
        (site/'index.html').write_text(''.join('<script src="'+script+'"></script>' for script in
            ('atlas-bootstrap.js', 'problem-explorer.js', 'connection-explorer.js')))
        for script in ('problem-explorer.js', 'connection-explorer.js'):
            (root/'website'/script).write_text('// checked runtime\n')
        return site, path, snapshot, manifest, science, legacy

    def test_refresh_changes_topics_only_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            site, source, snapshot, old, science, legacy = self.fixture(root)
            protected = {p: (site/p).read_bytes() for p in (science, old['catalogue'], old['records']['entries'])}
            result = refresh(site, source, snapshot, root=root)
            self.assertEqual(result['sourceSha256'], old['sourceSha256'])
            self.assertEqual(result['catalogue'], old['catalogue'])
            self.assertEqual(result['records']['entries'], old['records']['entries'])
            for path, raw in protected.items():
                self.assertEqual((site/path).read_bytes(), raw)
            self.assertFalse((site/legacy).exists())
            problems = json.loads((site/result['annotations']['problems']).read_bytes())
            mechanisms = json.loads((site/result['annotations']['mechanisms']).read_bytes())
            self.assertIn('dark_matter', problems['links']['model'])
            self.assertIn('thermal_freeze_out', mechanisms['links']['model'])
            for kind, layer in [('problems', problems), ('mechanisms', mechanisms)]:
                for term in layer[kind]:
                    self.assertEqual(set(term), {'id', 'label', 'category_id'})
            for kind, term in [('problems', 'dark_matter'), ('mechanisms', 'thermal_freeze_out')]:
                routes = json.loads((site/result['records']['evidence_'+kind]).read_bytes())
                records = json.loads((site/routes['']).read_bytes())
                self.assertEqual(records['model\n'+term+'\n1']['rows'], [{'paperId': 'p'}])
            before = {p.relative_to(site): p.read_bytes() for p in site.rglob('*') if p.is_file()}
            refresh(site, source, snapshot, root=root)
            self.assertEqual(before, {p.relative_to(site): p.read_bytes() for p in site.rglob('*') if p.is_file()})

    def test_rejects_source_mismatch_without_changing_site(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            site, source, snapshot, *_ = self.fixture(root)
            before = {p.relative_to(site): p.read_bytes() for p in site.rglob('*') if p.is_file()}
            source.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'exact checked published catalogue'):
                refresh(site, source, snapshot, root=root)
            self.assertEqual(before, {p.relative_to(site): p.read_bytes() for p in site.rglob('*') if p.is_file()})


if __name__ == '__main__':
    unittest.main()
