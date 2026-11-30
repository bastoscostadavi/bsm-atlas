import json
from pathlib import Path
import tempfile
import unittest

from bsm_atlas.attribution_exports import cached_data


class AttributionExportCacheTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.source = self.root / 'source.json'
        self.export = self.root / 'website'; self.export.mkdir()
        self.attributions = self.root / 'attributions.json'
        self.entry = {'id': 'one', 'name': 'One', 'specification': {'matter': []},
                      'references': [{'paper_id': 'p'}]}
        self.paper = {'id': 'p', 'arxiv': '2401.00001v1', 'title': 'Paper', 'authors': 'Author'}
        raw = json.dumps({'schema_version': 'bsm-atlas-1', 'entries': [self.entry], 'papers': [self.paper]})
        self.source.write_text(raw); (self.export / 'catalogue.json').write_text(raw)
        self.data = {'schema_version': 'bsm-atlas-export-1', 'version': 'gauge-matter-19',
            'entries': [{**self.entry, 'identity': {'fingerprint': 'a' * 64},
                         'properties': {'fingerprint': 'a' * 64, 'calculation': 'unchanged'},
                         'attribution': {'stale': True}}],
            'papers': [{**self.paper, 'entryIds': ['one']}], 'authors': [], 'entry_authors': []}
        self.save()

    def save(self):
        (self.export / 'field-catalogue.json').write_text(json.dumps(self.data))

    def read(self):
        return cached_data(self.source, self.export)

    def test_replaces_only_provenance_and_preserves_physics(self):
        result = self.read()
        self.assertNotIn('attribution', result['entries'][0])
        self.assertEqual(result['entries'][0]['properties'], self.data['entries'][0]['properties'])
        self.assertEqual(result['entries'][0]['specification'], self.entry['specification'])
        self.assertEqual([a['name'] for a in result['authors']], ['Author'])
        self.assertEqual(set(result['entry_authors'][0]), {'entry_id','author_id'})
        self.assertEqual(set(result['authors'][0]), {'id','name','orcid'})
        self.assertEqual(result['schema_version'],'bsm-atlas-export-2')

    def test_source_change_requires_full_rebuild(self):
        self.source.write_text(self.source.read_text() + '\n')
        self.assertIsNone(self.read())

    def test_partial_export_cannot_pass_only_raw_file_check(self):
        self.data['entries'][0]['specification'] = {'matter': [1]}; self.save()
        self.assertIsNone(self.read())

    def test_stale_properties_require_full_rebuild(self):
        self.data['entries'][0]['properties']['fingerprint'] = 'b' * 64; self.save()
        self.assertIsNone(self.read())

    def test_removed_history_cannot_survive_cached_export(self):
        self.data['entries'][0]['contributions'] = []; self.save()
        self.assertIsNone(self.read())

    def test_paper_metadata_change_requires_full_rebuild(self):
        self.data['papers'][0]['authors'] = 'Other author'; self.save()
        self.assertIsNone(self.read())


if __name__ == '__main__':
    unittest.main()
