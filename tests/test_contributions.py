"""Measured human/AI history survives canonical reconciliation and replays."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from bsm_atlas.catalogue import identity, ingest, normalize, validate
from bsm_atlas.contributions import contribution, merge_contributions, validate_contributions

ROOT = Path(__file__).resolve().parents[1]
HUMAN = {'kind': 'human', 'name': 'Atlas editor'}
AI = {'kind': 'ai', 'name': 'Extraction worker', 'provider': 'openai', 'model': 'test-model'}
AT = '2026-11-27T10:00:00-03:00'


def fixture():
    source = {'schema_version': 'bsm-atlas-1', 'papers': [
        {'id': 'paper', 'arxiv': '1306.4710v5', 'title': 'Example', 'authors': 'Paper Author'}], 'entries': []}
    entry = {'id': 'two-doublets', 'name': 'Two doublets',
             'specification': normalize(json.loads((ROOT / 'atlas/examples/two-higgs-doublets.json').read_text())),
             'references': [{'paper_id': 'paper'}]}
    return source, entry


class ContributionTests(unittest.TestCase):
    def test_legacy_remains_unknown(self):
        source, entry = fixture()
        result, _ = ingest(source, entry)
        self.assertNotIn('contributions', result['entries'][0])
        self.assertEqual(source['entries'], [])

    def test_new_human_or_ai_intake_records_actual_actor_and_time(self):
        for actor in [HUMAN, AI]:
            with self.subTest(actor=actor):
                source, entry = fixture()
                before = identity(entry['specification'])['fingerprint']
                result, target = ingest(source, entry, contributor=actor, timestamp=AT, contribution_id='intake-1')
                stored = result['entries'][0]
                self.assertEqual(target, entry['id'])
                self.assertEqual([(e['id'], e['action']) for e in stored['contributions']],
                                 [('intake-1', 'proposed'), ('intake-1:added', 'added')])
                self.assertTrue(all(e['at'] == AT and e['actor'] == actor for e in stored['contributions']))
                self.assertEqual(identity(stored['specification'])['fingerprint'], before)
                self.assertNotIn('contributions', entry)

    def test_replayed_context_preserves_first_timestamp_and_other_history(self):
        source, entry = fixture()
        first, _ = ingest(source, entry, contributor=AI, timestamp=AT, contribution_id='receipt-1')
        replay, _ = ingest(first, entry, contributor=AI, timestamp='2026-11-28T00:00:00Z', contribution_id='receipt-1')
        self.assertEqual(first, replay)
        candidate = deepcopy(entry)
        candidate['id'] = 'alias'
        candidate['contributions'] = [contribution(HUMAN, 'reviewed', AT, event_id='review-1')]
        merged, target = ingest(first, candidate, contributor=AI, timestamp=AT, contribution_id='receipt-2')
        self.assertEqual(target, entry['id'])
        self.assertEqual(len(merged['entries']), 1)
        self.assertEqual([e['action'] for e in merged['entries'][0]['contributions']],
                         ['proposed', 'added', 'reviewed', 'proposed'])
        self.assertEqual(merged['entries'][0]['aliases'], [{'id': 'alias', 'name': 'Two doublets'}])

    def test_strict_immutable_events(self):
        event = contribution(AI, 'proposed', AT, event_id='event')
        self.assertEqual(merge_contributions([event], [event]), [event])
        changed = deepcopy(event)
        changed['at'] = '2026-11-28T00:00:00Z'
        with self.assertRaises(ValueError):
            merge_contributions([event], [changed])
        for change in ['kind', 'model', 'provider', 'timestamp', 'extra', 'duplicate', 'empty-id', 'action']:
            candidate = deepcopy(event)
            if change == 'kind': candidate['actor']['kind'] = 'mystery'
            if change == 'model': del candidate['actor']['model']
            if change == 'provider': del candidate['actor']['provider']
            if change == 'timestamp': candidate['at'] = '2026-11-27'
            if change == 'extra': candidate['scientific_author'] = 'Invented'
            if change == 'empty-id': candidate['id'] = ' '
            if change == 'action': candidate['action'] = []
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_contributions([candidate, candidate] if change == 'duplicate' else [candidate])

    def test_conflicting_replayed_actor_is_rejected(self):
        source, entry = fixture()
        first, _ = ingest(source, entry, contributor=AI, timestamp=AT, contribution_id='receipt')
        with self.assertRaises(ValueError):
            ingest(first, entry, contributor=HUMAN, timestamp=AT, contribution_id='receipt')
        bad = deepcopy(first)
        bad['entries'][0]['contributions'][0]['at'] = '2026-11-27T10:00:00'
        with self.assertRaises(ValueError):
            validate(bad)

    def test_timestamp_requires_actor(self):
        source, entry = fixture()
        with self.assertRaises(ValueError):
            ingest(source, entry, timestamp=AT)
        for at in ['2026-02-30T00:00:00Z', '2026-11-27T00:00:00+00:60',
                   '2026-11-27T00:00:00+24:00']:
            with self.subTest(at=at), self.assertRaises(ValueError):
                contribution(HUMAN, at=at)

    def test_past_action_date_is_separate_from_registration_time(self):
        event = contribution(HUMAN, at='2020-01-01T00:00:00Z', event_id='past-event')
        self.assertNotEqual(event['at'], event['recorded_at'])
        legacy = deepcopy(event); del legacy['recorded_at']
        self.assertEqual(validate_contributions([legacy]), [legacy])
        bad = deepcopy(event); bad['recorded_at'] = '2026-11-27'
        with self.assertRaises(ValueError):
            validate_contributions([bad])

    def test_optional_human_orcid_is_preserved_and_validated(self):
        actor = {**HUMAN, 'orcid': '0000-0002-1825-0097'}
        self.assertEqual(contribution(actor)['actor'], actor)
        for actor in [{**HUMAN, 'orcid': 'https://orcid.org/0000-0002-1825-0097'},
                      {**AI, 'orcid': '0000-0002-1825-0097'}]:
            with self.subTest(actor=actor), self.assertRaises(ValueError):
                contribution(actor)


if __name__ == '__main__':
    unittest.main()
