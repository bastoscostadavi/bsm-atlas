from copy import deepcopy
from itertools import product,permutations
from collections import defaultdict
import unittest,json
from bsm_atlas.scalar_conventions import uniform_scalar
from bsm_atlas.charge_expressions import parse_charge,parse_constraints,check_constraints
from bsm_atlas.scalar_domain import excludes_zero
from bsm_atlas.factor_orbits import stabilizer_plan,representative_orders
from bsm_atlas.catalogue_identity import canonicalize,normalize_spec,_canonicalize_with_trace
from bsm_atlas.completion_provenance import from_specification
from unittest.mock import patch

class ScalarProofs(unittest.TestCase):
 def proves(self,charge,constraints,names):return excludes_zero(parse_charge(charge,names),parse_constraints(constraints,names))
 def test_integer_congruence(self):
  for charge in ['3*z+1','12*z-6','-2-12*z']:
   self.assertTrue(self.proves(charge,[],('z',)))
  self.assertFalse(self.proves('3*z-6',[],('z',)))
 def test_product_nonzero_and_quadratic_bound(self):
  self.assertTrue(self.proves('x',['x*y<0'],('x','y')))
  self.assertTrue(self.proves('q',['q*q>36'],('q',)))
  self.assertFalse(self.proves('x',['x*y<=0'],('x','y')))
 def test_linear_equalities_and_strict_bounds(self):
  self.assertTrue(self.proves('n6',['4*n6==3*n1+n4','3*n1+n4!=0'],('n1','n4','n6')))
  self.assertTrue(self.proves('-6*L-3*e',['L>0','e>0'],('L','e')))
  self.assertFalse(self.proves('L-e',['L>0','e>0'],('L','e')))
 def test_discrete_branches_and_product_sign(self):
  self.assertTrue(self.proves('k',['(k-5)*(k-8)==0'],('k',)))
  self.assertTrue(self.proves('3*n1+n4',['(n4-n1)*(9*n1-n4)>0'],('n1','n4')))
  self.assertFalse(self.proves('k',['(k-5)*k==0'],('k',)))
 def test_proved_cases_have_no_zero_in_exact_integer_samples(self):
  charges=['x','y','x+y','x-y','2*x+y','2*x+1','x*y']
  domains=[[],['x>0','y>0'],['x*y<0'],['x+y==0','x!=0'],['x*x>4'],['x==y'],['x>=0','y<=0']]
  for charge,domain in product(charges,domains):
   if not self.proves(charge,domain,('x','y')):continue
   atoms=parse_constraints(domain,('x','y'));q=parse_charge(charge,('x','y'))
   for x,y in product(range(-4,5),repeat=2):
    try:check_constraints(atoms,{'x':x,'y':y})
    except ValueError:continue
    self.assertNotEqual(q.evaluate({'x':x,'y':y}),0,(charge,domain,x,y))


def diagonal(count):
 factors=[{'id':f'x{i}','family':'U1','rank':1} for i in range(count)]
 matter=[{'copies':1,'reality':'complex','lorentz':{'dimension':4,'scheme':'jL_jR','irreps':[['0','0']]},'gauge_representations':{f['id']:{'charge':'1' if j==i else '0'} for j,f in enumerate(factors)}} for i in range(count)]
 return {'schema_version':'field-content-2','inventory_complete':True,'gauge_factors':factors,'matter':matter}
class FactorProofs(unittest.TestCase):
 def test_proven_representatives_preserve_exhaustive_identity(self):
  source=diagonal(4);expected=canonicalize(source)
  with patch('bsm_atlas.catalogue_identity.LEGACY_EXHAUSTIVE_CHOICES',1):actual=_canonicalize_with_trace(source)
  self.assertEqual(actual,expected)
 def test_noninvariant_chiral_charge_is_not_pruned(self):
  source=diagonal(2);source['matter'][0]['lorentz']['irreps']=[['1/2','0']];source['matter'][0]['reality']='none';normalized=normalize_spec(source)
  plans,signs,bound=stabilizer_plan(normalized['gauge_factors'],normalized['matter'],[normalized['gauge_factors']])
  self.assertEqual(signs['x0'],(-1,1));self.assertEqual(signs['x1'],(1,));self.assertEqual(bound,4)
 def test_assumption_marks_are_preserved_against_brute_force_trace(self):
  source=diagonal(4);parts={'coordinates':'specification','gauge_factors':['x0'],'matter':[1],'representations':[{'row':2,'factor':'x3'}]}
  expected=from_specification(source,parts)
  with patch('bsm_atlas.catalogue_identity.LEGACY_EXHAUSTIVE_CHOICES',1):actual=from_specification(source,parts)
  self.assertEqual(actual,expected)
 def test_mixed_scalar_orientation_keeps_saved_coordinate_fingerprint(self):
  source=diagonal(2)
  source['gauge_factors'].insert(0,{'id':'c','family':'A','rank':2})
  for row,weight in zip(source['matter'],([0,2],[1,0])):
   row['gauge_representations']['c']={'dynkin':weight}
  neutral=deepcopy(source['matter'][0]);neutral['copies']=11
  neutral['gauge_representations']['x0']['charge']='0'
  dual=deepcopy(source['matter'][0])
  dual['gauge_representations']['x0']['charge']='-1'
  dual['gauge_representations']['c']['dynkin']=[2,0]
  source['matter'].extend((neutral,dual))
  self.assertEqual(canonicalize(source)['fingerprint'],
                   '984d48edf61ce7f686f909ac3c82d65fa21d31c774f59dbefede190be4302867')
 def test_ten_interchangeable_abelian_scalars_are_finite_and_rename_invariant(self):
  source=diagonal(10);one=canonicalize(source);other=deepcopy(source);other['gauge_factors'].reverse();other['matter'].reverse();two=canonicalize(other);self.assertEqual(one['fingerprint'],two['fingerprint'])
 def test_coset_generation_count(self):
  blocks=[[{'id':'a'},{'id':'b'}],[{'id':'c'}]];self.assertEqual(len(list(representative_orders(blocks))),3)
if __name__=='__main__':unittest.main()
