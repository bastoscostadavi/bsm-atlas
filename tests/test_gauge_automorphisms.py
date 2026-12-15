"""Global gauge relabellings reconcile entries without losing exact evidence."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bsm_atlas.catalogue import identity, ingest, normalize, validate
from bsm_atlas.completion_provenance import from_specification, validate_assumptions
from bsm_atlas.gauge_automorphisms import (diagram_automorphisms, find_equivalent, orbit_identity,
    rebind_reference, specifications, screening_key)
from bsm_atlas.scalar_conventions import cartan


def spectrum(family='A', rank=2, weights=((1,0),(0,1)), copies=(3,2)):
    return {'schema_version':'field-content-2','inventory_complete':True,
            'gauge_factors':[{'id':'g','family':family,'rank':rank}],
            'matter':[{'lorentz':{'dimension':4,'scheme':'jL_jR','irreps':[['1/2','0']]},
                       'reality':'none','copies':n,'gauge_representations':{'g':{'dynkin':list(w)}}}
                      for w,n in zip(weights,copies)]}


def conjugated(spec):
    result = deepcopy(spec)
    for row in result['matter']:
        row['gauge_representations']['g']['dynkin'].reverse()
    return result


class GaugeAutomorphismTests(unittest.TestCase):
    def test_complete_finite_diagram_groups_preserve_cartan_matrix(self):
        cases = [('A',1,1),('A',2,2),('A',5,2),('D',4,6),('D',5,2),
                 ('D',6,2),('E',6,2),('E',7,1),('E',8,1),('B',3,1),
                 ('C',3,1),('F',4,1),('G',2,1)]
        for family,rank,size in cases:
            matrix = cartan(family,rank)
            actions = diagram_automorphisms(family,rank)
            self.assertEqual(len(actions),size)
            for action in actions:
                self.assertEqual(tuple(sorted(action)),tuple(range(rank)))
                self.assertEqual(matrix,tuple(tuple(matrix[action[i]][action[j]]
                                 for j in range(rank)) for i in range(rank)))
                for other in actions:
                    self.assertIn(tuple(action[i] for i in other),actions)

    def test_global_colour_flip_merges_but_individual_flip_does_not(self):
        a=spectrum(); b=conjugated(a)
        self.assertNotEqual(identity(a)['fingerprint'],identity(b)['fingerprint'])
        self.assertEqual(orbit_identity(a),orbit_identity(b))
        c=deepcopy(a);c['matter'][0]['gauge_representations']['g']['dynkin'].reverse()
        self.assertNotEqual(orbit_identity(a),orbit_identity(c))

    def test_orbit_search_is_skipped_without_a_coarse_candidate(self):
        src = normalize(spectrum())
        unlike = normalize(spectrum(weights=((1, 1),), copies=(1,)))
        index = {identity(unlike)['fingerprint']: {'specification': unlike}}
        with patch('bsm_atlas.gauge_automorphisms.specifications') as enumerate_orbit:
            self.assertIsNone(find_equivalent(src, {}))
            self.assertIsNone(find_equivalent(src, index))
            enumerate_orbit.assert_not_called()
        target = normalize(conjugated(src))
        entry = {'specification': target}
        index[identity(target)['fingerprint']] = entry
        self.assertIs(find_equivalent(src, index), entry)

    def test_triality_e6_and_inactive_action_pruning(self):
        for family,rank,weight in [('D',4,[1,0,0,0]),('E',6,[1,0,0,0,0,0])]:
            s=spectrum(family,rank,(weight,),(1,))
            for image in specifications(s):
                self.assertEqual(orbit_identity(s),orbit_identity(image))
                self.assertEqual(screening_key(s),screening_key(image))
        s=spectrum(weights=((1,1),),copies=(1,))
        self.assertEqual(len(list(specifications(s))),1)

    def test_scalars_factors_rows_and_symbolic_domains(self):
        a=spectrum();a['matter'].append(deepcopy(a['matter'][0]));a['matter'][-1].update(
            reality='real_module',lorentz={'dimension':4,'scheme':'jL_jR','irreps':[['0','0']]})
        b=conjugated(a);b['matter'].reverse()
        self.assertEqual(orbit_identity(a),orbit_identity(b))
        for s in (a,b):
            s.update(schema_version='field-content-3',parameters={'z1':{'domain':'integer'}},constraints=['z1 > 0'])
            s['gauge_factors'].append({'id':'x','family':'U1','rank':1})
            for row in s['matter']:
                row['gauge_representations']['x']={'charge':'z1'}
                if row['reality']=='real_module':row['reality']='complex'
        self.assertEqual(orbit_identity(a),orbit_identity(b))
        self.assertEqual(screening_key(a),screening_key(b))
        c=deepcopy(a);c['constraints']=['z1 > 1']
        self.assertNotEqual(orbit_identity(a),orbit_identity(c))

    def test_partial_assumption_coordinates_are_transported_exactly(self):
        a=spectrum();b=conjugated(a)
        # Split one row: only one of its three copies and a cell of another
        # copy are assumed.  Aggregated canonical flags retain both counts.
        a['matter'][0]['copies']=1
        a['matter'].extend([deepcopy(a['matter'][0]),deepcopy(a['matter'][0])])
        parts=from_specification(a,{'coordinates':'specification','gauge_factors':['g'],
                    'matter':[0],'representations':[{'row':2,'factor':'g'}]})
        ref={'paper_id':'p','assumed_parts':parts,'inventory_witness':{
                    'fingerprint':identity(a)['fingerprint'],'model':'gpt-6.1-terra'}}
        moved=rebind_reference(ref,a,b)
        validate_assumptions(moved,b)
        self.assertEqual(sum(r['copies'] for r in moved['assumed_parts']['matter']),1)
        self.assertEqual(sum(r['copies'] for r in moved['assumed_parts']['representations']),1)
        self.assertEqual(moved['inventory_witness']['fingerprint'],identity(b)['fingerprint'])
        back=rebind_reference(moved,b,a)
        self.assertEqual(back,ref)

    def test_ingestion_keeps_id_links_aliases_and_batch_index(self):
        a=normalize(spectrum());b=normalize(conjugated(a))
        papers=[{'id':'p'+str(i),'arxiv':'2501.0000'+str(i)+'v1','title':'Test','authors':'Test'} for i in (1,2)]
        entry={'id':'original','name':'Original','specification':a,
               'references':[{'paper_id':'p1','locators':['first']} ]}
        candidate={'id':'conjugate','name':'Conjugate','specification':b,
               'references':[{'paper_id':'p2','locators':['second']} ]}
        candidate['references'][0]['assumed_parts']=from_specification(b,
            {'coordinates':'specification','gauge_factors':[],'matter':[0],'representations':[]})
        for batch in (False,True):
            data={'schema_version':'bsm-atlas-1','papers':papers,'entries':[deepcopy(entry)]}
            index={identity(a)['fingerprint']:data['entries'][0]} if batch else None
            merged,target=ingest(data,candidate,_fingerprints=index)
            validate(merged)
            self.assertEqual(target,'original');self.assertEqual(len(merged['entries']),1)
            self.assertEqual({r['paper_id'] for r in merged['entries'][0]['references']},{'p1','p2'})
            self.assertEqual(merged['entries'][0]['aliases'],[{'id':'conjugate','name':'Conjugate'}])
            if batch:
                self.assertIs(index[identity(b)['fingerprint']],merged['entries'][0])
                # A second occurrence takes the cached source-orientation key.
                merged,target=ingest(merged,candidate,_fingerprints=index)
                validate(merged)

    def test_consolidation_and_annotation_collisions_preserve_evidence(self):
        from bsm_atlas.consolidate_automorphisms import consolidate, remap_sidecar
        a=normalize(spectrum());b=normalize(conjugated(a))
        papers=[{'id':'p','arxiv':'2501.00001v1','title':'Test','authors':'Test'}]
        entries=[{'id':key,'name':key,'specification':spec,
                  'references':[{'paper_id':'p','locators':[key]}]}
                 for key,spec in [('original',a),('conjugate',b)]]
        source={'schema_version':'bsm-atlas-1','papers':papers,'entries':entries}
        plan={'groups':[[{'id':e['id'],'fingerprint':identity(e['specification'])['fingerprint']}
                         for e in entries]]}
        data,mapping,merges=consolidate(source,plan);validate(data)
        self.assertEqual(len(data['entries']),1);self.assertEqual(len(merges),1)
        self.assertEqual(set(data['entries'][0]['references'][0]['locators']),{'original','conjugate'})
        self.assertEqual(len(source['entries']),2)
        sidecar={'papers':{'p':{'models':[{'entry_id':'original','problems':['a'],'mechanisms':[]},
                                        {'entry_id':'conjugate','problems':['b'],'mechanisms':[]}],
                   'model_fingerprints':{e['id']:identity(e['specification'])['fingerprint'] for e in entries}}}}
        moved=remap_sidecar(sidecar,mapping)['papers']['p']
        self.assertEqual(moved['models'],[{'entry_id':'original','problems':['a','b'],'mechanisms':[]}])
        self.assertEqual(moved['model_fingerprints'],{'original':identity(a)['fingerprint']})

    def test_database_preflight_finds_automorphic_representative(self):
        from bsm_atlas.build import main_data, database
        from bsm_atlas.catalogue import check
        a=normalize(spectrum());b=normalize(conjugated(a))
        source={'schema_version':'bsm-atlas-1',
                'papers':[{'id':'p','arxiv':'2501.00001v1','title':'Test','authors':'Test'}],
                'entries':[{'id':'original','name':'Original','specification':a,
                            'references':[{'paper_id':'p'}]}]}
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'catalogue.sqlite'
            database(path,main_data(source))
            result=check(b,path)
        self.assertEqual(result['status'],'exact_field_content_match')
        self.assertEqual(result['matches'],[{'entry_id':'original','name':'Original'}])


if __name__=='__main__':
    unittest.main()
