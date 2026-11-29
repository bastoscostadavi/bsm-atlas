import copy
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
