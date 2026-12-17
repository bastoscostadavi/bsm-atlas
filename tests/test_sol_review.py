"""Offline tests for exact-paper Sol decisions and immutable review evidence."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bsm_atlas import sol_review as sol
from bsm_atlas.catalogue import ROOT, normalize, write_json
from bsm_atlas.entry_review import VERSION, fingerprint, review_path
from bsm_atlas.inventory_worker import validate_response
from bsm_atlas.entry_validation import IncompleteContent
from bsm_atlas.literature import path_for


class SolReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.source = root / 'catalogue.json'
        self.run = root / 'run'
        self.paper = {'id': 'paper', 'arxiv': '2401.00001v1', 'title': 'Paper', 'authors': 'A'}
        self.job = self.run / 'jobs' / self.paper['arxiv']
        self.job.mkdir(parents=True)
        self.result = self.job / 'result.json'
        self.source_receipt = self.job / 'source.json'
        self.receipt = self.job / 'review.json'
        self.baseline = self.run / 'catalogue-baseline.json'
        self.registry_path = review_path(self.source)
        self.links_path = path_for(self.source)
        self.spacetime = {'algebra': 'Poincaré'}
        self.spec = normalize(sol.read(ROOT / 'atlas/examples/two-higgs-doublets.json'))
        self.entry = {'id': 'two-higgs', 'name': 'Two Higgs doublets', 'specification': self.spec,
                      'spacetime': self.spacetime,
                      'references': [{'paper_id': self.paper['id'], 'locators': ['Terra section 2']}]}
        self.data = {'schema_version': 'bsm-atlas-1', 'papers': [self.paper], 'entries': [self.entry]}
        write_json(self.source, self.data)
        self.annotation = {'entry_id': self.entry['id'],
                           'problems': [{'term_id': 'p', 'rationale': 'Luna evidence'}],
                           'mechanisms': [{'term_id': 'm', 'rationale': 'Luna evidence'}]}
        self.links = {'schema_version': 'atlas-literature-links-1', 'papers': {
            self.paper['id']: {'arxiv': self.paper['arxiv'], 'extractor': {'model': 'gpt-6-luna'},
                               'models': [self.annotation]},
        }}
        write_json(self.links_path, self.links)
        self.item = {'paper': self.paper, 'baseline': {'fingerprints': []},
                     'terra': {'fingerprints': [fingerprint(self.spec)]},
                     'finished': '2026-11-27T00:00:00+00:00'}
        self.terra = {**self.item, 'model': sol.TERRA, 'state': 'disagreement',
                      'inventory_agrees': False, 'applied': True}
        write_json(self.registry_path, {'schema_version': VERSION, 'papers': {'paper': self.terra}})
        self.manifest = {'schema_version': sol.MANIFEST_VERSION,
                         'settings': {'model': sol.MODEL, 'reasoning': 'medium'},
                         'registry_sha256': sol.digest(self.registry_path), 'papers': [self.item]}
        write_json(self.run / 'manifest.json', self.manifest)
        self.snapshot = root / 'snapshot.json'
        write_json(self.snapshot, {'sources': {self.source.name: {'sha256': sol.digest(self.source)}}})
        self.meta = root / 'meta.json'
        self.meta_record = {'arxiv': '2401.00001', 'version': 'v1', 'status': 'ok'}
        write_json(self.meta, self.meta_record)
        write_json(self.source_receipt, {'corpus_meta': str(self.meta),
                                        'corpus_meta_sha256': sol.digest(self.meta),
                                        'text_sha256': 'a' * 64})

    def freeze(self):
        return sol.freeze_baseline(self.run, self.manifest, source=self.source)

    def save_receipt(self, outcome='entries', *, explicit_spacetime=True, **changes):
        entries = []
        if outcome == 'entries':
            entry = {'id': self.entry['id'], 'name': self.entry['name'],
                     'specification_json': json.dumps(self.spec), 'locators': ['Sol table 1'],
                     'assumed_parts': {'coordinates': 'specification', 'gauge_factors': [],
                                       'matter': [], 'representations': []}}
            if explicit_spacetime:
                entry['spacetime_json'] = json.dumps(self.spacetime)
            entries.append(entry)
        raw = {'outcome': outcome, 'coverage': 'full_text', 'reason': 'Sol decision',
               'confidence': 'high', 'uncertainty_reason': '', 'entries': entries}
        write_json(self.result, raw)
        row = {**raw, 'entries': validate_response(self.paper, raw),
               'state': 'retry' if outcome == 'retry' else 'ready',
               'result_sha256': sol.digest(self.result)}
        saved = {'review': row, 'arxiv': self.paper['arxiv'], 'luna': self.item['baseline'],
                 'terra': self.item['terra'], 'terra_finished': self.item['finished'],
                 'model': sol.MODEL, 'reasoning': 'medium', 'route': 'cli',
                 'finished': '2026-12-12T00:00:00+00:00',
                 'provenance': {
                     'source_sha256': sol.digest(self.source_receipt),
                     'producer': {'provider': 'openai', 'model': sol.MODEL, 'reasoning': 'medium'},
                 },
                 **changes}
        write_json(self.receipt, saved)
        return saved

    def apply(self, *, write=True):
        return sol.apply_batch([(self.item, self.receipt)], self.run, self.manifest['papers'],
                               source=self.source, write=write)[0]

    def record(self):
        return sol.read(self.registry_path)['papers']['paper']

    def test_frozen_queue_rejects_stale_registry_and_missing_snapshot(self):
        record = self.record()
        write_json(self.registry_path, {'schema_version': VERSION,
                                       'papers': {'paper': {**record, 'reason': 'New Terra review'}}})
        with self.assertRaisesRegex(ValueError, 'registry changed'):
            self.freeze()
        self.snapshot.unlink()
        with self.assertRaisesRegex(ValueError, 'verified catalogue snapshot'):
            self.freeze()
        self.assertFalse(self.baseline.exists())

    def authorize_linked_inventory(self, *, recovered=False):
        if recovered:
            self.terra.update(state='recovered', inventory_agrees=None, comparison_available=False,
                              recovery_kind='luna_validation_rejected')
        else:
            self.item['baseline'] = deepcopy(self.item['terra'])
            self.terra.update(state='agreement', inventory_agrees=True, baseline=self.item['baseline'])
        write_json(self.registry_path, {'schema_version': VERSION, 'papers': {'paper': self.terra}})
        self.manifest['registry_sha256'] = sol.digest(self.registry_path)
        self.manifest['linked_inventory_authorization'] = {
            'schema_version': 'sol-linked-inventory-1', 'catalogue_sha256': sol.digest(self.source)}
        write_json(self.run / 'manifest.json', self.manifest)

    def test_linked_agreement_requires_opt_in_and_preserves_idempotence_after_skip(self):
        self.authorize_linked_inventory()
        authorization = self.manifest.pop('linked_inventory_authorization')
        with self.assertRaisesRegex(ValueError, 'current Terra disagreement'):
            self.freeze()
        self.manifest['linked_inventory_authorization'] = authorization
        write_json(self.snapshot, {'sources': {self.source.name: {'sha256': '0' * 64}}})
        self.freeze()
        self.save_receipt('skip')
        self.assertEqual(self.apply()['state'], 'definitive')
        self.assertEqual(sol.read(self.source)['entries'], [])
        self.assertEqual(self.apply()['state'], 'already_applied')

    def test_linked_recovery_requires_a_rejected_luna_comparison(self):
        self.authorize_linked_inventory(recovered=True)
        for change in ({'comparison_available': True}, {'recovery_kind': 'other'}):
            with self.subTest(change=change):
                write_json(self.registry_path, {'schema_version': VERSION,
                           'papers': {'paper': {**self.terra, **change}}})
                self.manifest['registry_sha256'] = sol.digest(self.registry_path)
                with self.assertRaisesRegex(ValueError, 'Ineligible Sol linked'):
                    self.freeze()
        self.authorize_linked_inventory(recovered=True)
        self.freeze()
        self.save_receipt()
        self.assertEqual(self.apply()['state'], 'definitive')
        self.assertEqual(self.apply()['state'], 'already_applied')

    def test_linked_scope_rejects_other_decisions_and_empty_memberships(self):
        self.authorize_linked_inventory()
        for change in ({'manual_exclusions': [{'fingerprint': fingerprint(self.spec)}]},
                       {'inventory_resolution': {}}, {'sol': {'state': 'definitive'}},
                       {'state': 'unresolved'}, {'applied': False}, {'inventory_agrees': False}):
            with self.subTest(change=change):
                write_json(self.registry_path, {'schema_version': VERSION,
                           'papers': {'paper': {**self.terra, **change}}})
                self.manifest['registry_sha256'] = sol.digest(self.registry_path)
                with self.assertRaisesRegex(ValueError, 'Ineligible Sol linked'):
                    self.freeze()
        write_json(self.source, {**self.data, 'entries': []})
        self.authorize_linked_inventory()
        with self.assertRaisesRegex(ValueError, 'Ineligible Sol linked'):
            self.freeze()
        self.assertFalse(self.baseline.exists())

    def test_linked_inventory_binds_authorization_hash_and_current_membership(self):
        self.authorize_linked_inventory()
        authorization = self.manifest['linked_inventory_authorization']
        for change in ({'retry_authorization': {}},
                       {'linked_inventory_authorization': {**authorization, 'schema_version': 'other'}}):
            with self.assertRaisesRegex(ValueError, 'Invalid Sol linked'):
                sol.freeze_baseline(self.run, {**self.manifest, **change}, source=self.source)
        authorization['catalogue_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'catalogue changed'):
            self.freeze()
        authorization['catalogue_sha256'] = sol.digest(self.source)
        frozen = self.freeze()
        self.save_receipt()
        write_json(self.source, {**self.data, 'entries': []})
        self.assertIn('Current inventory changed', self.apply()['reason'])
        frozen['memberships']['paper'] = []
        write_json(self.baseline, frozen)
        self.assertIn('Ineligible Sol linked', self.apply()['reason'])
        frozen['catalogue_sha256'] = '0' * 64
        write_json(self.baseline, frozen)
        with self.assertRaisesRegex(ValueError, 'authorized linked catalogue'):
            self.apply()
        self.assertNotIn('sol', self.record())

    def test_verified_inventory_uses_sol_and_preserves_luna_annotations(self):
        self.freeze()
        self.save_receipt()
        self.assertEqual(self.apply(write=False)['state'], 'definitive')
        self.assertNotIn('sol', self.record())
        self.assertEqual(self.apply()['state'], 'definitive')
        decision = self.record()['sol']
        self.assertEqual(decision['entries'], [{'entry_id': self.entry['id'],
                                                'fingerprint': fingerprint(self.spec),
                                                'spacetime': self.spacetime, 'checked': True}])
        self.assertEqual(sol.read(self.links_path)['papers']['paper']['models'], [self.annotation])
        self.assertEqual(sol.read(self.job / 'before-sol.json')['terra_review'], self.terra)
        self.assertEqual(self.apply()['state'], 'already_applied')
        self.save_receipt('skip')
        self.assertEqual(self.apply()['state'], 'apply_blocked')
        self.assertEqual(self.record()['sol'], decision)

    def prepare_available_inventory(self):
        body = self.job / 'prepared-body.txt'
        body.write_text('Verified inventory-bearing main paper text')
        source = sol.read(self.source_receipt)
        source['text_sha256'] = sol.digest(body)
        write_json(self.source_receipt, source)
        audit = {'arxiv': self.paper['arxiv'], 'source_text_sha256': source['text_sha256'],
                 'corpus_meta_sha256': sol.digest(self.meta),
                 'complete_inventories': [{'fingerprint': fingerprint(self.spec),
                                          'spacetime': self.spacetime,
                                          'source_locators': ['Sol table 1']}],
                 'unavailable_material': 'Phenomenology appendix is not supplied'}
        path = self.job / 'available-inventory-audit.json'
        write_json(path, audit)
        self.manifest['available_source_inventories'] = {'paper': {
            'schema_version': 'available-source-inventory-1', 'authority': 'user',
            'arxiv': self.paper['arxiv'], 'scope': 'independently_complete_inventories',
            'archival_coverage': 'partial_text',
            'evidence_sha256': sol.digest(path), 'fingerprints': [fingerprint(self.spec)],
        }}
        self.manifest['prepared_sources'] = {'paper': {
            'body_sha256': sol.digest(body), 'provenance_sha256': sol.digest(self.source_receipt)}}
        write_json(self.run / 'execution.json', {'instructions_sha256': 'b' * 64})
        write_json(self.job / 'verified-cli-attempt.json', {
            'arxiv': self.paper['arxiv'], 'model': sol.MODEL, 'reasoning': 'medium',
            'source_text_sha256': source['text_sha256'], 'instructions_sha256': 'b' * 64})
        write_json(self.run / 'manifest.json', self.manifest)
        self.freeze()
        self.save_receipt(instructions_sha256='b' * 64)
        raw = sol.read(self.result)
        raw['coverage'] = 'partial_text'
        write_json(self.result, raw)
        receipt = sol.read(self.receipt)
        receipt['review'].update(coverage='partial_text', result_sha256=sol.digest(self.result))
        write_json(self.receipt, receipt)

    def test_scoped_approval_keeps_partial_coverage_and_sol_inventory(self):
        self.prepare_available_inventory()
        self.assertEqual(self.apply()['state'], 'definitive')
        decision = self.record()['sol']
        self.assertEqual(decision['coverage'], 'partial_text')
        self.assertEqual(decision['inventory_scope'], 'independently_complete_inventories')
        self.assertEqual(len(decision['entries']), 1)
        self.assertEqual(sol.read(self.result)['coverage'], 'partial_text')

    def test_partial_source_without_a_bound_approval_stays_unapplied(self):
        self.prepare_available_inventory()
        self.manifest.pop('available_source_inventories')
        write_json(self.run / 'manifest.json', self.manifest)
        self.baseline.unlink()
        self.freeze()
        self.assertEqual(self.apply()['state'], 'ready')
        self.assertNotIn('sol', self.record())

    def test_partial_approval_rejects_changed_evidence_before_any_mutation(self):
        self.prepare_available_inventory()
        path = self.job / 'available-inventory-audit.json'
        audit = sol.read(path)
        audit['complete_inventories'] = []
        write_json(path, audit)
        self.assertEqual(self.apply()['state'], 'apply_blocked')
        self.assertNotIn('sol', self.record())

    def test_available_source_cannot_be_relabelled_as_complete_or_skip(self):
        self.prepare_available_inventory()
        receipt = sol.read(self.receipt)
        for changes in ({'coverage': 'full_text'}, {'coverage': 'full_text', 'outcome': 'skip'}):
            with self.subTest(changes=changes):
                saved = deepcopy(receipt)
                saved['review'].update(changes)
                write_json(self.receipt, saved)
                self.assertEqual(self.apply()['state'], 'apply_blocked')
                self.assertNotIn('sol', self.record())

    def test_available_source_rejects_duplicate_or_changed_spacetime(self):
        self.prepare_available_inventory()
        receipt = sol.read(self.receipt)
        for mode in ('duplicate', 'spacetime', 'assumptions', 'locator'):
            with self.subTest(mode=mode):
                saved = deepcopy(receipt)
                entry = saved['review']['entries'][0]
                if mode == 'duplicate':
                    saved['review']['entries'].append(deepcopy(entry))
                elif mode == 'spacetime':
                    entry['spacetime'] = {'algebra': 'super-Poincaré', 'N': 1}
                elif mode == 'assumptions':
                    entry['completion_assumed'] = True
                else:
                    entry['references'][0]['locators'] = ['Unverified passage']
                write_json(self.receipt, saved)
                self.assertEqual(self.apply()['state'], 'apply_blocked')
                self.assertNotIn('sol', self.record())

    def test_available_source_rejects_changed_paid_body(self):
        self.prepare_available_inventory()
        (self.job / 'prepared-body.txt').write_text('Different source material')
        self.assertEqual(self.apply()['state'], 'apply_blocked')
        self.assertNotIn('sol', self.record())

    def two_paper_batch(self, *, withdrawn=False):
        other = deepcopy(self.item)
        other['paper'] = {**self.paper, 'id': 'other', 'arxiv': '2401.00002v1'}
        other_terra = {**deepcopy(self.terra), 'paper': other['paper']}
        if withdrawn:
            self.terra['manual_exclusions'] = [{'fingerprint': fingerprint(self.spec)}]
        write_json(self.registry_path, {'schema_version': VERSION,
                                       'papers': {'paper': self.terra, 'other': other_terra}})
        self.data['papers'].append(other['paper'])
        write_json(self.source, self.data)
        self.manifest['papers'].append(other)
        self.manifest['registry_sha256'] = sol.digest(self.registry_path)
        write_json(self.run / 'manifest.json', self.manifest)
        write_json(self.snapshot, {'sources': {self.source.name: {'sha256': sol.digest(self.source)}}})
        self.freeze()
        self.save_receipt()
        receipt_hash = sol.digest(self.receipt)
        other_job = self.run / 'jobs' / other['paper']['arxiv']
        other_job.mkdir()
        other_meta = other_job / 'meta.json'
        write_json(other_meta, {**self.meta_record, 'arxiv': '2401.00002'})
        write_json(other_job / 'source.json', {'corpus_meta': str(other_meta),
                    'corpus_meta_sha256': sol.digest(other_meta), 'text_sha256': 'b' * 64})
        raw = {'outcome': 'skip', 'coverage': 'full_text', 'reason': 'No inventory',
               'confidence': 'high', 'uncertainty_reason': '', 'entries': []}
        write_json(other_job / 'result.json', raw)
        saved = sol.read(self.receipt)
        saved.update(arxiv=other['paper']['arxiv'],
                     review={**raw, 'state': 'ready',
                             'result_sha256': sol.digest(other_job / 'result.json')})
        saved['provenance']['source_sha256'] = sol.digest(other_job / 'source.json')
        write_json(other_job / 'review.json', saved)
        return [(self.item, self.receipt), (other, other_job / 'review.json')], receipt_hash

    def test_withdrawn_theory_is_isolated_before_batch_mutation(self):
        batch, receipt_hash = self.two_paper_batch(withdrawn=True)
        statuses = sol.apply_batch(batch, self.run, self.manifest['papers'],
                                   source=self.source, write=True)
        self.assertEqual([s['state'] for s in statuses], ['apply_blocked', 'definitive'])
        self.assertIn('manually withdrawn theory', statuses[0]['reason'])
        self.assertEqual(sol.read(self.source)['entries'], [self.entry])
        self.assertNotIn('sol', self.record())
        self.assertEqual(sol.read(self.registry_path)['papers']['other']['sol']['outcome'], 'skip')
        self.assertEqual(sol.digest(self.receipt), receipt_hash)

    def test_exact_bound_rolls_back_private_mutations_and_applies_other_paper(self):
        self.assert_isolated_reconciliation_error(
            'Abelian basis comparison exceeds the exact search bound; reconcile manually',
            'exact_reconciliation_bound')

    def test_spacetime_conflict_rolls_back_private_mutations_and_applies_other_paper(self):
        self.assert_isolated_reconciliation_error(
            'Conflicting spacetime assignments for the same component spectrum. Review the sources before reconciling them.',
            'spacetime_reconciliation_conflict')

    def assert_isolated_reconciliation_error(self, bound, category):
        batch, receipt_hash = self.two_paper_batch()
        replace = sol.replace_inventory

        def fail_after_mutation(data, links, paper, *args):
            if paper['id'] == 'paper':
                data['entries'].clear()
                paper['title'] = 'Must not persist'
                links['papers']['paper']['models'].clear()
                raise IncompleteContent(bound)
            return replace(data, links, paper, *args)

        with patch.object(sol, 'replace_inventory', side_effect=fail_after_mutation):
            statuses = sol.apply_batch_isolated(batch, self.run, self.manifest['papers'],
                                               source=self.source, write=True)
        self.assertEqual([s['state'] for s in statuses], ['apply_blocked', 'definitive'])
        current = sol.read(self.source)
        self.assertEqual(current['entries'], self.data['entries'])
        self.assertEqual(current['papers'][0], self.paper)
        self.assertEqual(sol.read(self.links_path)['papers']['paper'], self.links['papers']['paper'])
        self.assertNotIn('sol', self.record())
        self.assertEqual(sol.read(self.registry_path)['papers']['other']['sol']['outcome'], 'skip')
        self.assertEqual(sol.digest(self.receipt), receipt_hash)
        diagnostic = sol.read(self.job / 'application-blocked.json')
        self.assertEqual(diagnostic['category'], category)
        self.assertEqual(diagnostic['receipt_sha256'], receipt_hash)
        self.assertFalse((self.run / 'intake-stage/pending.json').exists())

    def test_isolation_preserves_unknown_errors_and_pending_transactions(self):
        batch, _ = self.two_paper_batch()
        options = dict(source=self.source, write=True)
        with patch.object(sol, 'apply_batch', side_effect=IncompleteContent('Unexpected catalogue error')) as apply:
            with self.assertRaisesRegex(IncompleteContent, 'Unexpected catalogue error'):
                sol.apply_batch_isolated(batch, self.run, self.manifest['papers'], **options)
            self.assertEqual(apply.call_count, 1)
        stage = self.run / 'intake-stage'
        stage.mkdir()
        write_json(stage / 'pending.json', {'preserve': True})
        bound = 'Abelian basis comparison exceeds the exact search bound; reconcile manually'
        with patch.object(sol, 'apply_batch', side_effect=IncompleteContent(bound)) as apply:
            with self.assertRaisesRegex(IncompleteContent, 'exact search bound'):
                sol.apply_batch_isolated(batch, self.run, self.manifest['papers'], **options)
            self.assertEqual(apply.call_count, 1)
        self.assertEqual(sol.read(stage / 'pending.json'), {'preserve': True})
        self.assertNotIn('sol', self.record())

    def test_resume_reuses_only_the_exact_current_applied_receipt(self):
        self.freeze()
        self.save_receipt()
        self.assertEqual(self.apply()['state'], 'definitive')
        record = self.record()
        receipt_hash = sol.digest(self.receipt)
        self.assertTrue(sol.applied_receipt_matches(record, self.paper, self.item, receipt_hash))
        for changed in (None, {'id': self.paper['id']}, {**self.paper, 'arxiv': '2401.00001v2'}):
            self.assertFalse(sol.applied_receipt_matches(record, changed, self.item, receipt_hash))
        self.assertFalse(sol.applied_receipt_matches(record, self.paper, self.item, '0' * 64))
        self.assertFalse(sol.applied_receipt_matches({**record, 'finished': 'changed'},
                                                     self.paper, self.item, receipt_hash))
        wrong = deepcopy(record)
        wrong['sol']['model'] = sol.TERRA
        self.assertFalse(sol.applied_receipt_matches(wrong, self.paper, self.item, receipt_hash))

    def test_recovery_context_requires_the_frozen_diagnostic_and_attempt(self):
        context = {'previous_category': 'invalid', 'reason': 'Invalid charge domain'}
        self.manifest['recovery_contexts'] = {self.paper['id']: context}
        write_json(self.run / 'manifest.json', self.manifest)
        self.freeze()
        self.save_receipt()
        self.assertEqual(self.apply()['state'], 'apply_blocked')
        write_json(self.job / 'recovery-context.json', context)
        expected = sol.record_digest(context)
        write_json(self.job / 'verified-cli-attempt.json', {'recovery_context_sha256': expected})
        saved = sol.read(self.receipt)
        saved['provenance']['recovery_context_sha256'] = expected
        write_json(self.receipt, saved)
        self.assertEqual(self.apply(write=False)['state'], 'definitive')
        write_json(self.job / 'recovery-context.json', {**context, 'reason': 'changed'})
        self.assertIn('recovery context', self.apply()['reason'])
        self.assertNotIn('sol', self.record())

    def test_same_paper_image_evidence_is_bound_to_attempt_source_and_manifest(self):
        image_path = self.job / 'figure-001.png'
        image_path.write_bytes(b'verified figure bytes')
        images = [{'file': image_path.name, 'sha256': sol.digest(image_path)}]
        self.manifest['prepared_sources'] = {self.paper['id']: {'images': images}}
        write_json(self.run / 'manifest.json', self.manifest)
        provenance = sol.read(self.source_receipt)
        provenance['input_images'] = images
        write_json(self.source_receipt, provenance)
        self.freeze()
        saved = self.save_receipt()
        saved['provenance']['input_images_sha256'] = sol.record_digest(images)
        write_json(self.receipt, saved)
        write_json(self.job / 'verified-cli-attempt.json', {'input_images': images})
        self.assertEqual(self.apply(write=False)['state'], 'definitive')
        image_path.write_bytes(b'changed figure bytes')
        self.assertIn('image evidence changed', self.apply()['reason'])
        self.assertNotIn('sol', self.record())

    def test_skip_detaches_luna_evidence(self):
        self.freeze()
        self.save_receipt('skip')
        self.assertEqual(self.apply()['state'], 'definitive')
        self.assertEqual(sol.read(self.source)['entries'], [])
        after = sol.read(self.links_path)['papers']['paper']
        self.assertEqual(after['models'], [])
        self.assertEqual(after['detached_models'], [{'fingerprint': fingerprint(self.spec),
                                                     'model': self.annotation}])

    def test_full_text_retry_is_recorded_without_replacing_inventory(self):
        self.freeze()
        self.save_receipt('retry')
        self.assertEqual(self.apply()['state'], 'unresolved')
        self.assertEqual(sol.read(self.source), self.data)
        self.assertEqual(sol.read(self.links_path), self.links)
        self.assertEqual(self.record()['sol']['outcome'], 'retry')
        self.assertFalse(self.record()['checked'])
        self.assertFalse(self.record()['needs_sol'])

    def start_recovery(self):
        parent_manifest = self.run / 'manifest.json'
        parent_receipt = self.receipt
        source_receipt = sol.read(self.source_receipt)
        self.run = self.run.with_name(self.run.name + '-retry')
        self.job = self.run / 'jobs' / self.paper['arxiv']
        self.job.mkdir(parents=True)
        self.result = self.job / 'result.json'
        self.receipt = self.job / 'review.json'
        self.source_receipt = self.job / 'source.json'
        self.baseline = self.run / 'catalogue-baseline.json'
        write_json(self.source_receipt, source_receipt)
        record = self.record()
        self.manifest['registry_sha256'] = sol.digest(self.registry_path)
        self.manifest['retry_authorization'] = {
            'parent_manifest': str(parent_manifest.resolve()),
            'parent_manifest_sha256': sol.digest(parent_manifest),
            'catalogue_sha256': sol.digest(self.source),
            'papers': {'paper': {
                'receipt_sha256': sol.digest(parent_receipt),
                'registry_record_sha256': sol.record_digest(record),
                'membership': sol.memberships(sol.read(self.source), {'paper'})['paper'],
            }},
        }
        write_json(self.run / 'manifest.json', self.manifest)
        return parent_manifest, parent_receipt

    def start_recovery_from_unresolved(self):
        self.freeze()
        self.save_receipt('retry')
        self.assertEqual(self.apply()['state'], 'unresolved')
        return self.start_recovery()

    def test_authorized_recovery_preserves_every_superseded_sol_decision(self):
        _, first_receipt = self.start_recovery_from_unresolved()
        first_decision = self.record()['sol']
        self.freeze()
        self.save_receipt('retry', finished='2026-12-13T00:00:00+00:00')
        self.assertEqual(self.apply()['state'], 'unresolved')
        second_decision = self.record()['sol']
        self.start_recovery()
        self.freeze()
        self.save_receipt('entries')
        self.assertEqual(self.apply()['state'], 'definitive')
        self.assertEqual(self.apply()['state'], 'already_applied')
        self.assertEqual(self.record()['previous_sol'], [first_decision, second_decision])
        self.assertEqual(sol.digest(first_receipt), first_decision['receipt_sha256'])
        self.assertEqual(sol.read(self.job / 'before-sol.json')['terra_review']['sol'], second_decision)
        self.assertEqual(sol.read(self.links_path)['papers']['paper']['models'], [self.annotation])

    def test_recovery_requires_authorization_and_cannot_replace_definitive_sol(self):
        self.start_recovery_from_unresolved()
        authorization = self.manifest.pop('retry_authorization')
        with self.assertRaisesRegex(ValueError, 'current Terra disagreement'):
            self.freeze()
        self.manifest['retry_authorization'] = authorization
        write_json(self.run / 'manifest.json', self.manifest)
        self.freeze()
        self.save_receipt('entries')
        self.assertEqual(self.apply()['state'], 'definitive')
        definitive = self.record()
        self.start_recovery()
        with self.assertRaisesRegex(ValueError, 'exact unresolved prior decision'):
            self.freeze()
        self.assertEqual(self.record(), definitive)

    def test_retry_binds_parent_manifest_receipt_registry_and_membership(self):
        parent_manifest, parent_receipt = self.start_recovery_from_unresolved()
        authorization = self.manifest['retry_authorization']
        retry = authorization['papers']['paper']
        for fields, key, wrong, reason in (
                (authorization, 'catalogue_sha256', '0' * 64, 'catalogue changed'),
                (authorization, 'parent_manifest_sha256', '0' * 64, 'parent manifest changed'),
                (retry, 'registry_record_sha256', '0' * 64, 'registry record changed'),
                (retry, 'receipt_sha256', '0' * 64, 'exact unresolved prior decision'),
                (retry, 'membership', [], 'current catalogue membership')):
            with self.subTest(key=key):
                old = fields[key]
                fields[key] = wrong
                with self.assertRaisesRegex(ValueError, reason):
                    self.freeze()
                fields[key] = old
        # The parent is immutable beyond the freeze and before a retry is applied.
        self.freeze()
        self.save_receipt('entries')
        manifest_bytes = parent_manifest.read_bytes()
        parent_manifest.write_bytes(manifest_bytes + b'\n')
        self.assertIn('parent manifest changed', self.apply()['reason'])
        parent_manifest.write_bytes(manifest_bytes)
        receipt_bytes = parent_receipt.read_bytes()
        parent_receipt.write_bytes(receipt_bytes + b'\n')
        self.assertIn('parent receipt changed', self.apply()['reason'])
        self.assertEqual(self.record()['sol']['state'], 'unresolved')

    def test_recovery_uses_bound_catalogue_when_published_snapshot_is_stale(self):
        self.freeze()
        self.save_receipt('retry')
        self.assertEqual(self.apply()['state'], 'unresolved')
        changed = deepcopy(self.data)
        changed['entries'][0]['references'][0]['locators'] = ['A later catalogue locator']
        write_json(self.source, changed)
        former_snapshot = sol.digest(self.snapshot)
        self.start_recovery()
        self.freeze()
        self.save_receipt('entries')
        self.assertEqual(self.apply()['state'], 'definitive')
        self.assertEqual(sol.digest(self.snapshot), former_snapshot)

    def test_recovery_can_resume_parent_paper_with_no_applied_sol(self):
        self.freeze()
        self.save_receipt('retry')
        self.start_recovery()
        self.manifest['retry_authorization']['papers'].clear()
        self.item['paper'] = {**self.paper, 'title': 'Different comparison metadata'}
        with self.assertRaisesRegex(ValueError, 'parent manifest does not bind the comparison'):
            self.freeze()
        self.item['paper'] = self.paper
        write_json(self.run / 'manifest.json', self.manifest)
        self.freeze()
        self.save_receipt('entries')
        self.assertEqual(self.apply()['state'], 'definitive')
        self.assertNotIn('previous_sol', self.record())

    def test_changed_membership_and_stale_annotation_version_are_blocked(self):
        self.freeze()
        self.save_receipt('skip')
        changed = deepcopy(self.data)
        changed['entries'][0]['references'][0]['locators'] = ['Updated Terra locator']
        write_json(self.source, changed)
        self.assertIn('Current inventory changed', self.apply()['reason'])
        write_json(self.source, self.data)
        self.links['papers']['paper']['arxiv'] = '2401.00001v2'
        write_json(self.links_path, self.links)
        self.assertIn('Luna annotation receipt', self.apply()['reason'])
        self.assertNotIn('sol', self.record())

    def test_unverified_producer_changed_raw_source_and_implicit_spacetime_are_blocked(self):
        self.freeze()
        self.save_receipt(provenance={})
        self.assertIn('producer provenance', self.apply()['reason'])
        self.save_receipt()
        raw = sol.read(self.result)
        write_json(self.result, {**raw, 'reason': 'Changed'})
        self.assertIn('result bytes changed', self.apply()['reason'])
        self.save_receipt(explicit_spacetime=False)
        self.assertIn('explicit spacetime', self.apply()['reason'])
        self.save_receipt()
        write_json(self.meta, {**self.meta_record, 'version': 'v2'})
        self.assertIn('corpus metadata changed', self.apply()['reason'])
        self.assertNotIn('sol', self.record())


if __name__ == '__main__':
    unittest.main()
