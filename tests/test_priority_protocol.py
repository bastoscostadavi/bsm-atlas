"""Independent checks for the oldest-linked-paper priority investigation."""
from copy import deepcopy
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from bsm_atlas import attribution_research as research
from bsm_atlas.catalogue import identity
from tests.test_contributions import fixture


class OldestPaperPriorityTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        _, self.entry = fixture()
        self.source = {'papers': [
            {'id': 'later', 'arxiv': '2401.00001v1', 'title': 'Later analysis', 'authors': 'Later Author'},
            {'id': 'oldest', 'arxiv': 'hep-ph/0011335v3', 'title': 'Oldest proposal', 'authors': 'A. Author'}],
            'entries': [self.entry]}
        self.entry['references'] = [{'paper_id': 'later'}, {'paper_id': 'oldest'}]
        self.record = self.prepare()
        self.oldest = self.record['earliest_linked_papers'][0]
        self.url = 'https://arxiv.org/abs/' + self.oldest['arxiv']
        self.quote = 'We propose this exact gauge and matter inventory.'
        self.earlier_quote = 'The model was first proposed in Ref. Origin.'
        self.text = self.quote + '\n' + self.earlier_quote + '\nOrigin. Earlier Author, Earlier model (1980), doi:10.1234/origin.\n'

    def prepare(self, previous=None):
        with patch.object(research, 'ROOT', self.root):
            return research.prepare(self.source, previous)['entries'][0]

    def positive(self):
        return {'protocol': research.PROTOCOL, 'status': 'researched',
            'priority_check': {'decision': 'self_proposed', 'checked_paper_id': self.oldest['paper_id'],
                'checked_arxiv': self.oldest['arxiv'], 'earlier_proposals': []},
            'original_proposal': {'claim': 'original_proposal', 'authors': ['A. Author'],
                'title': self.oldest['title'], 'date': self.oldest['date'], 'date_precision': 'month',
                'url': self.url, 'evidence': [{'url': self.url, 'locator': 'main.tex L000001', 'quote': self.quote}]},
            'evidence': [], 'notes': 'The supplied oldest paper introduces this exact inventory.'}

    def earlier_citation(self):
        return {'citation': 'Origin', 'authors': 'Earlier Author', 'title': 'Earlier model',
                'date': '1980', 'url': 'https://doi.org/10.1234/origin',
                'locator': 'main.tex L000002 and bibliography Origin', 'quote': self.earlier_quote}

    def test_prepare_keeps_only_oldest_and_preserves_mathematical_identity(self):
        before = deepcopy(self.source)
        expected = identity(self.entry['specification'])['fingerprint']
        record = self.prepare()
        self.assertEqual(record['protocol'], research.PROTOCOL)
        self.assertEqual([p['paper_id'] for p in record['earliest_linked_papers']], ['oldest'])
        self.assertEqual(record['fingerprint'], expected)
        self.assertEqual(self.source, before)
        self.assertIsNone(record['original_proposal'])

    def test_investigate_reads_only_oldest_even_with_legacy_extra_leads(self):
        record = deepcopy(self.record)
        record['earliest_linked_papers'].append({**self.source['papers'][0], 'paper_id': 'later',
            'date': '2024-01', 'date_precision': 'month'})
        before = deepcopy(self.entry)
        client = Mock()
        client.extract.return_value = (self.positive(), {'total_tokens': 1}, '{}')
        with patch.object(research, 'cached_source', return_value=(self.text, 'main.tex', 'raw_tex_members')) as read:
            result, receipt = research.investigate(self.entry, record, client, root=self.root)
        read.assert_called_once_with(self.oldest['arxiv'], self.root)
        prompt = client.extract.call_args.args[0]
        self.assertIn(self.url, prompt)
        self.assertNotIn('2401.00001v1', prompt)
        self.assertEqual(result['status'], 'researched')
        self.assertTrue(receipt['model_called'])
        self.assertEqual(len(receipt['sources']), 1)
        self.assertEqual(self.entry, before)
        self.assertEqual(result['fingerprint'], identity(before['specification'])['fingerprint'])

    def test_unavailable_oldest_does_not_fall_through_to_available_second(self):
        record = deepcopy(self.record)
        record['earliest_linked_papers'].append({**self.source['papers'][0], 'paper_id': 'later',
            'date': '2024-01', 'date_precision': 'month'})
        client = Mock()

        def source(arxiv, root):
            return None if arxiv == self.oldest['arxiv'] else ('A readable later source', 'later.tex', 'cached_full_text')

        with patch.object(research, 'cached_source', side_effect=source) as read:
            result, receipt = research.investigate(self.entry, record, client, root=self.root)
        read.assert_called_once_with(self.oldest['arxiv'], self.root)
        client.extract.assert_not_called()
        self.assertEqual(result['status'], 'needs_investigation')
        self.assertEqual(result['priority_check']['decision'], 'source_unavailable')
        self.assertIsNone(result['original_proposal'])
        self.assertIsNone(result['investigator'])
        self.assertFalse(receipt['model_called'])

    def test_earlier_origin_prevents_any_author_credit(self):
        for decision in ['cites_earlier', 'self_proposed']:
            response = self.positive()
            response['priority_check'].update(decision=decision, earlier_proposals=[self.earlier_citation()])
            with self.subTest(decision=decision):
                result = research.validated_response(response, [(self.url, self.text)], oldest=self.oldest)
                self.assertEqual(result['status'], 'needs_investigation')
                self.assertEqual(result['priority_check']['decision'], 'cites_earlier')
                self.assertIsNone(result['original_proposal'])
                self.assertEqual(len(result['priority_check']['earlier_proposals']), 1)

    def test_checked_paper_id_and_version_are_bound_to_supplied_oldest(self):
        for key, value in [('checked_paper_id', 'later'), ('checked_arxiv', '2401.00001v1')]:
            response = self.positive()
            response['priority_check'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                research.validated_response(response, [(self.url, self.text)], oldest=self.oldest)

    def test_positive_identity_and_date_cannot_come_from_a_different_paper(self):
        for key, value in [('url', 'https://arxiv.org/abs/2401.00001v1'),
                           ('title', 'Later analysis'), ('date', '2024-01'), ('authors', ['Wrong Author'])]:
            response = self.positive()
            response['original_proposal'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                research.validated_response(response, [(self.url, self.text)], oldest=self.oldest)

    def test_obsolete_results_and_completed_receipts_are_requeued(self):
        previous = {**deepcopy(self.record), **self.positive(),
                    'protocol': 'broad-origin-protocol', 'investigated_at': '2026-11-27T00:00:00Z'}
        fresh = self.prepare({self.entry['id']: previous})
        self.assertEqual(fresh['status'], 'pending')
        self.assertIsNone(fresh['original_proposal'])
        receipt = {'protocol': 'broad-origin-protocol', 'state': 'complete', 'record': previous}
        restored = research.restore_receipt(fresh, receipt)
        self.assertEqual(restored['status'], 'pending')
        self.assertIsNone(restored['original_proposal'])
        # A receipt wrapper claiming the new protocol cannot smuggle an old result.
        receipt['protocol'] = research.PROTOCOL
        restored = research.restore_receipt(fresh, receipt)
        self.assertEqual(restored['status'], 'pending')

    def test_current_receipts_remain_bound_to_oldest_source_and_inventory(self):
        completed = {**deepcopy(self.record), **self.positive()}
        for field, value in [('fingerprint', 'f' * 64), ('checked_arxiv', '2401.00001v1')]:
            altered = deepcopy(completed)
            if field == 'fingerprint': altered[field] = value
            else: altered['priority_check'][field] = value
            receipt = {'protocol': research.PROTOCOL, 'state': 'complete', 'record': altered}
            with self.subTest(field=field):
                restored = research.restore_receipt(self.record, receipt)
                self.assertEqual(restored['status'], 'pending')
                self.assertIsNone(restored['original_proposal'])


if __name__ == '__main__':
    unittest.main()
