"""Current Sol decisions govern the exact paper and accepted inventory."""
from copy import deepcopy
import json
import unittest

from bsm_atlas.catalogue import ROOT, identity, normalize
from bsm_atlas.entry_review import (VERSION, review_route, scope_inventory_record,
                                  current_no_entry_resolution, record_digest)
from bsm_atlas.publication_filter import publication_support, reviewed_luna_snapshot


class SolFinalAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.paper = {'id': 'paper', 'arxiv': '2401.00001v1',
                      'extractor': {'model': 'gpt-6-luna'}}
        specification = normalize(json.loads((ROOT/'atlas/examples/two-higgs-doublets.json').read_text()))
        self.fingerprint = identity(specification)['fingerprint']
        self.entry = {'id': 'sol-entry', 'specification': specification,
                      'spacetime': {'algebra': 'Poincaré'}, 'references': [{
                          'paper_id': self.paper['id'], 'inventory_witness': {
                              'fingerprint': self.fingerprint, 'model': 'gpt-6.1-terra',
                          },
                      }]}
        self.record = {
            'paper': self.paper, 'model': 'gpt-6.1-terra', 'state': 'disagreement',
            'applied': True, 'inventory_agrees': False, 'baseline': {'fingerprints': [self.fingerprint]},
            'terra': {'fingerprints': [self.fingerprint]},
            'entries': [{'entry_id': 'terra-entry', 'fingerprint': self.fingerprint, 'checked': True}],
            'quality': {'automatic_flags': [], 'needs_followup': False},
        }
        self.decision = {
            'arxiv': self.paper['arxiv'], 'model': 'gpt-6.2-sol', 'state': 'definitive',
            'outcome': 'entries', 'receipt_sha256': 'a' * 64, 'fingerprints': [self.fingerprint],
            'entries': [{'entry_id': self.entry['id'], 'fingerprint': self.fingerprint,
                         'spacetime': self.entry['spacetime'], 'checked': True}],
        }
        self.record['sol'] = self.decision

    def publish(self, *entries):
        data = {'schema_version': 'bsm-atlas-1', 'papers': [self.paper], 'entries': list(entries)}
        links = {'schema_version': 'atlas-literature-links-1', 'papers': {}}
        registry = {'schema_version': VERSION, 'papers': {self.paper['id']: self.record}}
        return reviewed_luna_snapshot(data, links, registry)

    def test_sol_overrides_terra_exclusion_and_witness_for_exact_inventory(self):
        self.record['source_adjudication'] = {'decision': 'source_conflict'}
        old = {**self.entry, 'id': 'terra-entry', 'spacetime': {'algebra': 'super-Poincaré', 'N': 1}}
        published, _, report = self.publish(old, self.entry)
        self.assertEqual([entry['id'] for entry in published['entries']], [self.entry['id']])
        self.assertEqual(report['retained_sol_reviewed_entries'], 1)
        self.assertEqual(report['retained_terra_reviewed_entries'], 0)

    def test_publication_support_requires_the_decided_id_fingerprint_and_spacetime(self):
        support = publication_support(self.record, self.paper, self.fingerprint, self.entry)
        self.assertEqual(support['entry_id'], self.entry['id'])
        self.assertEqual(support['spacetime'], {'algebra': 'Poincaré'})
        self.assertEqual(support['receipt_sha256'], self.decision['receipt_sha256'])
        self.assertIsNone(publication_support(self.record, self.paper, self.fingerprint))
        for entry, fingerprint in (
                ({**self.entry, 'id': 'other-id'}, self.fingerprint),
                ({**self.entry, 'spacetime': {'algebra': 'super-Poincaré', 'N': 1}}, self.fingerprint),
                ({**self.entry, 'spacetime': {}}, self.fingerprint),
                (self.entry, 'other-fingerprint')):
            self.assertIsNone(publication_support(self.record, self.paper, fingerprint, entry))
        self.decision['entries'][0]['checked'] = False
        self.assertIsNone(publication_support(self.record, self.paper, self.fingerprint, self.entry))

    def test_supercharges_must_match_the_explicit_assignment(self):
        self.decision['entries'][0]['spacetime'] = {'algebra': 'super-Poincaré', 'N': 1}
        for n in (1, 2, True):
            with self.subTest(n=n):
                entry = {**self.entry, 'spacetime': {'algebra': 'super-Poincaré', 'N': n, 'multiplets': []}}
                support = publication_support(self.record, self.paper, self.fingerprint, entry)
                self.assertEqual(support is not None, type(n) is int and n == 1)

    def test_skip_and_unresolved_suppress_old_terra_support(self):
        for state, outcome, checked, exclusion in (
                ('definitive', 'skip', True, 'sol_skip'),
                ('unresolved', 'retry', False, 'sol_unresolved')):
            with self.subTest(state=state):
                record = deepcopy(self.record)
                record['sol'].update(state=state, outcome=outcome, entries=[], fingerprints=[])
                self.record = scope_inventory_record(record)
                self.assertIs(self.record['checked'], checked)
                self.assertEqual(self.record['entries'], [])
                self.assertFalse(review_route(self.record)['needs_sol'])
                data, _, report = self.publish(self.entry)
                self.assertEqual(data['entries'], [])
                self.assertEqual(report['source_excluded_papers'][0]['decision'], exclusion)

    def test_stale_or_other_model_decisions_keep_terra_routes_and_support(self):
        original = deepcopy(self.record)
        for change in ({'arxiv': '2401.00001v2'}, {'model': 'gpt-6.1-sol'}):
            with self.subTest(change=change):
                self.record = deepcopy(original)
                self.record['sol'].update(change, state='unresolved', outcome='retry')
                self.assertTrue(review_route(self.record)['needs_sol'])
                self.assertEqual(publication_support(self.record, self.paper, self.fingerprint)['kind'], 'terra')
                self.record['terra']['fingerprints'] = []
                data, _, report = self.publish(self.entry)
                self.assertEqual([e['id'] for e in data['entries']], [self.entry['id']])
                self.assertEqual(report['retained_terra_reviewed_entries'], 1)

    def test_checked_inventory_uses_sol_and_recovers_historical_terra_when_stale(self):
        scope_inventory_record(self.record)
        self.assertTrue(self.record['checked'])
        self.assertEqual(self.record['entries'], self.decision['entries'])
        self.assertEqual(self.record['terra_entries'][0]['entry_id'], 'terra-entry')
        after = deepcopy(self.record)
        self.assertEqual(scope_inventory_record(self.record), after)
        self.decision['arxiv'] = '2401.00001v2'
        scope_inventory_record(self.record)
        self.assertFalse(self.record['checked'])
        self.assertEqual(self.record['entries'][0]['entry_id'], 'terra-entry')
        self.assertTrue(self.record['entries'][0]['checked'])
        self.assertTrue(self.record['needs_sol'])

    def close_underspecified_paper(self):
        self.decision.update(state='unresolved', outcome='retry', entries=[], fingerprints=[])
        self.record['inventory_resolution'] = {
            'schema_version': 'paper-no-inventory-resolution-1',
            'authority': 'user', 'state': 'resolved', 'outcome': 'no_entry',
            'basis': 'sol_source_underspecified', 'arxiv': self.paper['arxiv'],
            'sol_receipt_sha256': self.decision['receipt_sha256'],
            'sol_decision_sha256': record_digest(self.decision),
        }

    def test_user_closure_keeps_sol_evidence_and_paper_but_no_inventory_support(self):
        self.close_underspecified_paper()
        original_sol = deepcopy(self.decision)
        scope_inventory_record(self.record)
        self.assertEqual(self.record['sol'], original_sol)
        self.assertTrue(self.record['checked'])
        self.assertEqual(self.record['resolution_status'], 'resolved_without_entry')
        self.assertEqual(self.record['entries'], [])
        self.assertIsNone(self.record['next_pass'])
        published, _, report = self.publish(self.entry)
        self.assertEqual(published['entries'], [])
        self.assertEqual(published['papers'], [self.paper])
        self.assertEqual(report['source_excluded_papers'][0]['decision'], 'resolved_without_entry')

    def test_user_closure_does_not_follow_changed_evidence_or_paper_version(self):
        self.close_underspecified_paper()
        self.assertIsNotNone(current_no_entry_resolution(self.record))
        self.assertIsNone(current_no_entry_resolution(self.record, {**self.paper, 'arxiv': '2401.00001v2'}))
        self.decision['reason'] = 'A different subsequent source finding'
        scope_inventory_record(self.record)
        self.assertIsNone(current_no_entry_resolution(self.record))
        self.assertFalse(self.record['checked'])
        self.assertNotIn('resolution_status', self.record)

    def test_retry_authorization_cannot_overwrite_a_current_user_closure(self):
        from bsm_atlas.sol_review import _check_retry
        self.close_underspecified_paper()
        with self.assertRaisesRegex(ValueError, 'user-resolved no-entry'):
            _check_retry({'paper': self.paper}, self.record, {}, None)


if __name__ == '__main__':
    unittest.main()
