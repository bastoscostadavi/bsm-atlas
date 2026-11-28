import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from bsm_atlas.attribution_research import (PROTOCOL, SCHEMA, arxiv_month, cached_source,
    investigate, load_attributions, prepare, priority_check, validate_date,
    validate_author_names, validated_response, matching_context, method_hash, restore_receipt,
    positive_quote)


class AttributionResearchTests(unittest.TestCase):
    def setUp(self):
        self.oldest = {'paper_id': 'old', 'arxiv': 'hep-ph/0011335v3', 'title': 'Old proposal',
                       'authors': 'A. Author', 'date': '2000-11', 'date_precision': 'month'}
        self.url = 'https://arxiv.org/abs/' + self.oldest['arxiv']

    def response(self, decision='self_proposed'):
        check = priority_check(self.oldest, decision)
        return {'protocol': PROTOCOL, 'status': 'researched' if decision == 'self_proposed' else 'needs_investigation',
            'priority_check': check, 'original_proposal': {
                'claim': 'original_proposal', 'authors': ['A. Author'], 'title': self.oldest['title'],
                'date': '2000-11', 'date_precision': 'month', 'url': self.url,
                'evidence': [{'url': self.url, 'locator': 'main.tex L000001', 'quote': 'we propose'}]
            } if decision == 'self_proposed' else None, 'evidence': [], 'notes': ''}

    def test_oldest_arxiv_is_only_a_lead(self):
        source = {'papers': [
            {'id': 'new', 'arxiv': '2401.00001v1', 'title': 'New', 'authors': 'New author'},
            {'id': 'old', 'arxiv': 'hep-ph/0011335v3', 'title': 'Old', 'authors': 'Old author'}],
            'entries': [{'id': 'model', 'name': 'Model', 'specification': {},
                         'references': [{'paper_id': 'new'}, {'paper_id': 'old'}]}]}
        with patch('bsm_atlas.attribution_research.identity', return_value={'fingerprint': 'a' * 64}):
            record = prepare(source)['entries'][0]
        self.assertEqual([p['paper_id'] for p in record['earliest_linked_papers']], ['old'])
        self.assertEqual(record['earliest_linked_papers'][0]['date'], '2000-11')
        self.assertEqual(record['status'], 'pending')
        self.assertEqual(record['protocol'], PROTOCOL)
        self.assertIsNone(record['original_proposal'])

    def test_exact_version_source_does_not_use_other_version(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'corpus/hep-ph/papers/0011/hep-ph_0011335v3/source/main.tex'
            path.parent.mkdir(parents=True)
            path.write_text('Original full source ' * 20)
            self.assertIsNotNone(cached_source('hep-ph/0011335v3', root))
            self.assertIsNone(cached_source('hep-ph/0011335v1', root))

    def test_missing_source_requires_investigation_without_ai_credit(self):
        record = {'entry_id': 'model', 'fingerprint': 'a' * 64,
                  'earliest_linked_papers': [self.oldest]}
        client = Mock()
        with patch('bsm_atlas.attribution_research.cached_source', return_value=None):
            result, receipt = investigate({}, record, client)
        self.assertEqual(result['status'], 'needs_investigation')
        self.assertEqual(result['priority_check']['decision'], 'source_unavailable')
        self.assertIsNone(result['investigator'])
        self.assertFalse(receipt['model_called'])
        client.extract.assert_not_called()

    def test_evidence_must_be_verbatim_and_date_is_oldest_month(self):
        response = self.response()
        self.assertIs(validated_response(response, [(self.url, 'Here we propose a model.')], self.oldest), response)
        response['original_proposal']['evidence'][0]['quote'] = 'Invented quotation'
        with self.assertRaises(ValueError):
            validated_response(response, [(self.url, 'Here we propose a model.')], self.oldest)
        response['original_proposal']['evidence'][0]['quote'] = 'we propose'
        response['original_proposal']['date'] = '2000-12'
        with self.assertRaises(ValueError):
            validated_response(response, [(self.url, 'Here we propose a model.')], self.oldest)

    def test_stale_mathematical_bindings_are_not_attached(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'attributions.json'
            path.write_text(json.dumps({'schema_version': SCHEMA, 'entries': [
                {'entry_id': 'model', 'fingerprint': 'a' * 64, 'status': 'pending', 'original_proposal': None}]}))
            with patch('bsm_atlas.attribution_research.identity', return_value={'fingerprint': 'b' * 64}):
                self.assertEqual(load_attributions(path, {'entries': [{'id': 'model', 'specification': {}}]}), {})

    def test_arxiv_centuries(self):
        self.assertEqual(arxiv_month('hep-ph/9101001v1'), '1991-01')
        self.assertEqual(arxiv_month('2601.00001v1'), '2026-01')

    def test_whitespace_and_unversioned_url_map_to_exact_oldest_source(self):
        response = self.response('uncertain')
        evidence = {'url': self.url[:-2], 'locator': 'L000001-L000002', 'quote': 'original model'}
        response['evidence'] = [evidence]
        validated_response(response, [(self.url, 'An original\n  model appeared.')], self.oldest)
        self.assertEqual(evidence['url'], self.url)
        self.assertEqual(evidence['quote'], 'original\n  model')

    def test_invalid_calendar_date_is_rejected(self):
        for value, precision in [('1980-99', 'month'), ('1980-02-31', 'day'), ('0000', 'year')]:
            with self.assertRaises(ValueError):
                validate_date(value, precision)

    def test_generic_background_does_not_mechanically_veto_positive(self):
        response = self.response()
        text = 'Here we propose an exact new inventory. General background was reviewed in Ref. Background.'
        result = validated_response(response, [(self.url, text)], self.oldest)
        self.assertEqual(result['priority_check']['decision'], 'self_proposed')
        self.assertEqual(result['status'], 'researched')

    def test_individual_names_must_account_for_oldest_metadata(self):
        validate_author_names(['Mario Fernández Navarro', 'Stephen F. King'],
                              'Mario Fernandez Navarro and Stephen F. King')
        with self.assertRaises(ValueError):
            validate_author_names(['Wrong Author'], 'A. Author')
        with self.assertRaises(ValueError):
            validate_author_names(['A. Author'], 'A. Author, B. Author')
        with self.assertRaises(ValueError):
            validate_author_names(['A.', 'Author'], 'A. Author')
        with self.assertRaises(ValueError):
            validate_author_names(['John', 'Smith'], 'John Smith')

    def test_only_one_source_is_accepted_by_validator(self):
        response = self.response()
        with self.assertRaises(ValueError):
            validated_response(response, [(self.url, 'we propose'),
                ('https://arxiv.org/abs/2401.00001v1', 'later paper')], self.oldest)

    def test_response_schema_constants_have_explicit_types(self):
        from bsm_atlas.attribution_research import RESPONSE_SCHEMA
        def check(value):
            if isinstance(value, dict):
                if 'const' in value:
                    self.assertIn('type', value)
                for child in value.values(): check(child)
            elif isinstance(value, list):
                for child in value: check(child)
        check(RESPONSE_SCHEMA)

    def test_trusted_matching_context_contains_full_conventions_and_exact_templates(self):
        from bsm_atlas.attribution_research import ROOT
        context = matching_context()
        self.assertIn((ROOT / 'atlas/FIELD_CONTENT_CONVENTIONS.md').read_text(), context)
        templates = json.loads((ROOT / 'atlas/reference_spectra.json').read_text())
        self.assertIn(json.dumps(templates, ensure_ascii=False, sort_keys=True), context)
        self.assertIn('need\nnot repeat every SM fermion', context)
        self.assertIn('conjugate LH Weyl', context)
        self.assertIn('atlas completion is not a source-stated proposal', context)
        from hashlib import sha256
        from bsm_atlas.attribution_research import PROMPT
        self.assertEqual(method_hash(), sha256((PROMPT + '\n' + context).encode()).hexdigest())

    def test_model_prompt_carries_matching_guidance_and_oldest_completion_flags(self):
        entry = {'id': 'model', 'name': 'Model', 'specification': {}, 'references': [
            {'paper_id': 'old', 'locators': ['Section 2'], 'assumed_parts': {'matter': [3]}}]}
        record = {'entry_id': 'model', 'fingerprint': 'a' * 64, 'protocol': PROTOCOL,
                  'method_sha256': method_hash(), 'earliest_linked_papers': [self.oldest]}
        client = Mock()
        client.extract.return_value = (self.response(), {}, '{}')
        with patch('bsm_atlas.attribution_research.cached_source', return_value=('Here we propose a model.', 'main.tex', 'raw_tex_members')):
            result, receipt = investigate(entry, record, client)
        prompt = client.extract.call_args.args[0]
        self.assertIn(matching_context(), prompt)
        self.assertIn('assumed_parts', prompt)
        self.assertIn('Section 2', prompt)
        self.assertEqual(result['method_sha256'], method_hash())
        self.assertEqual(receipt['method_sha256'], method_hash())

    def test_receipt_from_different_matching_method_cannot_restore_credit(self):
        record = {'entry_id': 'model', 'fingerprint': 'a' * 64, 'protocol': PROTOCOL,
                  'method_sha256': method_hash(), 'status': 'pending', 'original_proposal': None,
                  'earliest_linked_papers': [self.oldest], 'priority_check': priority_check(self.oldest)}
        completed = {**record, **self.response()}
        receipt = {'protocol': PROTOCOL, 'method_sha256': method_hash(), 'state': 'complete', 'record': completed}
        self.assertEqual(restore_receipt(record, receipt)['status'], 'researched')
        receipt['method_sha256'] = '0' * 64
        self.assertEqual(restore_receipt(record, receipt)['status'], 'pending')

    def test_positive_fabricated_suffix_is_removed_without_changing_authorship(self):
        from copy import deepcopy
        source = 'Here we propose a complete new inventory with an inherited\nStandard Model baseline.'
        response = self.response()
        response['original_proposal']['evidence'][0]['quote'] = 'Here we propose a complete new inventory with an inherited Standard Model baseline. INVENTED SUFFIX'
        before = deepcopy(response['original_proposal'])
        validated_response(response, [(self.url, source)], self.oldest)
        after = response['original_proposal']
        self.assertEqual(after['evidence'][0]['quote'], source)
        self.assertLessEqual(len(after['evidence'][0]['quote'].split()), 24)
        self.assertEqual({k: v for k, v in after.items() if k != 'evidence'},
                         {k: v for k, v in before.items() if k != 'evidence'})
        self.assertEqual(response['status'], 'researched')

    def test_positive_fabricated_start_or_short_generic_prefix_cannot_be_salvaged(self):
        source = 'Here we propose a complete new inventory with an inherited Standard Model baseline.'
        with self.assertRaises(ValueError):
            positive_quote('Invented beginning Here we propose a complete new inventory', source)
        with self.assertRaises(ValueError):
            positive_quote('Here we propose INVENTED REMAINDER', source)

    def test_long_positive_is_clipped_to_exact_twenty_four_word_prefix(self):
        source = ' '.join(['word' + str(index) for index in range(35)])
        excerpt = positive_quote(source, source)
        self.assertEqual(excerpt, ' '.join(source.split()[:24]))


if __name__ == '__main__':
    unittest.main()
