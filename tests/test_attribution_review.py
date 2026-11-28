import copy
import unittest
from bsm_atlas.attribution_review import chunks, digest, route, validate_response, review

class ReviewTests(unittest.TestCase):
    def test_chunks_cover_entire_paper(self):
        text = 'abcde' * 100
        self.assertEqual(''.join(chunks(text, 37)), text)

    def test_routes(self):
        self.assertEqual(route({'priority_check':{'decision':'cites_earlier'}}), 'investigate_cited')
        self.assertEqual(route({'priority_check':{'decision':'source_unavailable'}}), 'recover_source')
        self.assertEqual(route({'original_proposal':{'authors':['A']}}), 'verify_credited')
        self.assertEqual(route({}), 'reassess_uncertain')

    def test_grounding_and_metadata(self):
        source = {'source_id':'paper','text':'We propose a singlet.', 'url':'https://arxiv.org/abs/1234.5678','complete':True,
                  'metadata':{'metadata_verified':True,'authors':'Alice Smith, Bob Jones','title':'A paper','date':'2020-01','date_precision':'month'}}
        result = {'decision':'confirmed','evidence':[], 'notes':'', 'proposals':[{'source_id':'paper','authors':['Alice Smith','Bob Jones'],'title':'A paper','date':'2020-01','date_precision':'month','url':source['url'],'evidence':[{'source_id':'paper','locator':'line 1','quote':'We propose a singlet.'}]}]}
        validate_response(copy.deepcopy(result),[source])
        bad = copy.deepcopy(result); bad['proposals'][0]['authors'] = ['Alice Smith']
        with self.assertRaises(ValueError): validate_response(bad,[source])
        bad = copy.deepcopy(result); bad['proposals'][0]['evidence'][0]['quote'] = 'invented'
        with self.assertRaises(ValueError): validate_response(bad,[source])
        bad = copy.deepcopy(source); bad['complete'] = False
        with self.assertRaises(ValueError): validate_response(copy.deepcopy(result),[bad])

    def test_hash_is_canonical(self):
        self.assertEqual(digest({'a':1,'b':2}),digest({'b':2,'a':1}))

class FakeClient:
    def __init__(self): self.calls = 0
    def extract(self, prompt, schema, timeout=900):
        self.calls += 1
        if 'findings' in schema['properties']:
            return {'findings':'no conclusion','evidence':[],'followups':[]}, {}, None
        return {'decision':'needs_evidence','proposals':[],'evidence':[],'notes':'Uncertain','followups':[]}, {}, None

class EndToEndTests(unittest.TestCase):
    def test_every_part_scanned_before_synthesis(self):
        source = {'source_id':'p','text':'x' * 360001,'url':'u','metadata':{},'complete':True}
        luna = {'fingerprint':'a'*64,'priority_check':{'decision':'uncertain'}}
        client = FakeClient()
        record, usage = review({'id':'e'}, luna, [source], client, resolver=lambda *args,**kwargs: [])
        self.assertEqual(client.calls, 4)
        self.assertEqual(record['decision'], 'needs_evidence')
        self.assertEqual(len(usage), 4)

class CitationChainTests(unittest.TestCase):
    text = 'This exact model was first proposed in the cited earlier work.'
    def source(self, name, complete=True):
        return {'source_id':name,'text':self.text if complete else '', 'url':name,'metadata':{},'complete':complete}
    def followup(self, name, target):
        return {'source_id':name,'citation':target,'authors':'','title':'','date':'','url':'','locator':'line 1','quote':self.text}
    def test_scans_transitive_citations(self):
        outer = self
        class Client:
            def __init__(self): self.scanned=[]
            def extract(self,prompt,schema,timeout=900):
                if 'findings' not in schema['properties']:
                    return {'decision':'needs_evidence','proposals':[],'evidence':[],'notes':'','followups':[]},{},None
                import json
                meta = json.loads(prompt.split('SOURCE METADATA:\n')[1].split('\nPART ')[0]); name=meta['source_id']; self.scanned.append(name)
                followups = [outer.followup(name,{'A':'B','B':'C'}[name])] if name in ('A','B') else []
                return {'findings':'','evidence':[],'followups':followups},{},None
        def resolver(citations,known_sources): return [self.source(c['citation']) for c in citations]
        client=Client(); record,_=review({'id':'e'},{'fingerprint':'a'*64},[self.source('A')],client,resolver=resolver)
        self.assertEqual(client.scanned,['A','B','C']); self.assertEqual(record['followups'],[])
    def test_missing_target_and_hop_limit_preserve_gaps(self):
        outer=self
        class Client:
            def extract(self,prompt,schema,timeout=900):
                if 'findings' not in schema['properties']:
                    return {'decision':'confirmed','proposals':[],'evidence':[],'notes':'','followups':[]},{},None
                import json
                name=json.loads(prompt.split('SOURCE METADATA:\n')[1].split('\nPART ')[0])['source_id']
                return {'findings':'','evidence':[],'followups':[outer.followup(name,chr(ord(name)+1))]},{},None
        def resolver(citations,known_sources): return [self.source(c['citation'],c['citation'] != 'C') for c in citations]
        record,_=review({'id':'e'},{'fingerprint':'a'*64},[self.source('A')],Client(),resolver=resolver)
        self.assertEqual(record['decision'],'needs_evidence'); self.assertTrue(record['followups'])
        def all_sources(citations,known_sources): return [self.source(c['citation']) for c in citations]
        record,_=review({'id':'e'},{'fingerprint':'a'*64},[self.source('A')],Client(),resolver=all_sources)
        self.assertEqual(record['decision'],'needs_evidence'); self.assertEqual(record['followups'][0]['followup']['citation'],'E')

class QuotationRecoveryTests(unittest.TestCase):
    def test_bad_ancillary_quote_is_retained_and_scan_continues(self):
        class Client:
            def __init__(self): self.calls=0
            def extract(self,prompt,schema,timeout=900):
                self.calls+=1
                if 'findings' in schema['properties']:
                    return {'findings':'Uncertain','evidence':[{'source_id':'p','locator':'line 1','quote':'fabricated quote'}],'followups':[]},{},None
                return {'decision':'needs_evidence','proposals':[],'evidence':[],'notes':'Uncertain','followups':[]},{},None
        client=Client()
        record,_=review({'id':'e'},{'fingerprint':'a'*64},[{'source_id':'p','text':'a'*180001,'url':'u','metadata':{},'complete':True}],client,resolver=lambda *a,**k:[])
        self.assertEqual(client.calls,3)
        self.assertEqual(len(record['validation_issues']),2)
        self.assertEqual(record['validation_issues'][0]['unvalidated']['quote'],'fabricated quote')
        self.assertEqual(record['decision'],'needs_evidence')

class SynthesisCoverageTests(unittest.TestCase):
    def test_full_text_supplied_or_all_parts_preserved(self):
        class Client:
            def __init__(self): self.synthesis=''; self.parts=0
            def extract(self,prompt,schema,timeout=900):
                if 'findings' in schema['properties']:
                    self.parts+=1
                    return {'findings':'scanned','evidence':[],'followups':[]},{},None
                self.synthesis=prompt
                return {'decision':'needs_evidence','proposals':[],'evidence':[],'notes':'','followups':[]},{},None
        for length,expected in [(100,'complete_sources'),(1_100_000,'findings_only')]:
            client=Client(); source={'source_id':'p','text':'x'*length,'url':'u','metadata':{},'complete':True}
            record,_=review({'id':'e'},{'fingerprint':'a'*64},[source],client,resolver=lambda *a,**k:[])
            self.assertEqual(record['synthesis_mode'],expected)
            self.assertEqual(client.parts,len(chunks(source['text'])))
            if expected=='complete_sources': self.assertIn('BEGIN COMPLETE PRIMARY SOURCE p',client.synthesis)
            else: self.assertTrue(record['followups']); self.assertIn('proof uncertainty',client.synthesis)

class RouteFilterTests(unittest.TestCase):
    def test_excluded_credited_never_looks_up_sources(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from bsm_atlas.attribution_review import run
        source={'entries':[{'id':x} for x in ('credited','cited','uncertain','recovered')]}
        records={
            'credited':{'fingerprint':'a'*64,'original_proposal':{'authors':['A']}},
            'cited':{'fingerprint':'b'*64,'priority_check':{'decision':'cites_earlier'}},
            'uncertain':{'fingerprint':'c'*64,'priority_check':{'decision':'uncertain'}},
            'recovered':{'fingerprint':'d'*64,'priority_check':{'decision':'source_unavailable'}},
        }
        visited=[]
        def provider(entry,luna): visited.append(entry['id']); return []
        class Client:
            def __init__(self,*args,**kwargs): pass
            def close(self): pass
        with tempfile.TemporaryDirectory() as tmp, patch('shutil.which',return_value='codex'), patch('bsm_atlas.shared_client.SharedClient',Client):
            root=Path(tmp)
            run(source,records,root/'reviews.json',root/'output',workers=1,source_provider=provider,route_filter=['investigate_cited','reassess_uncertain','recover_source'])
            import json
            status=json.loads((root/'output/status.json').read_text())
            self.assertEqual(set(visited),{'cited','uncertain','recovered'})
            self.assertEqual(status['source_entries'],4)
            self.assertEqual(status['selected_entries'],3)
            self.assertEqual(status['queued_remaining'],0)

class DecisionNormalizationTests(unittest.TestCase):
    def test_normalizes_only_after_validating_proposal(self):
        from bsm_atlas.attribution_review import normalize_confirmed
        proposal={'authors':['A'],'url':'u','date':'2020','date_precision':'year'}
        result={'decision':'confirmed','proposals':[proposal]}
        self.assertEqual(normalize_confirmed(copy.deepcopy(result),{'original_proposal':proposal})['decision'],'confirmed')
        changed=normalize_confirmed(copy.deepcopy(result),{'original_proposal':None})
        self.assertEqual(changed['decision'],'corrected'); self.assertEqual(changed['model_decision'],'confirmed')
        changed=normalize_confirmed(copy.deepcopy(result),{'original_proposal':{**proposal,'date':'2019'}})
        self.assertEqual(changed['decision'],'corrected')
        with self.assertRaises(ValueError): validate_response({'decision':'confirmed','proposals':[proposal],'evidence':[]},[])

class KnownCitationTests(unittest.TestCase):
    def test_queued_and_circular_sources_do_not_create_gaps(self):
        import json
        sentence='The exact model was introduced earlier in the cited primary work.'
        def source(name): return {'source_id':name,'text':sentence,'url':name,'metadata':{},'complete':True}
        def citation(name,target): return {'source_id':name,'citation':target,'authors':'','title':'','date':'','url':target,'locator':'line 1','quote':sentence}
        class Client:
            def __init__(self): self.seen=[]
            def extract(self,prompt,schema,timeout=900):
                if 'findings' not in schema['properties']: return {'decision':'needs_evidence','proposals':[],'evidence':[],'notes':'','followups':[]},{},None
                name=json.loads(prompt.split('SOURCE METADATA:\n')[1].split('\nPART ')[0])['source_id']; self.seen.append(name)
                return {'findings':'','evidence':[],'followups':[citation(name,'B' if name=='A' else 'A')]},{},None
        called=[]
        def resolver(citations,known_sources): called.extend(citations); return []
        client=Client(); record,_=review({'id':'e'},{'fingerprint':'a'*64},[source('A'),source('B')],client,resolver=resolver)
        self.assertEqual(client.seen,['A','B']); self.assertEqual(called,[]); self.assertEqual(record['followups'],[])

    def test_unknown_missing_citation_remains_gap(self):
        import json
        sentence='The exact model was introduced earlier in the cited primary work.'
        class Client:
            def extract(self,prompt,schema,timeout=900):
                if 'findings' not in schema['properties']: return {'decision':'needs_evidence','proposals':[],'evidence':[],'notes':'','followups':[]},{},None
                return {'findings':'','evidence':[],'followups':[{'source_id':'A','citation':'C','authors':'','title':'','date':'','url':'C','locator':'line 1','quote':sentence}]},{},None
        source={'source_id':'A','text':sentence,'url':'A','metadata':{},'complete':True}
        record,_=review({'id':'e'},{'fingerprint':'a'*64},[source],Client(),resolver=lambda *a,**k:[])
        self.assertTrue(record['followups']); self.assertEqual(record['followups'][0]['reason'],'citation unresolved')
