import unittest
import tempfile
import json
from urllib.parse import urlparse, parse_qs
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
from bsm_atlas.attribution_followup import (_select, _gap, review_sources, ARXIV,
    resolve_followups, citation_bibliography, _metadata_query, _resolve,
    _crossref_doi, _doi_value)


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

    def test_metadata_query_filters_large_fields_without_truncating_authors(self):
        authors = [{'full_name':f'Author {i}'} for i in range(2000)]
        data = json.dumps({'hits':{'total':1,'hits':[{'metadata':{'authors':authors}}]}}).encode()
        with patch('bsm_atlas.attribution_followup._download',return_value=(data,'https://inspirehep.net/api/literature')) as download:
            hits, _ = _metadata_query('arxiv:0806.4297')
        params = parse_qs(urlparse(download.call_args.args[0]).query)
        self.assertIn('authors.full_name',params['fields'][0])
        self.assertNotIn('references',params['fields'][0])
        self.assertEqual(len(hits[0]['metadata']['authors']),2000)
        self.assertEqual(download.call_args.args[1],2_000_000)

    def test_missing_tex_retains_known_arxiv_and_fetches_exact_version_pdf(self):
        hit = {'id':'123','metadata':{'titles':[{'title':'Primary work'}],
            'authors':[{'full_name':'Doe, Jane'}], 'earliest_date':'2008-06-26',
            'arxiv_eprints':[{'value':'0806.4297'}]}}
        with patch('bsm_atlas.attribution_followup.prepared_source',side_effect=ValueError('missing local TeX')), \
             patch('bsm_atlas.attribution_followup._catalogue_metadata',return_value=None), \
             patch('bsm_atlas.attribution_followup._metadata_query',return_value=([hit],{'url':'metadata'})) as query, \
             patch('bsm_atlas.attribution_followup._pdf',return_value={'complete':True}) as pdf:
            self.assertTrue(_resolve({'bibliography':'arXiv:0806.4297'})['complete'])
        query.assert_called_once_with('arxiv:"0806.4297"')
        pdf.assert_called_once()
        self.assertEqual(pdf.call_args.args[0],'https://arxiv.org/pdf/0806.4297v1')
        self.assertEqual(pdf.call_args.args[1]['authors'],'Doe, Jane')
        self.assertTrue(pdf.call_args.args[1]['metadata_verified'])

    def test_local_text_reused_when_metadata_is_verified_later(self):
        hit = {'id':'123','metadata':{'authors':[{'full_name':'Doe, Jane'}],
            'arxiv_eprints':[{'value':'0806.4297'}]}}
        local = {'complete':True,'text':'retained full text','metadata':{'metadata_verified':False},'provenance':{}}
        with patch('bsm_atlas.attribution_followup._from_arxiv',return_value=local) as source, \
             patch('bsm_atlas.attribution_followup._metadata_query',return_value=([hit],{})), \
             patch('bsm_atlas.attribution_followup._pdf') as pdf:
            result = _resolve({'url':'https://arxiv.org/abs/0806.4297v2'})
        self.assertEqual(result['text'],'retained full text')
        self.assertTrue(result['metadata']['metadata_verified'])
        source.assert_called_once(); pdf.assert_not_called()

    def test_optional_bibliography_labels_numeric_refs_and_duplicate_ambiguity(self):
        text = r'\bibitem[Doe(1991)]{Doe91} Doe 66, 285 (1991).\bibitem{Other} Other.'
        for label in ('Doe91','Ref. [1]','Doe(1991)','see Doe91'):
            self.assertIn('66, 285',citation_bibliography({'citation':label},text)['bibliography'])
        conflict = text + r'\bibitem{Doe91} A different work.'
        for label in ('Doe91','Ref. [1]','Doe(1991)'):
            self.assertNotIn('bibliography',citation_bibliography({'citation':label},conflict))
        boundary = '\\bibitem{Doe91} A work.\nSOURCE BIBLIOGRAPHY unused.bib\nUnrelated data'
        self.assertNotIn('Unrelated',citation_bibliography({'citation':'Doe91'},boundary)['bibliography'])

    def test_crossref_requires_unique_exact_bibliographic_facts(self):
        citation = {'bibliography':r'\bibitem{Doe} J. Doe, Phys. Rev. 66, 285 (1991).'}
        candidate = {'DOI':'10.1234/test','author':[{'family':'Doe'}],
            'published':{'date-parts':[[1991]]},'volume':'66','page':'285-290','score':100}
        def response(items): return (json.dumps({'message':{'items':items}}).encode(),'https://api.crossref.org/works')
        with patch('bsm_atlas.attribution_followup._download',return_value=response([candidate])):
            self.assertEqual(_crossref_doi(citation)[0],'10.1234/test')
        for items in ([dict(candidate,volume='99')], [candidate,dict(candidate,DOI='10.1234/other')]):
            with patch('bsm_atlas.attribution_followup._download',return_value=response(items)):
                with self.assertRaises(ValueError): _crossref_doi(citation)
        with patch('bsm_atlas.attribution_followup._download') as download:
            with self.assertRaises(ValueError):
                _crossref_doi({'bibliography':citation['bibliography']+'; Doe, 68, 100 (1991).'})
            download.assert_not_called()

    def test_doi_parentheses_preserve_identifier_but_trim_citation_wrapper(self):
        self.assertEqual(_doi_value('10.1016/0550-3213(85)90325-6).'),'10.1016/0550-3213(85)90325-6')
        self.assertEqual(_doi_value('10.1234/test(foo)'),'10.1234/test(foo)')

    def test_printed_bibliography_doi_is_bound_to_verified_primary_source(self):
        citation = {'bibliography':'J. Doe, Physical Review 66, 285 (1991).'}
        hit = {'id':'123','metadata':{'authors':[{'full_name':'Doe, Jane'}],
            'dois':[{'value':'10.1234/test'}], 'arxiv_eprints':[{'value':'hep-ph/9101001'}]}}
        with patch('bsm_atlas.attribution_followup._crossref_doi',return_value=('10.1234/test',{'sha256':'lookup'})), \
             patch('bsm_atlas.attribution_followup._metadata_query',return_value=([hit],{'sha256':'verified'})) as query, \
             patch('bsm_atlas.attribution_followup._from_arxiv',return_value={'complete':True}) as source:
            self.assertTrue(_resolve(citation)['complete'])
        query.assert_called_once_with('doi:"10.1234/test"')
        self.assertTrue(source.call_args.args[1]['metadata_verified'])
        self.assertEqual(source.call_args.args[2]['crossref_citation_lookup']['sha256'],'lookup')

    def test_old_failed_cache_does_not_poison_new_policy(self):
        citation = {'citation':'test'}
        with tempfile.TemporaryDirectory() as temp, patch('bsm_atlas.attribution_followup.CACHE',Path(temp)), \
             patch('bsm_atlas.attribution_followup._resolve',return_value=_gap(citation,'new outcome')) as resolve:
            old = sha256(('primary-resolver-2'+json.dumps(citation,sort_keys=True,ensure_ascii=False)).encode()).hexdigest()
            (Path(temp)/(old+'.json')).write_text(json.dumps(_gap(citation,'old failure')))
            self.assertEqual(resolve_followups([citation])[0]['metadata']['error'],'new outcome')
            resolve.assert_called_once()

if __name__ == '__main__': unittest.main()
