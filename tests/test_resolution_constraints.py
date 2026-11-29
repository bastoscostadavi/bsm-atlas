"""Exact charge-domain proofs for uniform scalar real-module counts."""
import unittest
from bsm_atlas.scalar_conventions import uniform_scalar, real_scalar
from bsm_atlas.catalogue import normalize
from bsm_atlas.parameterized_entry import specialize
from bsm_atlas.charge_expressions import parse_charge,parse_constraints,check_constraints
from bsm_atlas.presentation import matrix as field_matrix

def family(charge='z1',constraints=()):
 return {'schema_version':'field-content-3','inventory_complete':True,'parameters':{'z1':{'domain':'integer'}},'constraints':list(constraints),'gauge_factors':[{'id':'X','family':'U1','rank':1}], 'matter':[{'lorentz':{'dimension':4,'scheme':'jL_jR','irreps':[['0','0']]},'reality':'complex','copies':1,'gauge_representations':{'X':{'charge':charge}}}]}
class ConstraintScalarTests(unittest.TestCase):
 def rendered(self,s):return uniform_scalar(s['matter'][0],s['gauge_factors'],s['parameters'],s['constraints'])
 def test_reject_unsplit_zero_crossing_and_weak_bounds(self):
  for constraints in [[],['z1 >= 0'],['z1 != 1'],['z1 <= 1'],['z1 > -1']]:
   with self.subTest(constraints=constraints),self.assertRaises(ValueError):self.rendered(family(constraints=constraints))
 def test_nonzero_domains_keep_one_complex_source_copy(self):
  for constraints in [['z1 != 0'],['z1 > 0'],['z1 < 0'],['z1 >= 1'],['z1 <= -1'],['2*z1 != 0'],['0 < -z1'],['z1 == -3']]:
   with self.subTest(constraints=constraints):self.assertEqual(self.rendered(family(constraints=constraints))['copies'],1)
 def test_zero_domain_has_two_real_copies(self):
  self.assertEqual(self.rendered(family(constraints=['z1 == 0']))['copies'],2)
 def test_polynomial_equality_and_proportional_difference(self):
  s=family('z1-z2',['2*z1 != 2*z2']);s['parameters']['z2']={'domain':'integer'}
  self.assertEqual(self.rendered(s)['copies'],1)
  s['constraints']=['z1 == z2'];self.assertEqual(self.rendered(s)['copies'],2)
 def test_unrelated_constraint_is_not_a_nonzero_proof(self):
  s=family('z1+z2',['z1 != 0']);s['parameters']['z2']={'domain':'integer'}
  with self.assertRaises(ValueError):self.rendered(s)
 def test_contradictory_simple_proofs_are_not_accepted(self):
  with self.assertRaises(ValueError):self.rendered(family(constraints=['z1==0','z1!=0']))
 def test_multi_charge_domain_needs_only_one_guaranteed_nonzero(self):
  s=family(constraints=['z1!=0']);s['parameters']['z2']={'domain':'integer'};s['gauge_factors'].append({'id':'Y','family':'U1','rank':1});s['matter'][0]['gauge_representations']['Y']={'charge':'z2'}
  self.assertEqual(self.rendered(s)['copies'],1)
  s['constraints']=['z1==0']
  with self.assertRaises(ValueError):self.rendered(s)
 def test_copy_counts_and_numerical_specializations_agree(self):
  for constraints,copies,points in [(['z1!=0'],3,[-3,-1,1,3]),(['z1==0'],3,[0])]:
   s=family(constraints=constraints);s['matter'][0]['copies']=copies;display=self.rendered(s)
   for point in points:
    numerical=specialize(s,{'z1':point});converted,_=real_scalar(numerical['matter'][0],numerical['gauge_factors'])
    self.assertEqual(display['copies'],converted['copies'])
 def test_catalogue_and_display_accept_constrained_family(self):
  for constraints,expected in [(['z1 != 0'],1),(['z1 == 0'],2)]:
   s=family(constraints=constraints);normalized=normalize(s)
   self.assertEqual(field_matrix(normalized)['rows'][0]['copies'],expected)
 def test_no_finite_sampling_is_used_as_a_proof(self):
  # Positive at many nearby points, but has zeros: no invented constraint.
  with self.assertRaises(ValueError):self.rendered(family('z1**2-10000'))
 def test_accepted_domains_match_exact_samples(self):
  cases=[('z1',['z1!=0']),('z1',['z1>=1']),('z1+1',['z1+1>0']),('2*z1',['z1<0']),('z1-2',['z1==2'])]
  for charge,constraints in cases:
   s=family(charge,constraints);display=self.rendered(s);atoms=parse_constraints(constraints,('z1',))
   for z in range(-4,5):
    try:check_constraints(atoms,{'z1':z})
    except ValueError:continue
    numerical=specialize(s,{'z1':z});converted,_=real_scalar(numerical['matter'][0],numerical['gauge_factors']);self.assertEqual(display['copies'],converted['copies'])
if __name__=='__main__':unittest.main()
