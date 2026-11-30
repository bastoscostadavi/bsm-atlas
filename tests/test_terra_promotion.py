from copy import deepcopy
import json
import unittest
from bsm_atlas.catalogue import ROOT,normalize,identity,validate
from bsm_atlas.terra_promotion import merge_catalogues
from bsm_atlas.publication_filter import reviewed_luna_snapshot

class PromotionTests(unittest.TestCase):
 def setUp(self):
  self.spec=normalize(json.loads((ROOT/'atlas/examples/two-higgs-doublets.json').read_text()))
  self.paper={'id':'old-paper','arxiv':'2401.00001v1','title':'Paper','authors':'A','extractor':{'provider':'openai','model':'gpt-6-luna','reasoning':'high'}}
  self.old={'id':'stable-model','name':'Stable model','specification':self.spec,'references':[{'paper_id':'old-paper','locators':['Old table']}]}
  self.base={'schema_version':'bsm-atlas-1','papers':[self.paper],'entries':[self.old]}
  self.newpaper={**deepcopy(self.paper),'id':'new-paper'}
  self.new={**deepcopy(self.old),'id':'new-model','name':'New name','references':[{'paper_id':'new-paper','locators':['New table']}]}
  self.newcat={'schema_version':'bsm-atlas-1','papers':[self.newpaper],'entries':[self.new]}
  self.links={'schema_version':'atlas-literature-links-1','papers':{}}
  self.reviews={'schema_version':'luna-terra-entry-review-1','papers':{}}
 def registry(self,state='agreement',applied=True):
  return {'schema_version':'luna-terra-entry-review-1','papers':{'new-paper':{'paper':self.newpaper,'model':'gpt-6.1-terra','state':state,'applied':applied,'terra':{'fingerprints':[identity(self.new['specification'])['fingerprint']]}}}}
 def merge(self,**kw):return merge_catalogues(self.base,kw.get('base_links',self.links),kw.get('base_reviews',self.reviews),self.newcat,kw.get('new_links',self.links),kw.get('new_reviews',self.registry()))
 def test_identical_inventory_retains_existing_ids_and_new_source_evidence(self):
  before=deepcopy((self.base,self.newcat));cat,links,reg,report=self.merge()
  self.assertEqual(cat['entries'][0]['id'],'stable-model');self.assertEqual(cat['entries'][0]['references'],[{'paper_id':'old-paper','locators':['New table']}]);self.assertIn({'id':'new-model','name':'New name'},cat['entries'][0]['aliases']);self.assertEqual(len(cat['papers']),1);self.assertEqual((self.base,self.newcat),before);self.assertEqual(reg['papers']['old-paper']['paper']['id'],'old-paper');validate(cat)
 def test_correction_removes_stale_support_but_preserves_other_paper(self):
  other={**self.paper,'id':'independent','arxiv':'2401.00002v1'};self.base['papers'].append(other);self.old['references'].append({'paper_id':'independent'});self.new['specification']['matter'][-1]['copies']+=1
  cat,_,_,_=self.merge(new_reviews=self.registry('disagreement'));old=next(e for e in cat['entries'] if e['id']=='stable-model');self.assertEqual(old['references'],[{'paper_id':'independent'}]);self.assertEqual(len(cat['entries']),2);validate(cat)
 def test_changed_inventory_never_reuses_a_withdrawn_url(self):
  self.new['id']='stable-model';self.new['specification']['matter'][-1]['copies']+=1
  cat,_,_,_=self.merge(new_reviews=self.registry('disagreement'));self.assertEqual(len(cat['entries']),1);self.assertNotEqual(cat['entries'][0]['id'],'stable-model');self.assertTrue(cat['entries'][0]['id'].startswith('stable-model-'));validate(cat)
 def test_luna_annotations_follow_only_identical_inventory(self):
  receipt={'arxiv':self.paper['arxiv'],'extractor':self.paper['extractor'],'models':[{'entry_id':'new-model','problems':[],'mechanisms':[]}]};newlinks={'schema_version':'atlas-literature-links-1','papers':{'new-paper':receipt}}
  _,links,_,_=self.merge(new_links=newlinks);self.assertEqual(links['papers']['old-paper']['models'][0]['entry_id'],'stable-model');self.assertEqual(links['papers']['old-paper']['extractor'],self.paper['extractor'])
 def test_manual_withdrawals_survive_latest_approval(self):
  fp=identity(self.spec)['fingerprint'];oldreg={'schema_version':'luna-terra-entry-review-1','papers':{'old-paper':{'manual_exclusions':[{'fingerprint':fp,'reason':'User withdrawal'}]}}}
  cat,links,reg,_=self.merge(base_reviews=oldreg);filtered,_,_=reviewed_luna_snapshot(cat,links,reg);self.assertEqual(filtered['entries'],[])
 def test_unresolved_luna_stays_local_but_conclusive_recovery_publishes(self):
  for state,applied,expected in [('unresolved',False,0),('recovered',True,1)]:
   cat,links,reg,_=self.merge(new_reviews=self.registry(state,applied));filtered,_,_=reviewed_luna_snapshot(cat,links,reg);self.assertEqual(len(filtered['entries']),expected)
 def test_versions_are_not_merged(self):
  self.newpaper['arxiv']='2401.00001v2';cat,_,_,_=self.merge();self.assertEqual(len(cat['papers']),2);self.assertEqual(len(cat['entries']),1);self.assertEqual(len(cat['entries'][0]['references']),2);validate(cat)
 def test_independent_annotation_producer_is_not_relabelled_luna(self):
  producer={'provider':'openai','model':'gpt-6.1-sol','reasoning':'medium'};oldlinks={'schema_version':'atlas-literature-links-1','papers':{'old-paper':{'arxiv':self.paper['arxiv'],'extractor':producer,'models':[{'entry_id':'stable-model','problems':[],'mechanisms':[]}]}}}
  self.new['specification']['matter'][-1]['copies']+=1
  _,links,_,_=self.merge(base_links=oldlinks,new_reviews=self.registry('disagreement'));receipt=links['papers']['old-paper'];self.assertEqual(receipt['extractor'],producer);self.assertEqual(receipt['models'],[]);self.assertEqual(len(receipt['detached_models']),1)
if __name__=='__main__':unittest.main()
