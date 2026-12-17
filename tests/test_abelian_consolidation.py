"""A change of charge coordinates preserves paper-specific evidence."""
from copy import deepcopy
import unittest

from bsm_atlas.consolidate_abelian import remap_store


class AbelianConsolidationTests(unittest.TestCase):
    def test_literature_keeps_text_coverage_and_history(self):
        mapping = {'former': 'survivor', 'fp-before': 'fp-after'}
        original = {'papers': {'p': {
            'models': [
                {'entry_id': 'former', 'problems': [{'evidence': 'former'}], 'mechanisms': [],
                 'annotation_kinds': ['problems']},
                {'entry_id': 'survivor', 'problems': [], 'mechanisms': [{'evidence': 'fp-before'}]}],
            'model_fingerprints': {'former': 'fp-before', 'survivor': 'fp-after'},
            'detached_models': [{'fingerprint': 'unrelated', 'model': {'entry_id': 'former'}}]}}}
        before = deepcopy(original)
        merged = remap_store('literature_links.json', original, mapping)['papers']['p']
        self.assertEqual(before, original)
        self.assertEqual(merged['models'], [{'entry_id': 'survivor',
            'problems': [{'evidence': 'former'}], 'mechanisms': [{'evidence': 'fp-before'}],
            'annotation_kinds': ['mechanisms', 'problems']}])
        self.assertEqual(merged['model_fingerprints'], {'survivor': 'fp-after'})
        self.assertEqual(merged['detached_models'], original['papers']['p']['detached_models'])

    def test_live_reviews_keep_source_adjudication_and_historical_receipts(self):
        mapping = {'former': 'survivor', 'fp-before': 'fp-after'}
        original = {'papers': {'p': {
            'entries': [{'entry_id': 'former', 'fingerprint': 'fp-before', 'checked': True}],
            'baseline': {'fingerprints': ['fp-before', 'fp-after']},
            'terra': {'fingerprints': ['fp-before']},
            'source_adjudication': {'evidence': 'former'},
            'prior_publication_support': [{'terra': {'fingerprints': ['fp-before']},
                                            'source_record_sha256': 'fp-before'}]}}}
        before = deepcopy(original)
        merged = remap_store('extraction_reviews.json', original, mapping)['papers']['p']
        self.assertEqual(before, original)
        self.assertEqual(merged['baseline'], merged['terra'])
        self.assertEqual(merged['entries'], [{'entry_id': 'survivor',
                                               'fingerprint': 'fp-after', 'checked': True}])
        self.assertEqual(merged['source_adjudication'], {'evidence': 'former'})
        self.assertEqual(merged['prior_publication_support'], [
            {'terra': {'fingerprints': ['fp-after']}, 'source_record_sha256': 'fp-before'}])


if __name__ == '__main__':
    unittest.main()
