import unittest,ast
from bsm_atlas.charge_expressions import parse_charge,parse_constraints,_polynomial,Polynomial
from bsm_atlas.entry_validation import IncompleteContent
class Tests(unittest.TestCase):
 def test_normalized_source_cubic_with_29_terms_round_trips(self):
  names=('d','e1','e2','e3','h','m1','m2','n','q','v1','v2','v3','x');left='2*(6*q**3-3*(q+h+n*x)**3-3*(q-h-n*x)**3)+6*(d+h)**3-3*(d+2*h)**3-3*d**3+2*((m1*x+e1+h)**3+(m2*x+e2+h)**3+(e3+h)**3)-e1**3-e2**3-e3**3+v1**3+v2**3+v3**3';atoms=parse_constraints([left+' == 0'],names);normalized=atoms[0][0].render();self.assertEqual(len(atoms[0][0].terms),29);self.assertEqual(parse_constraints([normalized+' == 0'],names)[0][0].terms,atoms[0][0].terms)
 def test_512_node_and_1024_character_bounds_remain(self):
  for text in ['+'.join(['x']*130),'1'*1025]:
   with self.assertRaises(IncompleteContent):parse_charge(text,('x',))
 def test_polynomial_degree_and_term_bounds_unchanged(self):
  with self.assertRaises(IncompleteContent):parse_charge('x**33',('x',))
  names=tuple('x'+str(i) for i in range(9));text='*'.join('('+n+'+1)' for n in names)
  with self.assertRaises(IncompleteContent):parse_charge(text,names)
 def test_no_execution_grammar_is_added(self):
  for text in ['__import__("os")','x/2','x.y','[x for x in range(2)]']:
   with self.assertRaises(IncompleteContent):parse_charge(text,('x',))
if __name__=='__main__':unittest.main()
