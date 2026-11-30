import copy
import json
from pathlib import Path
import tempfile
import unittest

from bsm_atlas.browsing_recovery import recover_result


ENTRY = {'entry_id': 'one', 'fingerprint': 'a' * 64}
LOG = [{'type': 'webSearch'}]


def fixture(decision='supported_proposal'):
    return {'schema_version': 'bsm-atlas-browsing-attribution-result-1',
            'entry_id': 'one', 'fingerprint': 'a' * 64, 'model': 'gpt-6.1-terra',
            'decision': decision, 'inventory_match': {'matches': True},
            'sources': [{'source_id': 's', 'primary': True, 'access': 'full_text',
                         'read_scope': 'relevant_sections'}],
            'proposals': [{'source_id': 's', 'authors': ['A'], 'date': '2001',
                           'date_precision': 'year', 'date_basis': 'publication',
                           'evidence': [{'source_id': 's', 'locator': 'p. 1',
                                         'quote': ' '.join('word' + str(i) for i in range(30))}]}]}


class RecoveryTests(unittest.TestCase):
    def test_explicit_citation_label_repair_preserves_scientific_outcome(self):
        source = fixture('needs_evidence'); source['proposals'] = []
        source['sources'].append({'source_id': 'older'})
        def hop(id, status, relation, target=''):
            return dict(source_id=id, url='https://example.com/'+id, title=id,
                        status=status, relation=relation, next_source_id=target,
                        next_citation=target, next_url='', locator='p. 1', origin_summary='Recorded assessment')
        source['citation_chain'] = [hop('s', 'cites_earlier', 'linked_start', 'older'),
                                    hop('older', 'unavailable', 'background_comparison')]
        source['terminal_reason'] = 'The cited original remains unavailable.'
        original = copy.deepcopy(source)
        repaired, actions = recover_result(source, ENTRY, LOG)
        self.assertEqual(source, original)
        self.assertEqual(repaired['citation_chain'][1]['relation'], 'origin_citation')
        self.assertEqual(repaired['decision'], source['decision'])
        self.assertEqual(repaired['proposals'], [])
        self.assertEqual(actions, [{'action':'bind_explicit_origin_citation',
                                   'source_id':'older', 'original_relation':'background_comparison'}])
        source['decision'] = 'supported_proposal'; source['proposals'] = fixture()['proposals']
        source['citation_chain'][0]['status'] = 'proposes_here'
        source['citation_chain'][1]['relation'] = 'origin_citation'
        with self.assertRaisesRegex(ValueError, 'unresolved cited origin'):
            recover_result(source, ENTRY, LOG)

    def test_uncited_comparison_is_not_relabelled(self):
        source = fixture('needs_evidence'); source['proposals'] = []
        source['citation_chain'] = [dict(source_id='s', url='https://example.com/s',
            title='s', status='no_exact_model', relation='known_earlier_primary',
            next_source_id='', next_citation='', next_url='', locator='p. 1', origin_summary='Different model')]
        source['terminal_reason'] = 'Different model'
        repaired, actions = recover_result(source, ENTRY, LOG)
        self.assertEqual(repaired, source)
        self.assertEqual(actions, [])

    def test_saved_recovery_enforces_citation_mode_without_changing_receipts(self):
        from scripts.recover_browsing_attributions import recover
        with tempfile.TemporaryDirectory() as temporary:
            run = Path(temporary)
            for folder in ('results', 'receipts', 'errors'):
                (run/folder).mkdir()
            (run/'manifest.json').write_text(json.dumps({'research_mode':'citation_chain',
                                                        'entries':[ENTRY]}))
            (run/'status.json').write_text('{}')
            original = json.dumps({'result':fixture(), 'transport_browsing_log':LOG}).encode()
            (run/'receipts/one.json').write_bytes(original)
            (run/'errors/one.json').write_text(json.dumps({'error':'citation_chain missing'}))
            report = recover(run, write=True)
            self.assertEqual(report['repaired'], 0)
            self.assertEqual(report['retry_required'], 1)
            self.assertFalse((run/'results/one.json').exists())
            self.assertEqual((run/'receipts/one.json').read_bytes(), original)
            self.assertTrue((run/'errors/one.json').exists())

    def test_documented_use_never_promotes_and_preserves_input(self):
        source = fixture('documented_use'); original = copy.deepcopy(source)
        repaired, actions = recover_result(source, ENTRY, LOG)
        self.assertEqual(source, original)
        self.assertEqual(repaired['decision'], 'documented_use')
        self.assertEqual(repaired['proposals'], [])
        self.assertEqual(repaired['documented_uses'], original['proposals'])
        self.assertEqual(actions[0]['count'], 1)

    def test_prefix_limit_preserves_every_evidence_and_short_quote(self):
        source = fixture(); evidence = source['proposals'][0]['evidence']
        evidence.append({'source_id': 's', 'locator': 'p. 2', 'quote': 'short exact quote'})
        original = copy.deepcopy(source)
        repaired, actions = recover_result(source, ENTRY, LOG)
        quotes = repaired['proposals'][0]['evidence']
        self.assertEqual(source, original)
        self.assertEqual(sum(len(x['quote'].split()) for x in quotes), 24)
        self.assertEqual(quotes[1], evidence[1])
        self.assertTrue(evidence[0]['quote'].startswith(quotes[0]['quote']))
        self.assertGreaterEqual(len(quotes[0]['quote'].split()), 8)
        self.assertEqual(actions[0]['locator'], 'p. 1')

    def test_infeasible_and_mismatched_inputs_decline(self):
        source = fixture()
        source['proposals'][0]['evidence'] = [
            {'source_id': 's', 'locator': str(i), 'quote': ' '.join(['word'] * 9)}
            for i in range(4)]
        with self.assertRaises(ValueError): recover_result(source, ENTRY, LOG)
        source = fixture('documented_use'); source['proposals'][0]['source_id'] = 'other'
        with self.assertRaises(ValueError): recover_result(source, ENTRY, LOG)
        source = fixture(); source['fingerprint'] = 'wrong'
        with self.assertRaises(ValueError): recover_result(source, ENTRY, LOG)
        with self.assertRaises(ValueError): recover_result(fixture(), ENTRY, [])

    def test_unbound_positive_evidence_not_hidden_by_shortening(self):
        source = fixture(); source['proposals'][0]['evidence'][0]['source_id'] = 'other'
        with self.assertRaises(ValueError): recover_result(source, ENTRY, LOG)


if __name__ == '__main__':
    unittest.main()
