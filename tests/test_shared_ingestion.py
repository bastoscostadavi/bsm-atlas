"""Offline transport, resource, exact-once and canonical-intake regressions."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from bsm_atlas.shared_client import SharedClient, ClientError, server_config
from bsm_atlas.reingest import Governor, GIB, Ledger, extract
from bsm_atlas import joint_harvest as joint
from bsm_atlas.catalogue import write_json


class GovernorTests(unittest.TestCase):
    def sample(self, **changes):
        return dict(ok=True, available_estimate_bytes=6*GIB, rss_bytes=GIB,
                    pressure_level=1, cpu_percent=50, **changes)

    def test_doubles_only_after_actual_completions(self):
        g=Governor(interval=60)
        self.assertEqual(g.update(self.sample(),0,now=0),8)
        self.assertEqual(g.update(self.sample(),0,now=61),8)
        self.assertEqual(g.update(self.sample(),10,now=62),16)
        self.assertEqual(g.update(self.sample(),30,now=124),32)
        self.assertEqual(g.update(self.sample(),70,now=186),64)

    def test_no_gain_reduces_concurrency(self):
        g=Governor(interval=60)
        g.update(self.sample(),0,now=0)
        self.assertEqual(g.update(self.sample(),10,now=60),16)
        self.assertEqual(g.update(self.sample(),20,now=120),8)
        self.assertEqual(g.history[-1]['decision'],'hold_lower_concurrency_no_measured_gain')

    def test_resource_margin_pauses_dispatch_without_cancelling_calls(self):
        g=Governor(interval=60)
        s=self.sample();s['available_estimate_bytes']=GIB
        self.assertEqual(g.update(s,0,now=0),0)
        s=self.sample();s['pressure_level']=4
        self.assertEqual(g.update(s,0,now=1),0)
        s=self.sample();s['rss_bytes']=5*GIB
        self.assertEqual(g.update(s,0,now=2),0)
        self.assertEqual(g.update({'ok':False},0,now=3),0)

    def test_residual_warning_without_current_paging_does_not_idle_workers(self):
        g=Governor(interval=60)
        s=self.sample();s.update(pressure_level=2,swapouts_bytes=10*GIB)
        self.assertEqual(g.update(s,0,now=0),8)
        self.assertEqual(g.update(s,10,now=60),16)
        s['swapouts_bytes']+=GIB
        self.assertEqual(g.update(s,11,now=61),16)
        s['swapouts_bytes']+=GIB
        self.assertEqual(g.update(s,12,now=62),0)

    def test_source_starvation_is_not_mistaken_for_model_capacity(self):
        g=Governor(interval=60)
        g.update(self.sample(),0,now=0)
        self.assertEqual(g.update(self.sample(),10,now=60,supply_limited=True),8)
        self.assertEqual(g.history,[])
        self.assertEqual(g.update(self.sample(),20,now=120),16)

    def test_higher_concurrency_is_reprobed_after_paper_mix_changes(self):
        g=Governor(interval=60)
        g.update(self.sample(),0,now=0)
        g.update(self.sample(),10,now=60)
        self.assertEqual(g.update(self.sample(),20,now=120),8)
        self.assertEqual(g.update(self.sample(),220,now=721),16)

    def test_upper_bound_and_bad_limits(self):
        g=Governor(maximum=12,interval=1)
        g.update(self.sample(),0,now=0)
        self.assertEqual(g.update(self.sample(),8,now=2),12)
        with self.assertRaises(ValueError):Governor(maximum=501)


class LedgerTests(unittest.TestCase):
    def test_resume_preserves_terminal_and_ambiguous_attempts(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'ledger.sqlite';papers=[{'arxiv':'2401.00001v1'},{'arxiv':'2401.00002v1'}]
            l=Ledger(path,papers);self.assertEqual(l.take(2),[0,1]);l.set(papers[0]['arxiv'],'ingested')
            l.set(papers[1]['arxiv'],'running');l.close()
            l=Ledger(path,papers);self.assertEqual(l.take(2),[])
            self.assertEqual(l.unfinished(),[('2401.00002v1','running')]);l.close()


class ClientTests(unittest.TestCase):
    def client(self, response=None, ephemeral=True, tool=False):
        client=object.__new__(SharedClient);client.home=Path('/private/tmp/isolated-atlas-context')
        client.lock=threading.RLock();client.inboxes={};client.count=0
        def request(method, params, timeout=45):
            if method=='thread/start':
                with client.lock:client.count+=1;n=client.count
                return {'thread':{'id':'t'+str(n),'ephemeral':ephemeral,'path':None}}
            if method=='turn/start':
                t=params['threadId'];q=client.inboxes[t]
                q.put(('thread/tokenUsage/updated',{'tokenUsage':{'total':{'inputTokens':11,'outputTokens':2}}}))
                if tool:q.put(('item/completed',{'item':{'type':'commandExecution'}}))
                q.put(('item/completed',{'item':{'type':'agentMessage','phase':'final_answer','text':json.dumps(response or {'paper':t})}}))
                q.put(('turn/completed',{'turn':{'status':'completed'}}))
                return {'turn':{'id':t+'-turn'}}
            return {}
        client.request=Mock(side_effect=request)
        return client

    def test_independent_concurrent_contexts_and_unload(self):
        c=self.client()
        with ThreadPoolExecutor(max_workers=32) as pool:
            replies=list(pool.map(lambda i:c.extract('paper '+str(i),{'type':'object'}),range(64)))
        self.assertEqual(len({r[0]['paper'] for r in replies}),64)
        self.assertEqual(c.inboxes,{})
        self.assertEqual(sum(x.args[0]=='thread/unsubscribe' for x in c.request.call_args_list),64)
        self.assertFalse(any(x.args[0]=='turn/interrupt' for x in c.request.call_args_list))
        self.assertTrue(all(x.kwargs.get('timeout')!=900 for x in c.request.call_args_list))

    def test_refuses_persistent_thread_and_tool_items(self):
        with self.assertRaises(ClientError):self.client(ephemeral=False).extract('x',{})
        c=self.client(tool=True)
        with self.assertRaises(ClientError):c.extract('x',{})
        self.assertTrue(any(x.args[0]=='turn/interrupt' for x in c.request.call_args_list))

    def test_fixed_scientific_settings_and_disabled_tools(self):
        config=server_config();self.assertEqual(config['model'],'gpt-6-luna')
        self.assertEqual(config['model_reasoning_effort'],'medium')
        self.assertEqual(config['forced_login_method'],'chatgpt')
        self.assertFalse(config['features.shell_tool']);self.assertEqual(config['thread_unload_delay_secs'],0)



class ExtractionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.job=self.root/'jobs/2401.00001v1'
        self.paper={'id':'p','arxiv':'2401.00001v1','title':'Test paper','authors':'A. Author'}
        self.body='A full usable source document. '*30
        self.result={'outcome':'skip','reason':'No new fields or complete models',
                     'coverage':'full_text','confidence':'high','uncertainty_reason':'','entries':[]}
        self.definitions=joint.taxonomies()

    def invoke(self, result=None, error=None):
        client=Mock()
        if error:client.extract.side_effect=error
        else:client.extract.return_value=(result or self.result,{'inputTokens':100,'outputTokens':20},json.dumps(result or self.result))
        row=extract(client,self.job,self.paper,self.body,{'arxiv':self.paper['arxiv']},'Instructions',self.definitions,joint.response_schema())
        return row,client

    def test_durable_validated_intake_no_raw_payload_files(self):
        row,c=self.invoke();self.assertEqual(row['state'],'ready')
        self.assertTrue((self.job/'intake.json').is_file())
        self.assertEqual({p.name for p in self.job.iterdir()},{'source.json','state.json','metrics.json','intake.json'})
        source=self.root/'catalogue.json';write_json(source,{'schema_version':'bsm-atlas-1','papers':[],'entries':[]})
        joint.intake(self.root,[row],source);joint.intake(self.root,[row],source)
        self.assertFalse((self.job/'intake.json').exists())
        data=joint.read(source);self.assertEqual(len(data['papers']),1)
        self.assertEqual(data['papers'][0]['extractor']['model'],'gpt-6-luna')
        self.assertEqual(joint.read(self.job/'state.json')['state'],'ingested')

    def test_timeout_never_retries_and_infrastructure_blocks(self):
        row,c=self.invoke(error=TimeoutError('timeout'));self.assertEqual(c.extract.call_count,1)
        self.assertEqual(row['category'],'worker_timeout');self.assertFalse(row['infrastructure'])
        row,c=self.invoke(error=ClientError('quota'));self.assertEqual(c.extract.call_count,1)
        self.assertTrue(row['infrastructure'])

    def test_invalid_math_does_not_create_entry(self):
        bad={**self.result,'entries':[{'id':'bad','name':'bad','specification_json':'{}','assumed_parts': {'coordinates':'specification','gauge_factors':[],'matter':[],'representations':[]}, 'locators':['sec 1'],'problems':[],'mechanisms':[]}], 'outcome':'entries'}
        row,c=self.invoke(result=bad);self.assertEqual(row['state'],'invalid')
        self.assertFalse(row['infrastructure'])

    def test_entries_still_use_exact_canonical_validator(self):
        from tests.catalogue_sample import catalogue_sample
        fixture=catalogue_sample('two-higgs-doublets');spec=fixture['entries'][0]['specification']
        result={**self.result,'outcome':'entries','entries':[{'id':'doublet','name':'A doublet extension',
            'specification_json':json.dumps(spec),'assumed_parts': {'coordinates':'specification','gauge_factors':[],'matter':[],'representations':[]}, 'locators':['Table 1'],'problems':[],'mechanisms':[]}]}
        row,_=self.invoke(result=result)
        expected,_=joint.validate_response(self.paper,result,self.body,self.definitions)
        self.assertEqual(row['entries'],expected);self.assertEqual(row['state'],'ready')


class SourceAccessTests(unittest.TestCase):
    def test_transient_file_retry_preserves_verified_text_and_never_calls_model(self):
        from bsm_atlas import reingest
        with patch.object(reingest,'read_source',side_effect=[ValueError('[Errno 89] Operation canceled'),('same verified text',{'text_sha256':'unchanged'})]) as reader, \
             patch.object(reingest.time,'sleep'),patch.object(reingest,'SharedClient') as client:
            body,p=reingest.prepare_source('2401.00001v1',Path('/retained-corpus'))
            self.assertEqual(body,'same verified text');self.assertEqual(p['text_sha256'],'unchanged')
            self.assertEqual(p['local_read_attempts'],2);self.assertEqual(reader.call_count,2)
            client.assert_not_called()

    def test_does_not_retry_parser_or_integrity_errors(self):
        from bsm_atlas import reingest
        for reason in ('Unbalanced TeX argument','Corpus source hash mismatch','Corpus status: pdf_only'):
            with patch.object(reingest,'read_source',side_effect=ValueError(reason)) as reader:
                with self.assertRaises(ValueError):reingest.prepare_source('2401.00001v1',Path('/corpus'))
                self.assertEqual(reader.call_count,1)

    def test_local_access_retry_is_bounded(self):
        from bsm_atlas import reingest
        with patch.object(reingest,'read_source',side_effect=ValueError('[Errno 60] Operation timed out')) as reader, \
             patch.object(reingest.time,'sleep'):
            with self.assertRaises(ValueError):reingest.prepare_source('2401.00001v1',Path('/corpus'))
            self.assertEqual(reader.call_count,3)


class SchedulerTests(unittest.TestCase):
    def test_complete_resume_and_lost_receipt_never_repeat_calls(self):
        from bsm_atlas import reingest
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            papers=[{'id':'p'+str(i),'arxiv':'2401.0000'+str(i)+'v1','title':'Test','authors':'A'} for i in (1,2)]
            write_json(root/'papers.json',{'papers':papers})
            write_json(root/'catalogue.json',{'schema_version':'bsm-atlas-1','papers':[],'entries':[]})
            client=Mock();answer={'outcome':'skip','reason':'No model','coverage':'full_text','confidence':'high','uncertainty_reason':'','entries':[]}
            client.extract.return_value=(answer,{'inputTokens':10,'outputTokens':3},json.dumps(answer))
            host={'ok':True,'available_estimate_bytes':6*GIB,'rss_bytes':GIB,'pressure_level':1,'cpu_percent':0}
            with patch.object(reingest,'SharedClient',return_value=client),patch.object(reingest,'host_sample',return_value=host), \
                 patch.object(reingest,'read_source',return_value=('A source body. '*30,{})),patch.object(reingest.os,'nice',return_value=10):
                first=reingest.run(root,execute=True,maximum=8)
                self.assertEqual(first['phase'],'completed');self.assertEqual(first['counts'],{'ingested':2})
                self.assertEqual(client.extract.call_count,2)
                second=reingest.run(root,execute=True,maximum=8)
                self.assertEqual(second['phase'],'completed');self.assertEqual(client.extract.call_count,2)
                ledger=Ledger(root/'ledger.sqlite',papers)
                ledger.set(papers[0]['arxiv'],'intake_pending');ledger.close()
                third=reingest.run(root,execute=True,maximum=8)
                self.assertEqual(third['counts'],{'ingested':2});self.assertEqual(client.extract.call_count,2)


if __name__=='__main__':unittest.main()
