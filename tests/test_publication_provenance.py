import copy
import json
from pathlib import Path
import tempfile
import unittest

from bsm_atlas.attribution_review import MODEL, PROTOCOL, digest, load_reviews
from bsm_atlas.attribution_research import load_attributions
from bsm_atlas.authorship import attach_review
from bsm_atlas.publication_provenance import public_attribution_sources, public_inventory_reviews


class PublicationProvenanceTests(unittest.TestCase):
    def setUp(self):
        fingerprint = 'a' * 64
        evidence = {'source_id': 'paper', 'locator': 'Section 2 /tmp/local.txt',
                    'quote': 'A scientific quote /Users/davicosta is preserved.'}
        proposal = {'source_id': 'paper', 'authors': ['A Author'], 'title': 'Title',
                    'date': '2000', 'date_precision': 'year', 'url': 'https://example.org/paper',
                    'evidence': [evidence]}
        self.luna = {'schema_version': 'bsm-atlas-attributions-1', 'entries': [{
            'entry_id': 'e', 'fingerprint': fingerprint, 'status': 'unresolved',
            'notes': 'Checked /Users/davicosta/private/file.txt',
            'provenance': [{'path': '/tmp/paper', 'kind': 'source'}]}]}
        sources = [{'source_id': 'paper', 'url': proposal['url'], 'complete': True,
                    'text_sha256': 'b' * 64, 'path': '/private/tmp/paper',
                    'corpus_meta': {'pdf_path': '/home/name/paper'},
                    'metadata': {'metadata_verified': True, 'authors': 'A Author', 'title': 'Title',
                                 'date': '2000', 'date_precision': 'year', 'included_files': ['main.tex']}}]
        base = {'entry_id': 'e', 'fingerprint': fingerprint, 'luna_sha256': digest(self.luna['entries'][0]),
                'source_sha256': digest(sources), 'initial_source_sha256': 'c' * 64,
                'method_sha256': 'd' * 64, 'model': MODEL, 'protocol': PROTOCOL,
                'sources': sources, 'evidence': [evidence], 'decision': 'corrected', 'proposals': [proposal],
                'notes': 'Read /private/tmp/test', 'findings': ['private-debug'],
                'followups': [{'followup': {'citation': '[1]', 'quote': 'Citation evidence.',
                                             'cache_path': '/home/name/cache'}, 'reason': 'missing /tmp/source'}]}
        previous = copy.deepcopy(base)
        previous.update(decision='needs_evidence', proposals=[], validation_issues=['private-debug'])
        base['history'] = [previous]
        self.reviews = {'schema_version': 'bsm-atlas-attribution-reviews-1', 'entries': [base]}

    def test_sanitizes_and_rebinds_without_mutating_original(self):
        before = copy.deepcopy((self.luna, self.reviews))
        luna, reviews = public_attribution_sources(self.luna, self.reviews)
        self.assertEqual((self.luna, self.reviews), before)
        record = reviews['entries'][0]
        self.assertEqual(record['luna_sha256'], digest(luna['entries'][0]))
        self.assertEqual(record['audit_luna_sha256'], self.reviews['entries'][0]['luna_sha256'])
        self.assertEqual(record['source_sha256'], digest(record['sources']))
        self.assertEqual(record['audit_source_sha256'], self.reviews['entries'][0]['source_sha256'])
        self.assertEqual(record['history'][0]['source_sha256'], digest(record['history'][0]['sources']))
        self.assertEqual(record['history'][0]['luna_sha256'], digest(luna['entries'][0]))
        self.assertEqual(record['evidence'][0]['quote'], self.reviews['entries'][0]['evidence'][0]['quote'])
        self.assertEqual(record['sources'][0]['metadata']['included_files'], ['main.tex'])
        sanitized = copy.deepcopy(reviews)
        # Quotes are intentionally verbatim, even where they happen to mention a path.
        for item in [sanitized['entries'][0], sanitized['entries'][0]['history'][0]]:
            item['evidence'][0]['quote'] = ''
            for proposal in item['proposals']:
                proposal['evidence'][0]['quote'] = ''
        text = json.dumps([luna, sanitized])
        for private in ('/Users/davicosta', '/private/tmp', '/tmp/', '/home/', 'pdf_path',
                        'corpus_meta', 'cache_path', 'validation_issues', 'findings', 'private-debug'):
            self.assertNotIn(private, text)
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory)
            (p / 'luna.json').write_text(json.dumps(luna))
            (p / 'review.json').write_text(json.dumps(reviews))
            self.assertEqual(load_attributions(p / 'luna.json')['e'], luna['entries'][0])
            self.assertEqual(load_reviews(p / 'review.json')['e'], record)

    def test_inventory_export_preserves_decisions_without_native_artifacts(self):
        original = {'schema_version': 'luna-terra-entry-review-1', 'papers': {'p': {
            'state': 'disagreement', 'checked': False, 'applied': True,
            'terra': {'fingerprints': ['a' * 64]}, 'job': '/tmp/native-job',
            'previous_jobs': ['/tmp/previous'], 'prior_publication_support': [
                {'kind': 'terra', 'source_job': '/tmp/prior', 'source_record_sha256': 'b' * 64}],
            'source_adjudication': {'evidence': [{'text': 'Copied paper passage',
                'start_line': 10, 'end_line': 20, 'source_sha256': 'c' * 64,
                'image_path': '/tmp/image.png'}]}}}}
        before = copy.deepcopy(original)
        public = public_inventory_reviews(original)
        self.assertEqual(original, before)
        self.assertEqual(public_inventory_reviews(public), public)
        record = public['papers']['p']
        self.assertEqual((record['state'], record['checked'], record['applied']), ('disagreement', False, True))
        self.assertEqual(record['terra'], original['papers']['p']['terra'])
        self.assertEqual(record['source_adjudication']['evidence'],
                         [{'start_line': 10, 'end_line': 20, 'source_sha256': 'c' * 64}])
        self.assertTrue(public['publication_only'])
        for value in ('Copied paper passage', 'source_job', 'previous_jobs', 'image_path', '/tmp/'):
            self.assertNotIn(value, json.dumps(public))

    def test_stale_review_does_not_gain_credit(self):
        self.reviews['entries'][0]['luna_sha256'] = 'e' * 64
        luna, reviews = public_attribution_sources(self.luna, self.reviews)
        entry = {'id': 'e', 'identity': {'fingerprint': 'a' * 64}, 'attribution': luna['entries'][0]}
        attach_review(entry, {'e': reviews['entries'][0]})
        self.assertNotIn('attribution_review', entry)
        self.assertEqual(public_attribution_sources(self.luna, None)[1], None)


if __name__ == '__main__':
    unittest.main()
