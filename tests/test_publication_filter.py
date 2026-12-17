"""Unverified Luna inventories stay local; completed Terra corrections publish."""
from copy import deepcopy
import json
import unittest

from bsm_atlas.catalogue import ROOT, identity, normalize, validate
from bsm_atlas.publication_filter import reviewed_luna_snapshot


class PublicationFilterTests(unittest.TestCase):
    def test_source_correction_witness_preserves_only_the_matching_association(self):
        self.setUp()
        fp=identity(self.entry['specification'])['fingerprint']
        self.entry['references'][0]['inventory_witness']={'fingerprint':fp,'model':'gpt-6.1-terra'}
        data,_,_=reviewed_luna_snapshot(self.data,self.links,self.registry)
        self.assertEqual(len(data['entries']),1)
        self.registry['papers']['luna']=self.record([],source_adjudication={'decision':'source_conflict'})
        data,_,_=reviewed_luna_snapshot(self.data,self.links,self.registry)
        self.assertEqual(data['entries'],[])

    def setUp(self):
        self.luna = {'id': 'luna', 'arxiv': '2401.00001v1', 'title': 'Paper', 'authors': 'A',
                     'extractor': {'provider': 'openai', 'model': 'gpt-6-luna', 'reasoning': 'medium'}}
        self.other = {**self.luna, 'id': 'other', 'arxiv': '2401.00002v1',
                      'extractor': {'provider': 'openai', 'model': 'gpt-6.1-sol', 'reasoning': 'medium'}}
        spec = normalize(json.loads((ROOT/'atlas/examples/two-higgs-doublets.json').read_text()))
        self.entry = {'id': 'model', 'name': 'Model', 'specification': spec, 'references': [{'paper_id': 'luna'}],
                      'completion_assumed': False}
        self.data = {'schema_version': 'bsm-atlas-1', 'papers': [self.luna, self.other], 'entries': [self.entry]}
        self.links = {'schema_version': 'atlas-literature-links-1', 'papers': {'luna': {
            'arxiv': self.luna['arxiv'], 'extractor': self.luna['extractor'], 'models': [
                {'entry_id': 'model', 'problems': [{'term_id': 'dark_matter', 'rationale': 'Luna claim',
                 'evidence': [], 'reviewReasons': []}], 'mechanisms': []}]}}}
        self.registry = {'schema_version': 'luna-terra-entry-review-1', 'papers': {}}

    def record(self, fingerprints, **changes):
        return {'paper': self.luna, 'model': 'gpt-6.1-terra', 'state': 'agreement', 'applied': True,
                'checked': False, 'terra': {'fingerprints': fingerprints}, **changes}

    def test_unreviewed_and_unresolved_luna_inventories_are_not_published(self):
        for records in ({}, {'luna': self.record([], state='unresolved', applied=False)}):
            registry = {**self.registry, 'papers': records}
            original = deepcopy((self.data, self.links, registry))
            data, links, report = reviewed_luna_snapshot(self.data, self.links, registry)
            self.assertEqual(data['entries'], [])
            self.assertEqual(data['papers'], self.data['papers'])
            self.assertEqual(report['removed_luna_only_entry_ids'], ['model'])
            self.assertEqual(links['papers']['luna']['models'], [])
            self.assertEqual(links['papers']['luna']['detached_models'][0]['model'], self.links['papers']['luna']['models'][0])
            self.assertEqual((self.data, self.links, registry), original)

    def test_completed_terra_agreement_qualifies_without_checked_quality_flag(self):
        fingerprint = identity(self.entry['specification'])['fingerprint']
        self.registry['papers']['luna'] = self.record([fingerprint])
        data, links, report = reviewed_luna_snapshot(self.data, self.links, self.registry)
        self.assertEqual(data, self.data)
        self.assertEqual(links, self.links)
        self.assertEqual(report['retained_terra_reviewed_entries'], 1)
        validate(data)

    def test_conclusive_recovery_publishes_without_claiming_luna_agreement(self):
        fp = identity(self.entry['specification'])['fingerprint']
        record = self.record([fp], state='recovered', inventory_agrees=None,
                             comparison_available=False, needs_sol=False)
        self.registry['papers']['luna'] = record
        data, _, report = reviewed_luna_snapshot(self.data,self.links,self.registry)
        self.assertEqual(data['entries'],[self.entry])
        self.assertFalse(record['checked'])
        self.assertIsNone(record['inventory_agrees'])
        self.assertFalse(record['needs_sol'])
        self.assertEqual(report['retained_terra_reviewed_entries'],1)

    def test_disagreement_publishes_exact_terra_specification_and_preserves_luna_layer(self):
        corrected = deepcopy(self.entry)
        corrected['id'] = 'corrected'
        corrected['specification']['matter'][0]['copies'] += 1
        self.data['entries'].append(corrected)
        fingerprint = identity(corrected['specification'])['fingerprint']
        self.registry['papers']['luna'] = self.record([fingerprint], state='disagreement')
        data, links, report = reviewed_luna_snapshot(self.data, self.links, self.registry)
        self.assertEqual(data['entries'], [corrected])
        self.assertEqual(report['retained_terra_reviewed_entries'], 1)
        self.assertEqual(links['papers']['luna']['extractor']['model'], 'gpt-6-luna')
        self.assertEqual(links['papers']['luna']['detached_models'][0]['model'], self.links['papers']['luna']['models'][0])
        validate(data)

    def test_independent_support_survives_unverified_luna_reference_removal(self):
        self.entry['references'].append({'paper_id': 'other'})
        data, _, report = reviewed_luna_snapshot(self.data, self.links, self.registry)
        self.assertEqual(data['entries'][0]['references'], [{'paper_id': 'other'}])
        self.assertEqual(report['retained_other_supported_entries'], 1)
        validate(data)

    def test_reference_removal_recomputes_the_derived_completion_flag(self):
        from bsm_atlas.completion_provenance import empty,from_specification
        assumed=from_specification(self.entry['specification'],{'coordinates':'specification','gauge_factors':[],'matter':[0],'representations':[]})
        self.entry['references'][0]['assumed_parts']=empty(identity(self.entry['specification'])['fingerprint'])
        self.entry['references'].append({'paper_id':'other','assumed_parts':assumed})
        self.entry['completion_assumed']=False
        validate(self.data)
        data,_,_=reviewed_luna_snapshot(self.data,self.links,self.registry)
        self.assertIs(data['entries'][0]['completion_assumed'],True)
        self.assertEqual(data['entries'][0]['references'][0]['assumed_parts'],assumed)
        validate(data)

    def test_current_terra_provenance_still_requires_matching_review_inventory(self):
        self.luna['extractor'] = {**self.luna['extractor'], 'model': 'gpt-6.1-terra'}
        self.registry['papers']['luna'] = self.record(['different-fingerprint'])
        data, _, _ = reviewed_luna_snapshot(self.data, self.links, self.registry)
        self.assertEqual(data['entries'], [])

    def test_manual_withdrawal_cannot_be_republished_from_an_old_terra_approval(self):
        fingerprint = identity(self.entry['specification'])['fingerprint']
        self.entry['references'].append({'paper_id': 'other'})
        self.links['papers']['other'] = {'arxiv': self.other['arxiv'],
            'extractor': self.other['extractor'], 'models': deepcopy(self.links['papers']['luna']['models'])}
        self.registry['papers']['luna'] = self.record([fingerprint],
            manual_exclusions=[{'fingerprint': fingerprint, 'reason': 'Reduced SM inventory'}])
        original = deepcopy((self.data, self.links, self.registry))
        data, links, report = reviewed_luna_snapshot(self.data, self.links, self.registry)
        self.assertEqual(data['entries'], [])
        self.assertEqual(data['papers'], self.data['papers'])
        self.assertEqual(report['retained_terra_reviewed_entries'], 0)
        self.assertEqual(links['papers']['luna']['models'], [])
        self.assertEqual(links['papers']['luna']['detached_models'][0]['fingerprint'], fingerprint)
        self.assertEqual(links['papers']['other']['extractor'], self.other['extractor'])
        self.assertEqual(links['papers']['other']['models'], [])
        self.assertEqual(links['papers']['other']['detached_models'][0]['fingerprint'], fingerprint)
        self.assertEqual((self.data, self.links, self.registry), original)

    def test_a_different_paper_version_is_not_certified(self):
        fingerprint = identity(self.entry['specification'])['fingerprint']
        self.registry['papers']['luna'] = self.record([fingerprint], paper={**self.luna, 'arxiv': '2401.00001v2'})
        data, _, _ = reviewed_luna_snapshot(self.data, self.links, self.registry)
        self.assertEqual(data['entries'], [])

    def test_preserved_approval_requires_exact_version_inventory_and_no_withdrawal(self):
        fingerprint = identity(self.entry['specification'])['fingerprint']
        proof = {'kind': 'terra', **self.record([fingerprint])}
        unresolved = self.record([], state='unresolved', applied=False,
                                 prior_publication_support=[proof])
        self.registry['papers']['luna'] = unresolved
        self.assertEqual(reviewed_luna_snapshot(self.data, self.links, self.registry)[0]['entries'], [self.entry])
        for changes in ({'paper': {**self.luna, 'arxiv': '2401.00001v2'}},
                        {'terra': {'fingerprints': ['different']}}, {'applied': False}):
            unresolved['prior_publication_support'] = [{**proof, **changes}]
            self.assertEqual(reviewed_luna_snapshot(self.data, self.links, self.registry)[0]['entries'], [])
        unresolved['prior_publication_support'] = [proof]
        unresolved['manual_exclusions'] = [{'fingerprint': fingerprint}]
        self.assertEqual(reviewed_luna_snapshot(self.data, self.links, self.registry)[0]['entries'], [])

    def test_latest_source_exclusion_supersedes_prior_same_paper_approval(self):
        fingerprint = identity(self.entry['specification'])['fingerprint']
        proof = {'kind': 'terra', **self.record([fingerprint])}
        for decision in ('source_underspecified', 'source_conflict', 'extraction_incomplete'):
            self.registry['papers']['luna'] = self.record([], state='unresolved', applied=False,
                source_adjudication={'decision': decision}, prior_publication_support=[proof])
            data, _, report = reviewed_luna_snapshot(self.data, self.links, self.registry)
            self.assertEqual(data['entries'], [])
            self.assertEqual(report['source_excluded_papers'], [
                {'paper_id': 'luna', 'arxiv': self.luna['arxiv'], 'decision': decision}])

    def test_source_exclusion_does_not_remove_independently_reviewed_other_paper(self):
        fingerprint = identity(self.entry['specification'])['fingerprint']
        self.entry['references'].append({'paper_id': 'other'})
        self.registry['papers']['luna'] = self.record([], state='unresolved', applied=False,
            source_adjudication={'decision': 'source_conflict'})
        self.registry['papers']['other'] = self.record([fingerprint], paper=self.other)
        data, _, _ = reviewed_luna_snapshot(self.data, self.links, self.registry)
        self.assertEqual(data['entries'][0]['references'], [{'paper_id': 'other'}])

    def test_missing_review_registry_cannot_be_used_as_publication_approval(self):
        with self.assertRaises(ValueError):
            reviewed_luna_snapshot(self.data, self.links, {})


if __name__ == '__main__':
    unittest.main()
