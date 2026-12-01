"""Curator withdrawals are narrow and cannot be undone by older approvals."""
from copy import deepcopy
import json
import unittest

from bsm_atlas.catalogue import ROOT, identity, normalize, validate
from bsm_atlas.publication_filter import reviewed_luna_snapshot
from scripts.review_sm_baseline_scope import review


class SMBaselineWithdrawalsTests(unittest.TestCase):
    def fixture(self):
        sm=json.loads((ROOT/'atlas/reference_spectra.json').read_text())['R_SM']['specification']
        higgsless=deepcopy(sm);higgsless['matter']=higgsless['matter'][:-1]
        reduced=deepcopy(sm)
        for row in reduced['matter']:
            if row['lorentz']['irreps']==[['1/2','0']]:row['copies']=1
        family=json.loads((ROOT/'atlas/examples/free-higgs-charge-entry.json').read_text())['specification']
        papers=[{'id':'p1','arxiv':'2501.00001v1','title':'First','authors':'A',
                 'extractor':{'provider':'openai','model':'gpt-6-luna','reasoning':'medium'}},
                {'id':'p2','arxiv':'2501.00002v1','title':'Second','authors':'B',
                 'extractor':{'provider':'openai','model':'gpt-6.1-sol','reasoning':'medium'}}]
        entries=[]
        for key,spec,pids in [('higgsless',higgsless,['p1','p2']),
                ('one-family-neutral-right-handed-neutrino',reduced,['p1']),
                ('full-sm',sm,['p1']),('symbolic',family,['p2'])]:
            entries.append({'id':key,'name':key,'specification':normalize(spec),
                            'references':[{'paper_id':pid} for pid in pids]})
        entries[0]['aliases']=[{'id':'old-higgsless','name':'Old Higgsless'}]
        expected={e['id']:identity(e['specification'])['fingerprint'] for e in entries[:2]}
        models=[{'entry_id':e['id'],'problems':[],'mechanisms':[]} for e in entries]
        links={'schema_version':'atlas-literature-links-1','papers':{
            'p1':{'arxiv':papers[0]['arxiv'],'extractor':papers[0]['extractor'],
                  'models':deepcopy(models[:3]),'model_fingerprints':{
                      e['id']:identity(e['specification'])['fingerprint'] for e in entries[:3]}},
            'p2':{'arxiv':papers[1]['arxiv'],'extractor':papers[1]['extractor'],
                  'models':[deepcopy(models[0]),deepcopy(models[3])]}}}
        registry={'schema_version':'luna-terra-entry-review-1','papers':{'p1':{
            'paper':papers[0],'model':'gpt-6.1-terra','state':'agreement','applied':True,
            'terra':{'fingerprints':[identity(e['specification'])['fingerprint'] for e in entries[:3]]},
            'job':'retained-history'}}}
        baseline={'schema_version':'atlas-literature-baseline-1','entry_fingerprints':dict(expected),
            **{kind:{'assessed':list(expected),'links':{key:{'term':[{'paperId':'p1'}]}
                              for key in expected}} for kind in ('problems','mechanisms')}}
        data={'schema_version':'bsm-atlas-1','papers':papers,'entries':entries}
        validate(data)
        return data,links,registry,baseline,expected

    def test_narrow_removal_preserves_bibliography_families_and_history(self):
        data,links,registry,baseline,expected=self.fixture()
        original=deepcopy((data,links,registry,baseline))
        new,annotations,records,frozen,report=review(data,links,registry,baseline,expected=expected)
        self.assertEqual([e['id'] for e in new['entries']],['full-sm','symbolic'])
        self.assertEqual(new['papers'],data['papers']);validate(new)
        self.assertEqual(new['entries'],data['entries'][2:])
        self.assertNotIn('p2',records['papers'])
        self.assertEqual(records['papers']['p1']['terra'],registry['papers']['p1']['terra'])
        self.assertEqual(len(records['papers']['p1']['manual_exclusions']),4)
        self.assertEqual({r['model']['entry_id'] for r in annotations['papers']['p1']['detached_models']},set(expected))
        self.assertEqual([m['entry_id'] for m in annotations['papers']['p2']['models']],['symbolic'])
        self.assertEqual(frozen['entry_fingerprints'],{})
        for kind in ('problems','mechanisms'):
            self.assertEqual(frozen[kind]['assessed'],[]);self.assertEqual(frozen[kind]['links'],{})
        self.assertEqual(report['superseded_entries']['higgsless'],data['entries'][0])
        self.assertEqual((data,links,registry,baseline),original)

    def test_historical_approvals_cannot_republish_withdrawn_inventories(self):
        data,links,registry,baseline,expected=self.fixture()
        _,_,records,_,_=review(data,links,registry,baseline,expected=expected)
        published,_,_=reviewed_luna_snapshot(data,links,records)
        self.assertEqual([e['id'] for e in published['entries']],['full-sm','symbolic'])

    def test_changed_or_missing_inventory_refuses_the_transaction(self):
        data,links,registry,baseline,expected=self.fixture()
        bad=deepcopy(data);bad['entries'][0]['specification']['matter'][0]['copies']+=1
        with self.assertRaisesRegex(ValueError,'inventory changed'):
            review(bad,links,registry,baseline,expected=expected)
        data['entries']=data['entries'][1:]
        with self.assertRaisesRegex(ValueError,'missing'):
            review(data,links,registry,baseline,expected=expected)


if __name__=='__main__':unittest.main()
