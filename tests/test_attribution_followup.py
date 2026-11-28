import unittest
import tempfile
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
from bsm_atlas.attribution_followup import _select, _gap, review_sources, ARXIV, resolve_followups


class FollowupTests(unittest.TestCase):
    def test_reference_disambiguates_same_authors_and_year(self):
        def hit(volume, page):
            return {'id':volume, 'metadata':{'authors':[{'full_name':'Mukhopadhyaya, B.'},{'full_name':'Nandi, S.'}], 'publication_info':[{'year':1991,'journal_volume':volume,'page_start':page}]}}
        citation={'authors':'B. Mukhopadhyaya and S. Nandi','date':'1991','bibliography':'Phys. Rev. Lett. 66, 285 (1991)'}
        chosen = _select(citation,[hit('66','285'),hit('266','112')])
        self.assertEqual(chosen['id'],'66')

    def test_placeholder_title_does_not_block_reference_match(self):
        hit = {'id':'415485', 'metadata':{'titles':[{'title':'A real title'}],
               'authors':[{'full_name':'Chang, Chia-Hung V.'},{'full_name':'Chang, Darwin'},{'full_name':'Keung, Wai-Yee'}],
               'publication_info':[{'year':1996,'journal_volume':'54','page_start':'7051'}]}}
        citation = {'authors':'C.-H. V. Chang, D. Chang, and W.-Y. Keung',
                    'date':'1996', 'title':'Not supplied', 'citation':'Phys. Rev. D54, 7051 (1996)'}
        self.assertEqual(_select(citation,[hit])['id'], '415485')

    def test_corrupt_cached_text_is_replaced(self):
        source = {'source_id':'verified','text':'original text','complete':True,
                  'provenance':{'text_sha256':sha256(b'original text').hexdigest()},'metadata':{},'url':''}
        with tempfile.TemporaryDirectory() as temp, patch('bsm_atlas.attribution_followup.CACHE',Path(temp)), patch('bsm_atlas.attribution_followup._resolve',return_value=source) as resolve:
            resolve_followups([{'citation':'test'}])
            cache = next(Path(temp).glob('*.json'))
            row = __import__('json').loads(cache.read_text()); row['text'] = 'corrupted'; cache.write_text(__import__('json').dumps(row))
            result = resolve_followups([{'citation':'test'}])
            self.assertEqual(result[0]['text'], 'original text')
            self.assertEqual(resolve.call_count, 2)

    def test_legacy_id_from_url(self):
        self.assertEqual(ARXIV.search('https://arxiv.org/abs/hep-ph/0308282').group(), 'hep-ph/0308282')

    def test_missing_source_is_explicit(self):
        row = _gap({'citation':'MN'},'unavailable')
        self.assertFalse(row['complete'])
        self.assertEqual(row['text'],'')
        self.assertEqual(row['metadata']['error'],'unavailable')

    def test_review_includes_bibliography_details(self):
        paper={'source_id':'old','complete':True,'text':r'\bibitem{MN} Phys Rev Lett 66, 285 (1991).\bibitem{other}', 'provenance':{},'metadata':{},'url':''}
        luna={'earliest_linked_papers':[{'arxiv':'hep-ph/9409227v1'}], 'priority_check':{'earlier_proposals':[{'citation':'MN'}]}}
        with patch('bsm_atlas.attribution_followup._from_arxiv',return_value=paper), patch('bsm_atlas.attribution_followup.resolve_followups',return_value=[]) as follow:
            review_sources({},luna)
        self.assertIn('66, 285',follow.call_args.args[0][0]['bibliography'])

if __name__ == '__main__': unittest.main()
