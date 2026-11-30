import unittest
from copy import deepcopy
from bsm_atlas.charge_expressions import parse_charge,parse_constraints,check_constraints
from bsm_atlas.scalar_domain import excludes_joint_zero,excludes_zero
from bsm_atlas.scalar_conventions import uniform_scalar
class Tests(unittest.TestCase):
 def vector(self,charges=('p','q'),conditions=()):
  names=('p','q');return [parse_charge(x,names) for x in charges],parse_constraints(list(conditions),names)
 def test_two_individually_zeroable_charges_jointly_nonzero(self):
  vector,atoms=self.vector(conditions=['p**2+q**2 != 0']);self.assertFalse(excludes_zero(vector[0],atoms));self.assertFalse(excludes_zero(vector[1],atoms));self.assertTrue(excludes_joint_zero(vector,atoms))
 def test_joint_zero_allowed_is_never_certified(self):
  for conditions in [[],['p**2+q**2 >= 0'],['p == 0'],['p+q == 0']]:
   v,a=self.vector(conditions=conditions);self.assertFalse(excludes_joint_zero(v,a))
 def test_affine_offsets_and_multi_equation_domain(self):
  v,a=self.vector(charges=('p+18','q+4'),conditions=['(p+18)**2+(q+4)**2 != 0']);self.assertTrue(excludes_joint_zero(v,a))
 def test_no_sampling_or_unknown_nonlinear_proof(self):
  v,a=self.vector(charges=('p*q','p**2+q**2'),conditions=['p != 0']);self.assertFalse(excludes_joint_zero(v,a))
 def row(self):return {'lorentz':{'dimension':4,'scheme':'jL_jR','irreps':[['0','0']]},'reality':'complex','copies':1,'gauge_representations':{'B':{'charge':'p'},'L':{'charge':'q'}}}
 def factors(self):return [{'id':'B','family':'U1','rank':1},{'id':'L','family':'U1','rank':1}]
 def test_uniform_source_complex_count_is_kept(self):
  row=uniform_scalar(self.row(),self.factors(),('p','q'),['p**2+q**2 != 0']);self.assertEqual(row['copies'],1)
 def test_zero_crossing_and_real_charged_field_still_rejected(self):
  with self.assertRaisesRegex(ValueError,'changes on charge loci'):uniform_scalar(self.row(),self.factors(),('p','q'))
  row=self.row();row['reality']='real'
  with self.assertRaises(ValueError):uniform_scalar(row,self.factors(),('p','q'),['p**2+q**2 != 0'])
 def test_contradictory_charge_proofs_cannot_be_masked_by_another_nonzero_charge(self):
  with self.assertRaisesRegex(ValueError,'Contradictory'):
   uniform_scalar(self.row(),self.factors(),('p','q'),['p == 0','p != 0','q != 0'])
 def test_integer_zero_obstruction_unchanged(self):
  v,a=self.vector(charges=('2*p+1','q'));self.assertTrue(excludes_joint_zero(v,a));self.assertTrue(excludes_zero(v[0],a))
if __name__=='__main__':unittest.main()
