"""Equivalent SM inventories cannot enter or reappear through older approvals."""
from copy import deepcopy
import json
import unittest

from bsm_atlas.atlas_scope import standard_model_only
from bsm_atlas.catalogue import ROOT, IncompleteContent, identity, ingest, normalize, validate
from bsm_atlas.publication_filter import reviewed_luna_snapshot
from scripts.review_sm_only import review


class SMOnlyScopeTests(unittest.TestCase):
    def setUp(self):
        self.sm = deepcopy(json.loads((ROOT/'atlas/reference_spectra.json').read_text())['R_SM']['specification'])
        self.extension = deepcopy(self.sm)
        self.extension['matter'].append({'lorentz': {'dimension': 4, 'scheme': 'jL_jR', 'irreps': [['0','0']]},
            'copies': 1, 'reality': 'real_module', 'gauge_representations': {
                'colour': {'dynkin': [0,0]}, 'weak_L': {'dynkin': [0]}, 'hypercharge': {'charge': '0'}}})
        self.paper = {'id':'p','arxiv':'2501.00001v1','title':'A paper with SM and BSM descriptions','authors':'A',
                      'extractor':{'provider':'openai','model':'gpt-6-luna','reasoning':'medium'}}
        self.sm_entry = {'id':'gravity-name','name':'Conformal or gravitational modification',
                         'specification':normalize(self.sm),'references':[{'paper_id':'p'}],
                         'aliases':[{'id':'sm-alias','name':'Another interaction-based name'}]}
        self.bsm_entry = {'id':'extension','name':'Standard Model',
                         'specification':normalize(self.extension),'references':[{'paper_id':'p'}]}
        self.data = {'schema_version':'bsm-atlas-1','papers':[self.paper],'entries':[self.sm_entry,self.bsm_entry]}
        self.links = {'schema_version':'atlas-literature-links-1','papers':{'p':{
            'arxiv':self.paper['arxiv'],'extractor':self.paper['extractor'],
            'models':[{'entry_id':e['id'],'problems':[],'mechanisms':[]} for e in self.data['entries']],
            'model_fingerprints':{e['id']:identity(e['specification'])['fingerprint'] for e in self.data['entries']}}}}
        self.registry = {'schema_version':'luna-terra-entry-review-1','papers':{'p':{
            'paper':self.paper,'model':'gpt-6.1-terra','state':'agreement','applied':True,
            'terra':{'fingerprints':[identity(e['specification'])['fingerprint'] for e in self.data['entries']]}}}}

    def test_names_rescaling_factor_labels_and_global_colour_conventions_do_not_evade_rejection(self):
        variant=deepcopy(self.sm)
        for row in variant['matter']:
            row['gauge_representations']['colour']['dynkin'].reverse()
            row['gauge_representations']['hypercharge']['charge']=str(-5*int(row['gauge_representations']['hypercharge']['charge']))
        # Split and reorder identical rows, and rename/reorder gauge columns.
        split=variant['matter'].pop(0);split['copies']=1
        variant['matter'].extend([deepcopy(split),deepcopy(split),deepcopy(split)])
        for factor in variant['gauge_factors']:
            old=factor['id'];factor['id']='renamed_'+old
            for row in variant['matter']:row['gauge_representations'][factor['id']]=row['gauge_representations'].pop(old)
        variant['gauge_factors'].reverse();variant['matter'].reverse()
        self.assertTrue(standard_model_only(variant))
        candidate={**self.sm_entry,'specification':variant}
        original=deepcopy(self.data)
        with self.assertRaisesRegex(IncompleteContent,'Unextended Standard Model'):
            ingest(self.data,candidate)
        self.assertEqual(self.data,original)

    def test_actual_added_field_is_admitted_even_when_its_name_says_sm(self):
        self.assertFalse(standard_model_only(self.extension))
        result,target=ingest({**self.data,'entries':[]},self.bsm_entry)
        self.assertEqual(target,'extension');self.assertEqual(len(result['entries']),1)

    def test_symbolic_families_are_not_rejected_for_containing_an_sm_point(self):
        family=deepcopy(self.sm);family['schema_version']='field-content-3'
        family['parameters']={'z1':{'domain':'integer'}}
        for row in family['matter']:
            if row['lorentz']['irreps']==[['0','0']]:row['gauge_representations']['hypercharge']['charge']='3*z1'
        self.assertFalse(standard_model_only(family))
        constant=deepcopy(family)
        for row in constant['matter']:
            if row['lorentz']['irreps']==[['0','0']]:row['gauge_representations']['hypercharge']['charge']='3'
        self.assertTrue(standard_model_only(constant))

    def test_reference_template_and_archived_inventory_still_validate(self):
        validate(self.data)
        self.assertTrue(standard_model_only(self.sm))

    def test_empty_sm_recipe_and_explicit_sm_cannot_bypass_either_worker_validator(self):
        from bsm_atlas.inventory_worker import validate_response
        from bsm_atlas import joint_harvest
        for spec in (self.sm,{'reference_spectrum':'R_SM','additions':[]}):
            result={'outcome':'entries','reason':'Only changed interactions','coverage':'full_text',
                    'confidence':'high','uncertainty_reason':'','entries':[{'id':'sm','name':'New name',
                    'specification_json':json.dumps(spec),'locators':['Sec. 2'],'assumed_parts':{
                        'coordinates':'specification','gauge_factors':[],'matter':[],'representations':[]}}]}
            for legacy in (False,True):
                with self.assertRaisesRegex(IncompleteContent,'Unextended Standard Model'):
                    validate_response(self.paper,result,legacy=legacy)
            result['entries'][0].update(problems=[],mechanisms=[])
            with self.assertRaisesRegex(IncompleteContent,'Unextended Standard Model'):
                joint_harvest.validate_response(self.paper,result,'Full paper text.',joint_harvest.taxonomies())

    def test_publication_approval_and_source_witness_cannot_override_sm_exclusion(self):
        self.sm_entry['references'][0]['inventory_witness']={
            'fingerprint':identity(self.sm)['fingerprint'],'model':'gpt-6.1-terra'}
        original=deepcopy((self.data,self.links,self.registry))
        result,links,report=reviewed_luna_snapshot(self.data,self.links,self.registry)
        self.assertEqual([e['id'] for e in result['entries']],['extension'])
        self.assertEqual(result['papers'],self.data['papers'])
        self.assertEqual([m['entry_id'] for m in links['papers']['p']['models']],['extension'])
        self.assertEqual(report['sm_only_excluded_entries'][0]['entry_id'],'gravity-name')
        self.assertEqual((self.data,self.links,self.registry),original)

    def test_independent_old_support_cannot_override_sm_exclusion(self):
        paper={**self.paper,'extractor':{'provider':'openai','model':'gpt-6.1-sol','reasoning':'medium'}}
        result,_,_=reviewed_luna_snapshot({**self.data,'papers':[paper]},
            {'schema_version':'atlas-literature-links-1','papers':{}},
            {'schema_version':'luna-terra-entry-review-1','papers':{}})
        self.assertEqual([e['id'] for e in result['entries']],['extension'])

    def test_withdrawal_preserves_the_paper_other_models_and_paid_review(self):
        baseline={'entry_fingerprints':{e['id']:identity(e['specification'])['fingerprint'] for e in self.data['entries']},
                  **{kind:{'assessed':['gravity-name','extension'],'links':{'gravity-name':{},'extension':{}}}
                     for kind in ('problems','mechanisms')}}
        original=deepcopy((self.data,self.links,self.registry,baseline))
        result,links,registry,frozen,report=review(self.data,self.links,self.registry,baseline)
        self.assertEqual(result['papers'],self.data['papers'])
        self.assertEqual(result['entries'],[self.bsm_entry])
        self.assertEqual(registry['papers']['p']['terra'],self.registry['papers']['p']['terra'])
        self.assertEqual(len(registry['papers']['p']['manual_exclusions']),2)
        self.assertEqual([m['entry_id'] for m in links['papers']['p']['models']],['extension'])
        self.assertEqual([m['model']['entry_id'] for m in links['papers']['p']['detached_models']],['gravity-name'])
        self.assertEqual(frozen['problems']['assessed'],['extension'])
        self.assertEqual(report['superseded_entries'],[self.sm_entry])
        self.assertEqual((self.data,self.links,self.registry,baseline),original)
