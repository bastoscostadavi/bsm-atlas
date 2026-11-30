from copy import deepcopy
import unittest

from bsm_atlas.authorship import authorship_data, attach_associated_paper_credit
from bsm_atlas.author_directory import directory


class AuthorDirectoryTests(unittest.TestCase):
    def test_punctuation_only_records_do_not_appear(self):
        source={'entries':[{'id':'e','name':'Entry'}],
                'authors':[{'id':'dot','kind':'human','name':'.'}],
                'entry_authors':[{'entry_id':'e','author_id':'dot','role':'paper_author'}]}
        self.assertEqual(directory(source),([],{}))

    def test_earliest_paper_credit_keeps_source_and_separate_assessment(self):
        entry={'id':'e','name':'Entry','references':[{'paper_id':'p'}],
               'attribution_review':{'decision':'rejected'}}
        attach_associated_paper_credit(entry,{'p':{'id':'p','arxiv':'9901.00001v1',
            'title':'Linked paper','authors':'A. Author'}})
        index,credits=directory({'entries':[entry],**authorship_data([entry])})
        row=credits[index[0]['id']][0]
        self.assertEqual(row['role'],'earliest_paper_author')
        self.assertEqual(row['assessment'],'associated_paper')
        self.assertEqual(row['source']['title'],'Linked paper')
        self.assertEqual(index[0]['paperCount'],1)

    def test_names_group_for_display_without_merging_source_identities(self):
        entries = []
        for i in range(2):
            proposal = {'authors': ['A. Author'], 'url': f'https://example.org/{i}',
                        'title': f'Paper {i}', 'date': str(2000+i), 'date_precision': 'year',
                        'evidence': [{'url': f'https://example.org/{i}', 'quote': 'A proposal.'}]}
            entries.append({'id': f'e{i}', 'name': f'Entry {i}',
                            'attribution': {'original_proposal': proposal}})
        entries[1]['attribution_review'] = {'decision': 'corrected',
            'proposals': [deepcopy(entries[1]['attribution']['original_proposal'])]}
        data = {'entries': entries, **authorship_data(entries)}
        before = deepcopy(data)
        index, credits = directory(data)
        self.assertEqual(data, before)
        self.assertEqual(len(data['authors']), 2)
        self.assertEqual(len(index), 1)
        self.assertEqual((index[0]['entryCount'], index[0]['paperCount']), (2, 2))
        rows = credits[index[0]['id']]
        self.assertEqual([r['assessment'] for r in rows], ['first_pass', 'terra_reviewed'])
        self.assertNotEqual(rows[0]['author_id'], rows[1]['author_id'])
        self.assertEqual(rows[1]['source']['title'], 'Paper 1')
        reversed_index, _ = directory({**data, 'entry_authors': list(reversed(data['entry_authors']))})
        self.assertEqual(index, reversed_index)

    def test_unresolved_entries_have_no_directory_credit(self):
        entries = [{'id': 'e', 'name': 'Uncertain', 'attribution': {'status': 'needs_investigation',
                    'original_proposal': {'authors': ['No credit']}}}]
        self.assertEqual(directory({'entries': entries, **authorship_data(entries)}), ([], {}))

    def test_ai_identity_keeps_provider_and_model(self):
        entries = [{'id': 'e', 'name': 'Entry', 'contributions': [{
            'id': 'event', 'action': 'proposed', 'at': '2026-11-28T08:00:00Z',
            'actor': {'kind': 'ai', 'name': 'Research assistant', 'provider': 'openai', 'model': 'example-model'}}]}]
        index, credits = directory({'entries': entries, **authorship_data(entries)})
        self.assertEqual(index[0]['model'], 'example-model')
        self.assertEqual(credits[index[0]['id']][0]['assessment'], 'recorded_event')
        self.assertEqual(index[0]['paperCount'], 0)
