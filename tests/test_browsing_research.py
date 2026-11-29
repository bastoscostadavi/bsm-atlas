import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from hashlib import sha256

from bsm_atlas.browsing_research import run, validate_result
from bsm_atlas.shared_client import ClientError


def result(id='one'):
    return {'schema_version':'bsm-atlas-browsing-attribution-result-1',
        'entry_id':id,'fingerprint':'a'*64,'model':'gpt-6.1-terra',
        'decision':'needs_evidence','proposals':[],'sources':[],
        'inventory_match':{'matches':None},'browsing_log':[{'query':'primary source'}]}


class ResearchTests(unittest.TestCase):
    def test_requires_actual_transport_browsing_and_exact_identity(self):
        entry={'entry_id':'one','fingerprint':'a'*64}
        with self.assertRaises(ValueError):validate_result(result(),entry,[])
        with self.assertRaises(ValueError):validate_result(result('other'),entry,[{'type':'webSearch'}])
        self.assertEqual(validate_result(result(),entry,[{'type':'webSearch'}])['decision'],'needs_evidence')

    def test_documented_use_cannot_create_proposer_credit(self):
        r=result();r.update(decision='documented_use',proposals=[{'authors':['Someone']}])
        with self.assertRaises(ValueError):validate_result(r,{'entry_id':'one','fingerprint':'a'*64},[{}])

    def test_documented_uses_still_require_bound_source_evidence(self):
        r=result();r['decision']='documented_use';r['sources']=[{'source_id':'paper'}]
        r['documented_uses']=[{'source_id':'paper','evidence':[{'source_id':'other','locator':'Section 1','quote':'Exact text'}]}]
        with self.assertRaises(ValueError):validate_result(r,{'entry_id':'one','fingerprint':'a'*64},[{}])
        r['documented_uses'][0]['evidence'][0]['source_id']='paper'
        self.assertEqual(validate_result(r,{'entry_id':'one','fingerprint':'a'*64},[{}])['proposals'],[])

    def prepare(self, temp, ids):
        p=Path(temp);source=p/'source.json';source.write_text('{}')
        (p/'entries').mkdir();(p/'results').mkdir()
        entries=[]
        for id in ids:
            pack='entries/'+id+'.json';(p/pack).write_text(json.dumps({'entry':{'id':id},'first_pass':{}}))
            entries.append({'entry_id':id,'fingerprint':'a'*64,'pack':pack})
        (p/'manifest.json').write_text(json.dumps({'model':'gpt-6.1-terra','independent_verification':False,
            'source_sha256':sha256(source.read_bytes()).hexdigest(),'entries':entries}))
        (p/'PROTOCOL.md').write_text('Read primary text');(p/'matching-guidance.txt').write_text('Exact inventory')
        return p,source

    def test_resume_skips_checkpoint_and_keeps_native_browsing_receipt(self):
        seen=[]
        class Client:
            def __init__(self,*args,**kwargs):self.options=kwargs;self.assert_live=kwargs['browsing']
            def extract(self,prompt,schema,timeout,tool_log):
                packet=json.loads(prompt.split('ENTRY PACKET:\n')[1].split('\nRETAINED LOCAL')[0])
                id=packet['entry']['id'];seen.append(id);tool_log.append({'type':'webSearch','action':{'type':'search','query':'primary source'}})
                return result(id),{},'{}'
            def close(self):pass
        with tempfile.TemporaryDirectory() as temp:
            p,source=self.prepare(temp,['one','two'])
            (p/'results/one.json').write_text(json.dumps(result()))
            with patch('bsm_atlas.browsing_research.SOURCE',source),patch('bsm_atlas.browsing_research.SharedClient',Client),patch('bsm_atlas.browsing_research.shutil.which',return_value='/codex'):
                run(p,workers=1)
            self.assertEqual(seen,['two'])
            status=json.loads((p/'status.json').read_text());self.assertEqual(status['state'],'complete')
            receipt=json.loads((p/'receipts/two.json').read_text())
            self.assertEqual(receipt['transport_browsing_log'][0]['action']['type'],'search')
            self.assertFalse(receipt['independent_verification'])

    def test_three_transport_failures_stop_new_dispatch_without_false_results(self):
        class Client:
            def __init__(self,*args,**kwargs):pass
            def extract(self,*args,**kwargs):raise ClientError('Transport unavailable')
            def close(self):pass
        with tempfile.TemporaryDirectory() as temp:
            p,source=self.prepare(temp,['one','two','three','four'])
            with patch('bsm_atlas.browsing_research.SOURCE',source),patch('bsm_atlas.browsing_research.SharedClient',Client),patch('bsm_atlas.browsing_research.shutil.which',return_value='/codex'):
                run(p,workers=1)
            status=json.loads((p/'status.json').read_text())
            self.assertEqual(status['state'],'stopped');self.assertEqual(status['failed'],3)
            self.assertEqual(list((p/'results').glob('*.json')),[])
            self.assertFalse((p/'errors/four.json').exists())

    def test_chain_mode_requires_trace_and_records_it(self):
        class Client:
            def __init__(self,*args,**kwargs):pass
            def extract(self,prompt,schema,timeout,tool_log):
                if 'citation_chain' not in schema['required']:
                    raise AssertionError('Origin trace missing from response contract')
                packet=json.loads(prompt.split('ENTRY PACKET:\n')[1].split('\nRETAINED LOCAL')[0])
                id=packet['entry']['id'];r=result(id)
                tool_log.append({'type':'webSearch'})
                if id=='valid':
                    r.update(sources=[{'source_id':'p'}],terminal_reason='Primary copy inaccessible',
                        citation_chain=[dict(source_id='p',url='https://example.org/p',title='Primary',
                            status='unavailable',relation='linked_start',next_source_id='',
                            next_citation='',next_url='',locator='Archive landing page',
                            origin_summary='The full text could not be read.')])
                return r,{},'{}'
            def close(self):pass
        with tempfile.TemporaryDirectory() as temp:
            p,source=self.prepare(temp,['valid','missing'])
            manifest=json.loads((p/'manifest.json').read_text());manifest['research_mode']='citation_chain'
            (p/'manifest.json').write_text(json.dumps(manifest))
            with patch('bsm_atlas.browsing_research.SOURCE',source),patch('bsm_atlas.browsing_research.SharedClient',Client),patch('bsm_atlas.browsing_research.shutil.which',return_value='/codex'):
                run(p,workers=1)
            saved=json.loads((p/'results/valid.json').read_text())
            self.assertEqual(saved['citation_chain'][0]['source_id'],'p')
            self.assertFalse((p/'results/missing.json').exists())
            self.assertIn('citation_chain',json.loads((p/'errors/missing.json').read_text())['error'])
            self.assertEqual(json.loads((p/'receipts/valid.json').read_text())['research_mode'],'citation_chain')
