"""Exact real-module counting, scalar conjugation and identity regressions."""
from contextlib import closing
from copy import deepcopy
import json
from hashlib import sha256
from pathlib import Path
import sqlite3
import unittest

ROOT = Path(__file__).resolve().parent.parent
from bsm_atlas.scalar_conventions import dual_weight, representation_type, real_scalar
from bsm_atlas.catalogue import prepare, validate
from bsm_atlas.catalogue_identity import canonicalize, normalize_spec, IncompleteContent
from bsm_atlas.spacetime import public_catalogue
from bsm_atlas.field_conventions import weyl_dimension

def single(family='A', weight=(0,), charge=0, reality='complex', copies=1):
    return {'schema_version':'field-content-2','inventory_complete':True,
        'gauge_factors':[{'id':'g','family':family,'rank':len(weight)},{'id':'q','family':'U1','rank':1}],
        'matter':[{'lorentz':{'dimension':4,'scheme':'jL_jR','irreps':[['0','0']]},
            'reality':reality,'copies':copies,'gauge_representations':{'g':{'dynkin':list(weight)},'q':{'charge':str(charge)}}}]}

def fp(spec):return canonicalize(spec)['fingerprint']

class ScalarModules(unittest.TestCase):
    def test_real_complex_and_pseudoreal_types(self):
        cases=[('A',(1,),'pseudoreal'),('A',(2,),'real'),('A',(1,0),'complex'),
            ('A',(1,1),'real'),('C',(1,0),'pseudoreal'),('C',(0,2),'real'),
            ('B',(0,0,1),'real'),('B',(0,0,0,1),'real'),
            ('D',(0,0,0,0,0,1),'pseudoreal'),('E',(0,0,0,0,0,0,1),'pseudoreal'),
            ('F',(0,0,0,1),'real'),('G',(1,0),'real')]
        for family,weight,expected in cases:
            s=single(family,weight)
            self.assertEqual(representation_type(s['gauge_factors'],s['matter'][0]['gauge_representations']),expected)
        self.assertEqual(dual_weight('E',(1,0,0,0,0,0)),(0,0,0,0,0,1))

    def test_large_type_a_fundamental_keeps_exact_duality_and_dimension(self):
        fundamental = (1,) + (0,) * 148
        self.assertEqual(dual_weight('A', fundamental), fundamental[::-1])
        self.assertEqual(weyl_dimension('A', fundamental), 150)
        self.assertEqual(fp(single(weight=fundamental)), fp(single(weight=fundamental[::-1])))
        for family, rank in (('A', 150), ('B', 65)):
            with self.subTest(family=family, rank=rank):
                with self.assertRaisesRegex(ValueError, 'Unsupported fixed Cartan type/rank'):
                    dual_weight(family, (0,) * rank)

    def test_complex_singlet_equals_two_real_not_one(self):
        a=single();b=single(reality='real',copies=2);c=single(reality='real')
        self.assertEqual(fp(a),fp(b));self.assertNotEqual(fp(a),fp(c))
        n=normalize_spec(a)
        self.assertEqual(n['matter'][0]['copies'],2)
        self.assertEqual(n['matter'][0]['reality'],'real_module')
        self.assertEqual(n,normalize_spec(n))

    def test_pseudoreal_product_is_real(self):
        s=single(weight=(1,));s['gauge_factors'].append({'id':'h','family':'A','rank':1})
        s['matter'][0]['gauge_representations']['h']={'dynkin':[1]}
        self.assertEqual(normalize_spec(s)['matter'][0]['copies'],2)
        s['matter'][0]['reality']='real'
        self.assertEqual(normalize_spec(s)['matter'][0]['copies'],1)

    def test_charged_and_pseudoreal_scalars_not_doubled(self):
        for s in [single(charge=3),single(weight=(1,))]:
            self.assertEqual(normalize_spec(s)['matter'][0]['copies'],1)
            s['matter'][0]['reality']='real'
            with self.assertRaises(IncompleteContent):normalize_spec(s)

    def test_scalar_full_conjugation_but_not_weyl(self):
        a=single(weight=(1,0),charge=1)
        # A fixed chiral spectator prevents a common U(1) sign from identifying
        # the two fermionic spectra accidentally.
        spectator=deepcopy(a['matter'][0]);spectator['lorentz']['irreps']=[['1/2','0']]
        spectator['reality']='none';spectator['gauge_representations']['q']['charge']='2'
        a['matter'].append(spectator)
        b=deepcopy(a);b['matter'][0]['gauge_representations']={'g':{'dynkin':[0,1]},'q':{'charge':'-1'}}
        self.assertEqual(fp(a),fp(b))
        for s in [a,b]:
            s['matter'][0]['lorentz']['irreps']=[['1/2','0']];s['matter'][0]['reality']='none'
        self.assertNotEqual(fp(a),fp(b))

    def test_primitive_charge_signs_and_scalar_representatives(self):
        source = single(weight=(1, 0), charge='1/3', reality='real_module')
        source['gauge_factors'] += [{'id': 'x', 'family': 'U1', 'rank': 1},
                                    {'id': 'zero', 'family': 'U1', 'rank': 1}]
        scalar = source['matter'][0]
        scalar['gauge_representations'].update(x={'charge': '-4'}, zero={'charge': '0'})
        fermion = deepcopy(scalar)
        fermion['lorentz']['irreps'] = [['1/2', '0']]
        fermion['reality'] = 'none'
        fermion['gauge_representations'].update(q={'charge': '-2/3'}, x={'charge': '2'})
        source['matter'].append(fermion)
        report = prepare(source)
        signed = report['normalized_entry']
        self.assertEqual([item['generator_orientation'] for item in report['transformations']],
                         ['reversed', 'reversed', 'retained'])
        self.assertEqual([item['positive_source_scale'] for item in report['transformations']],
                         ['3', '1/2', None])
        self.assertEqual([[row['gauge_representations'][key]['charge'] for key in ('q', 'x', 'zero')]
                          for row in signed['matter']], [['-1', '2', '0'], ['2', '-1', '0']])
        self.assertEqual(signed['matter'][0]['gauge_representations']['g']['dynkin'], [1, 0])
        self.assertEqual(normalize_spec(signed), signed)
        self.assertEqual(fp(source), fp(signed))

    def test_tied_maximum_and_legacy_publication(self):
        legacy = single(charge='-1', reality='real_module')
        fermion = deepcopy(legacy['matter'][0])
        fermion['lorentz']['irreps'] = [['1/2', '0']]
        fermion['reality'] = 'none'
        fermion['gauge_representations']['q']['charge'] = '1'
        legacy['matter'].append(fermion)
        entry = {'id': 'example', 'name': 'Example', 'specification': legacy,
                 'references': [{'paper_id': 'p'}], 'spacetime': {'algebra': 'Poincaré'}}
        data = {'schema_version': 'bsm-atlas-1',
                'papers': [{'id': 'p', 'arxiv': '1234.5678v1', 'title': 'Example', 'authors': 'A. Author'}],
                'entries': [entry]}
        signed = public_catalogue(validate(data), ROOT)['entries'][0]['specification']
        self.assertEqual(signed, normalize_spec(legacy))
        self.assertEqual(signed['matter'][0]['gauge_representations']['q']['charge'], '1')
        self.assertEqual(legacy['matter'][0]['gauge_representations']['q']['charge'], '-1')
        reordered = deepcopy(signed)
        reordered['matter'].reverse()
        self.assertEqual(fp(reordered), fp(legacy))
        self.assertEqual(fp(signed), fp(legacy))

    def test_factor_order_sign_scaling_and_higher_dimension(self):
        a=single(weight=(1,),charge=-2);b=deepcopy(a)
        b['gauge_factors'].reverse();b['matter'][0]['gauge_representations']['q']['charge']='12'
        self.assertEqual(fp(a),fp(b))
        a['matter'][0]['lorentz']={'dimension':5,'scheme':'B2_Dynkin','irreps':[[0,0]]}
        self.assertEqual(normalize_spec(a)['matter'][0]['reality'],'real_module')


if __name__=='__main__':unittest.main()
