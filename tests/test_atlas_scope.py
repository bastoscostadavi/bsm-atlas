"""4D admission and publication do not reinterpret or delete archived spectra."""
from copy import deepcopy
import json
import unittest

from bsm_atlas.atlas_scope import four_dimensional, require_four_dimensions
from bsm_atlas.catalogue import ROOT, IncompleteContent, identity, ingest, normalize, validate
from bsm_atlas.publication_filter import reviewed_luna_snapshot


class AtlasScopeTests(unittest.TestCase):
    def setUp(self):
        self.paper={'id':'p','arxiv':'2401.00001v1','title':'Paper','authors':'A',
                    'extractor':{'provider':'openai','model':'gpt-6.1-terra','reasoning':'high'}}
        self.sm=deepcopy(json.loads((ROOT/'atlas/reference_spectra.json').read_text())['R_SM']['specification'])
        extension=deepcopy(self.sm)
        extension['matter'].append({'lorentz':{'dimension':4,'scheme':'jL_jR','irreps':[['0','0']]},
            'copies':1,'reality':'real_module','gauge_representations':{
                'colour':{'dynkin':[0,0]},'weak_L':{'dynkin':[0]},'hypercharge':{'charge':'0'}}})
        self.entry={'id':'extension','name':'SM plus singlet','specification':normalize(extension),'references':[{'paper_id':'p'}]}
        self.data={'schema_version':'bsm-atlas-1','entries':[self.entry],'papers':[self.paper]}
        self.higher={'schema_version':'field-content-2','inventory_complete':True,
            'gauge_factors':[{'id':'X','family':'U1','rank':1}],
            'matter':[{'lorentz':{'dimension':5,'scheme':'B2_Dynkin','irreps':[[0,0]]},
                       'copies':1,'reality':'real_module','gauge_representations':{'X':{'charge':'1'}}}]}
        self.higher=normalize(self.higher)

    def test_4d_and_symbolic_4d_are_allowed(self):
        self.assertTrue(four_dimensional(self.sm));require_four_dimensions(self.sm)
        symbolic=deepcopy(self.sm);symbolic['schema_version']='field-content-3'
        symbolic['parameters']={'z1':{'domain':'integer'}}
        self.assertTrue(four_dimensional(symbolic))

    def test_every_field_must_be_four_dimensional(self):
        for dimension in (2,3,5,6,10):
            spec=deepcopy(self.sm);spec['matter'][0]['lorentz']['dimension']=dimension
            with self.subTest(dimension=dimension):
                self.assertFalse(four_dimensional(spec))
                with self.assertRaisesRegex(IncompleteContent,'four-dimensional'):
                    require_four_dimensions(spec)

    def test_archived_5d_remains_mathematically_readable_but_new_intake_rejects_it(self):
        candidate={'id':'bulk','name':'Bulk model','specification':self.higher,'references':[{'paper_id':'p'}]}
        validate({**self.data,'entries':[candidate]})
        original=deepcopy(self.data)
        with self.assertRaisesRegex(IncompleteContent,'four-dimensional'):
            ingest(self.data,candidate)
        self.assertEqual(self.data,original)

    def test_publication_withholds_approved_bulk_model_and_preserves_4d_and_paper(self):
        for dimension,scheme,weights in ((5,'B2_Dynkin',[[0,0]]),(6,'D3_Dynkin',[[0,0,0]])):
            spec=deepcopy(self.higher);spec['matter'][0]['lorentz']={'dimension':dimension,'scheme':scheme,'irreps':weights}
            bulk={'id':'bulk','name':'Bulk','specification':normalize(spec),'references':[{'paper_id':'p'}]}
            data={**self.data,'entries':[self.entry,bulk]}
            registry={'schema_version':'luna-terra-entry-review-1','papers':{'p':{
                'paper':self.paper,'model':'gpt-6.1-terra','state':'agreement','applied':True,
                'terra':{'fingerprints':[identity(e['specification'])['fingerprint'] for e in data['entries']]}}}}
            original=deepcopy((data,registry))
            with self.subTest(dimension=dimension):
                result,_,report=reviewed_luna_snapshot(data,{'schema_version':'atlas-literature-links-1','papers':{}},registry)
                # The retained 4D theory has no recorded completion assumptions.
                self.assertEqual(result['entries'], [{**self.entry, 'completion_assumed': False}])
                self.assertEqual(result['papers'], [self.paper])
                self.assertEqual(report['scope_excluded_entries'][0]['dimensions'],[dimension])
                self.assertEqual((data,registry),original)

    def test_independent_older_support_does_not_bypass_dimensional_scope(self):
        paper={**self.paper,'extractor':{'provider':'manual','model':'historical'}}
        bulk={'id':'bulk','name':'Bulk','specification':self.higher,'references':[{'paper_id':'p'}]}
        result,_,_=reviewed_luna_snapshot({**self.data,'entries':[bulk],'papers':[paper]},
            {'schema_version':'atlas-literature-links-1','papers':{}},
            {'schema_version':'luna-terra-entry-review-1','papers':{}})
        self.assertEqual(result['entries'],[]);self.assertEqual(result['papers'],[paper])

    def bulk_receipt(self):
        return {'outcome':'entries','reason':'Bulk inventory','coverage':'full_text',
            'confidence':'high','uncertainty_reason':'','entries':[{
                'id':'bulk','name':'Bulk','specification_json':json.dumps(self.higher),
                'locators':['Sec. 2'],'assumed_parts':{'coordinates':'specification',
                    'gauge_factors':[],'matter':[],'representations':[]}}]}

    def test_new_terra_result_cannot_admit_bulk_inventory(self):
        from bsm_atlas.inventory_worker import validate_response
        with self.assertRaisesRegex(IncompleteContent,'four-dimensional'):
            validate_response(self.paper,self.bulk_receipt())

    def test_old_bulk_result_cannot_be_readmitted_through_legacy_intake(self):
        from bsm_atlas.inventory_worker import validate_response
        with self.assertRaisesRegex(IncompleteContent,'four-dimensional'):
            validate_response(self.paper,self.bulk_receipt(),legacy=True)
