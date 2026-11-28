"""Speculative proposals preserve authors and survive partial acceptance writes."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bsm_atlas import proposals
from bsm_atlas.catalogue import load, write_json
from bsm_atlas.harvest import contribution_context, reconcile_entry
from tests.test_contributions import fixture, HUMAN, AI, AT


class ProposalTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = Path(self.directory.name) / 'proposals.json'
        self.source = Path(self.directory.name) / 'catalogue.json'
        source, self.candidate = fixture()
        write_json(self.source, source)

    def propose(self, **kwargs):
        return proposals.propose(self.candidate, AI, path=self.store, at=AT,
                                 proposal_id='proposal-1', **kwargs)

    def accept(self, **kwargs):
        return proposals.accept('proposal-1', HUMAN, path=self.store, source=self.source, **kwargs)

    def test_paperless_proposal_stays_outside_catalogue(self):
        self.candidate.pop('references')
        item = self.propose()
        self.assertEqual(item['status'], 'proposed')
        self.assertEqual(item['contributions'][0]['actor'], AI)
        self.assertEqual(load(self.source)['entries'], [])
        with self.assertRaisesRegex(ValueError, 'supporting references'):
            self.accept()
        with self.assertRaisesRegex(ValueError, 'Unknown or repeated paper reference'):
            self.accept(references=[{'paper_id': 'missing'}])
        self.assertEqual(proposals.read_store(self.store)['proposals'][0]['status'], 'proposed')
        self.assertEqual(load(self.source)['entries'], [])

    def test_replay_proposal_retains_original_date_and_actor(self):
        original = self.propose()
        replay = proposals.propose(self.candidate, AI, path=self.store,
                                   at='2026-11-28T00:00:00Z', proposal_id='proposal-1')
        self.assertEqual(original, replay)
        with self.assertRaisesRegex(ValueError, 'Conflicting proposal ID'):
            proposals.propose(self.candidate, HUMAN, path=self.store, proposal_id='proposal-1')

    def test_accept_records_reviewer_without_replacing_proposer(self):
        self.propose()
        accepted = self.accept(at=AT)
        stored = load(self.source)['entries'][0]
        self.assertEqual(accepted['entry_id'], self.candidate['id'])
        self.assertEqual(accepted['contributions'], stored['contributions'])
        self.assertEqual([(e['action'], e['actor']) for e in stored['contributions']],
                         [('proposed', AI), ('reviewed', HUMAN), ('added', HUMAN)])
        self.assertEqual(self.accept(at='2026-11-28T00:00:00Z'), accepted)

    def test_accept_canonical_duplicate_creates_no_false_added_event(self):
        self.propose()
        source = load(self.source)
        source['entries'].append(deepcopy(self.candidate))
        source['entries'][0]['id'] = 'existing-entry'
        write_json(self.source, source)
        accepted = self.accept(at=AT)
        self.assertEqual(accepted['entry_id'], 'existing-entry')
        self.assertEqual([e['action'] for e in load(self.source)['entries'][0]['contributions']],
                         ['proposed', 'reviewed'])

    def test_failed_queue_write_retries_without_rewriting_history(self):
        self.propose()
        original_writer = proposals.write_json

        def fail_queue(path, data):
            if Path(path) == self.store:
                raise OSError('simulated queue write failure')
            original_writer(path, data)

        with patch.object(proposals, 'write_json', side_effect=fail_queue):
            with self.assertRaisesRegex(OSError, 'simulated'):
                self.accept(at=AT)
        committed = load(self.source)
        self.assertEqual(len(committed['entries']), 1)
        self.assertEqual(proposals.read_store(self.store)['proposals'][0]['status'], 'proposed')
        recovered = self.accept(at='2026-11-28T00:00:00Z')
        self.assertEqual(load(self.source), committed)
        self.assertEqual(recovered['contributions'], committed['entries'][0]['contributions'])
        self.assertEqual(recovered['status'], 'accepted')

    def test_harvest_context_is_measured_and_replay_stable(self):
        source = load(self.source)
        paper = source['papers'][0]
        extractor = {'provider': 'openai', 'model': 'test-model', 'reasoning': 'medium'}
        context = contribution_context(paper, self.candidate, extractor)
        first, _ = reconcile_entry(source, self.candidate, timestamp=AT, **context)
        again, _ = reconcile_entry(first, self.candidate,
                                   timestamp='2026-11-28T00:00:00Z', **context)
        self.assertEqual(first, again)
        self.assertEqual(context['contributor']['kind'], 'ai')
        self.assertNotEqual(context['contributor']['name'], paper['authors'])
        self.assertEqual(contribution_context(paper, self.candidate, None), {})


if __name__ == '__main__':
    unittest.main()
