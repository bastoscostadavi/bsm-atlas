"""Isolated model transport and explicit worker-model selection."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock

from bsm_atlas.shared_client import SharedClient, ClientError, server_config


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
                if tool:q.put(('item/completed',{'item':{'type':tool if isinstance(tool,str) else 'commandExecution','action':{'type':'search','query':'primary paper'}}}))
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

    def test_explicit_terra_model_does_not_fall_back_to_luna(self):
        self.assertEqual(server_config(model='gpt-6.1-terra')['model'], 'gpt-6.1-terra')
        client = self.client()
        client.model = 'gpt-6.1-terra'
        client.extract('Independent source review', {'type': 'object'})
        for call in client.request.call_args_list:
            if call.args[0] in ('thread/start', 'turn/start'):
                self.assertEqual(call.args[1]['model'], 'gpt-6.1-terra')

    def test_live_browsing_is_opt_in_and_preserves_tool_receipts(self):
        self.assertEqual(server_config()['web_search'],'disabled')
        config=server_config(model='gpt-6.1-terra',browsing=True)
        self.assertEqual(config['web_search'],'live')
        self.assertFalse(config['features.shell_tool'])
        client=self.client(tool='webSearch');client.browsing=True;log=[]
        client.extract('Research',{},tool_log=log)
        self.assertEqual(log[0]['action']['query'],'primary paper')
        with self.assertRaises(ClientError):self.client(tool='webSearch').extract('Research',{})
        client=self.client(tool='commandExecution');client.browsing=True
        with self.assertRaises(ClientError):client.extract('Research',{})


if __name__ == '__main__':
    unittest.main()
