import unittest

from bsm_atlas.authorship import authorship_data, attach_associated_paper_credit


class AuthorshipTests(unittest.TestCase):
    def test_fallback_uses_actual_oldest_link_and_preserves_uncertainty(self):
        papers = {'old': {'id':'old','arxiv':'hep-ph/9901001v3','title':'Old paper',
                          'authors':'A. Author, B. Writer and C. Scientist'},
                  'new': {'id':'new','arxiv':'0101.00001v1','title':'New paper','authors':'Later Author'}}
        entry = {'id':'uncertain','references':[{'paper_id':'new'},{'paper_id':'old'}],
                 'attribution_review':{'decision':'rejected','notes':'Source inventory mismatch'}}
        attach_associated_paper_credit(entry,papers)
        fallback=entry['associated_paper_credit']
        self.assertEqual(fallback['paper_id'],'old')
        self.assertEqual(fallback['authors'],['A. Author','B. Writer','C. Scientist'])
        self.assertEqual((fallback['date'],fallback['date_precision']),('1999-01','month'))
        data=authorship_data([entry])
        self.assertEqual({link['role'] for link in data['entry_authors']},{'earliest_paper_author'})
        self.assertEqual(entry['attribution_review']['notes'],'Source inventory mismatch')
        self.assertTrue(all(link['recorded_at'] is None for link in data['entry_authors']))
        entry['references']=[{'paper_id':'new'}]
        attach_associated_paper_credit(entry,papers)
        self.assertEqual(entry['associated_paper_credit']['paper_id'],'new')

    def test_supported_proposal_supersedes_fallback(self):
        entry={'id':'one','associated_paper_credit':{'authors':['Old fallback']},
               'attribution':{'original_proposal':self.proposal()}}
        attach_associated_paper_credit(entry,{})
        self.assertNotIn('associated_paper_credit',entry)
        self.assertEqual({link['role'] for link in authorship_data([entry])['entry_authors']},{'original_proposer'})

    def test_metadata_name_suffix_is_preserved(self):
        entry={'id':'one','references':[{'paper_id':'p'}]}
        attach_associated_paper_credit(entry,{'p':{'id':'p','arxiv':'hep-ph/9901001v1',
            'title':'Paper','authors':'A. Author, Jr., B. Writer'}})
        self.assertEqual(entry['associated_paper_credit']['authors'],['A. Author, Jr.','B. Writer'])

    def test_legacy_author_field_keeps_apostrophes_and_excludes_page_count(self):
        entry={'id':'one','references':[{'paper_id':'p'}]}
        paper={'id':'p','arxiv':'hep-ph/9409240v3','title':'Paper',
               'authors':"A. Author', B. Writer Pages, :, 19 pages"}
        attach_associated_paper_credit(entry,{'p':paper})
        self.assertEqual(entry['associated_paper_credit']['authors'],["A. Author'",'B. Writer'])
        self.assertEqual(entry['associated_paper_credit']['authors_metadata'],paper['authors'])
        self.assertIn('metadata_note',entry['associated_paper_credit'])

    def proposal(self, url='https://arxiv.org/abs/1234.56789'):
        return {'authors': ['A. Researcher', 'B. Scientist'], 'date': '1982',
                'date_precision': 'year', 'url': url,
                'evidence': [{'url': url, 'locator': 'Introduction', 'quote': 'proposed'}]}

    def test_authors_are_many_to_many_and_earliest_is_not_authorship(self):
        attr = {'original_proposal': self.proposal(), 'investigated_at': '2026-11-27T12:00:00Z'}
        data = authorship_data([{'id': 'one', 'attribution': attr},
                               {'id': 'two', 'attribution': attr},
                               {'id': 'unknown', 'attribution': {'earliest_linked_papers': [{'authors': 'Uncredited'}]}}])
        self.assertEqual(len(data['authors']), 2)
        self.assertEqual(len(data['entry_authors']), 4)
        self.assertEqual({x['role'] for x in data['entry_authors']}, {'original_proposer'})
        self.assertTrue(all(x['date_precision'] == 'year' for x in data['entry_authors']))

    def test_no_homonym_merge_across_publications(self):
        data = authorship_data([{'id': 'one', 'attribution': {'original_proposal': self.proposal('https://example.org/one')}},
                               {'id': 'two', 'attribution': {'original_proposal': self.proposal('https://example.org/two')}}])
        self.assertEqual(len(data['authors']), 4)

    def test_ai_model_identity_and_roles_and_determinism(self):
        actor = {'kind': 'ai', 'name': 'Model', 'provider': 'openai', 'model': 'model-v1'}
        events = [{'id': action, 'actor': actor, 'action': action, 'at': '2026-11-27T12:00:00Z'}
                  for action in ('proposed', 'added', 'reviewed')]
        entries = [{'id': 'one', 'contributions': events}, {'id': 'two', 'contributions': events}]
        data = authorship_data(entries)
        self.assertEqual(len(data['authors']), 1)
        self.assertEqual(len(data['entry_authors']), 6)
        self.assertEqual(data, authorship_data(list(reversed(entries))))
        self.assertEqual({x['role'] for x in data['entry_authors']}, {'atlas_proposer', 'atlas_adder', 'reviewer'})

    def test_legacy_author_string_is_not_guessed(self):
        proposal = self.proposal(); proposal['authors'] = 'Surname, Given and Other'
        self.assertEqual(authorship_data([{'id': 'one', 'attribution': {'original_proposal': proposal}}])['authors'], [])

    def test_invalid_author_types_and_incomplete_ai_identity_are_rejected(self):
        actors = [None, {'kind': 'robot', 'name': 'Unknown'}, {'kind': 'human', 'name': 4},
                  {'kind': 'human', 'name': ' '}, {'kind': 'ai', 'name': 'Model'},
                  {'kind': 'ai', 'name': 'Model', 'provider': 'openai', 'model': ' '},
                  {'kind': 'human', 'name': 'Author', 'provider': 'openai'},
                  {'kind': 'human', 'name': 'Author', 'orcid': 5}]
        for actor in actors:
            with self.subTest(actor=actor), self.assertRaises(ValueError):
                authorship_data([{'id': 'one', 'contributions': [{'id': 'event', 'action': 'added',
                    'at': '2026-11-27T12:00:00Z', 'actor': actor}]}])

    def test_known_orcid_merges_human_identity_without_inventing_one(self):
        actor = {'kind': 'human', 'name': 'A. Researcher', 'orcid': '0000-0002-1825-0097'}
        event = {'id': 'event', 'action': 'added', 'at': '2026-11-27T12:00:00Z', 'actor': actor}
        data = authorship_data([{'id': 'one', 'contributions': [event]}, {'id': 'two', 'contributions': [event]}])
        self.assertEqual(len(data['authors']), 1)
        self.assertEqual(data['authors'][0]['orcid'], actor['orcid'])

    def test_recorded_time_is_independent_of_a_historical_event(self):
        event = {'id': 'event', 'action': 'added', 'at': '2025-01-01T12:00:00Z',
                 'recorded_at': '2026-11-27T12:00:00Z', 'actor': {'kind': 'human', 'name': 'Curator'}}
        link = authorship_data([{'id': 'one', 'contributions': [event]}])['entry_authors'][0]
        self.assertEqual(link['date'], event['at'])
        self.assertEqual(link['recorded_at'], event['recorded_at'])
        del event['recorded_at']
        legacy = authorship_data([{'id': 'one', 'contributions': [event]}])['entry_authors'][0]
        self.assertIsNone(legacy['recorded_at'])

    def test_documented_proposal_credits_source_without_asserting_original_priority(self):
        proposal = self.proposal(); proposal['claim'] = 'documented_proposal'
        data = authorship_data([{'id': 'one', 'attribution': {'original_proposal': proposal}}])
        self.assertEqual({link['role'] for link in data['entry_authors']}, {'literature_proposer'})
        self.assertEqual({author['name'] for author in data['authors']}, set(proposal['authors']))

    def test_flagged_or_uncertain_oldest_paper_receives_no_proposer_credit(self):
        for decision in ('cites_earlier', 'uncertain', 'source_unavailable'):
            for status in ('needs_investigation', 'researched'):
                attribution = {'protocol': 'oldest-paper-priority-1', 'status': status,
                    'priority_check': {'decision': decision}, 'original_proposal': self.proposal()}
                with self.subTest(decision=decision, status=status):
                    data = authorship_data([{'id': 'flagged', 'attribution': attribution}])
                    self.assertEqual(data, {'authors': [], 'entry_authors': []})

    def test_oldest_paper_self_proposal_credits_its_authors(self):
        attribution = {'protocol': 'oldest-paper-priority-1', 'status': 'researched',
            'priority_check': {'decision': 'self_proposed'}, 'original_proposal': self.proposal()}
        data = authorship_data([{'id': 'one', 'attribution': attribution}])
        self.assertEqual(len(data['authors']), 2)
        self.assertEqual({link['role'] for link in data['entry_authors']}, {'original_proposer'})

    def test_v2_oldest_paper_protocol_keeps_positive_and_flagged_gates(self):
        attribution = {'protocol': 'oldest-paper-priority-2', 'status': 'researched',
            'priority_check': {'decision': 'self_proposed'}, 'original_proposal': self.proposal()}
        positive = authorship_data([{'id': 'one', 'attribution': attribution}])
        self.assertEqual({link['role'] for link in positive['entry_authors']}, {'original_proposer'})
        attribution['status'] = 'needs_investigation'
        attribution['priority_check']['decision'] = 'cites_earlier'
        self.assertEqual(authorship_data([{'id': 'one', 'attribution': attribution}]),
                         {'authors': [], 'entry_authors': []})


if __name__ == '__main__':
    unittest.main()

class IndependentReviewTests(unittest.TestCase):
    def test_review_credit_and_stale_binding(self):
        from bsm_atlas.authorship import attach_review, _key
        prior = {'original_proposal': {'authors': ['Prior Author'], 'url': 'https://example.org/a',
                 'date': '2000', 'date_precision': 'year', 'evidence': []}}
        corrected = {'authors': ['Correct Author'], 'url': 'https://example.org/b',
                     'date': '1999', 'date_precision': 'year', 'evidence': []}
        entry = {'id': 'one', 'identity': {'fingerprint': 'fp'}, 'attribution': prior}
        review = {'entry_id': 'one', 'fingerprint': 'fp', 'luna_sha256': _key(prior),
                  'decision': 'corrected', 'proposals': [corrected]}
        attach_review(entry, {'one': review})
        self.assertEqual([a['name'] for a in authorship_data([entry])['authors']], ['Correct Author'])
        review['decision'] = 'rejected'
        self.assertEqual(authorship_data([entry])['authors'], [])
        review['decision'] = 'needs_evidence'
        self.assertEqual(authorship_data([entry])['authors'], [])
        prior['notes'] = 'changed'
        attach_review(entry, {'one': review})
        self.assertNotIn('attribution_review', entry)
        self.assertEqual([a['name'] for a in authorship_data([entry])['authors']], ['Prior Author'])
        review['luna_sha256'] = _key(prior)
        review['fingerprint'] = 'stale'
        attach_review(entry, {'one': review})
        self.assertNotIn('attribution_review', entry)
