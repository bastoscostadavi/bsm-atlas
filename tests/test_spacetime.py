"""Check the component expansion independently of the website presentation."""
from copy import deepcopy
import json
import unittest

from bsm_atlas.catalogue import ROOT, normalize
from bsm_atlas.spacetime import POINCARE, SCALAR, SUPER, WEYL, declared, multiplets


def field(lorentz, reps, copies, reality):
    return {'lorentz': lorentz, 'gauge_representations': reps, 'copies': copies, 'reality': reality}


class SpacetimeTests(unittest.TestCase):
    def test_mssm(self):
        templates = json.loads((ROOT / 'atlas/reference_spectra.json').read_text())
        spec = templates['R_MSSM']['specification']
        self.assertEqual(declared(templates['R_SM']['specification'], {'algebra': POINCARE}), {'algebra': POINCARE})
        rows = declared(spec, {'algebra': SUPER, 'N': 1})['multiplets']
        self.assertEqual({row['factor'] for row in rows if row['kind'] == 'Vector'},
                         {factor['id'] for factor in spec['gauge_factors']})
        self.assertEqual(sum(row['copies'] for row in rows if row['kind'] == 'Chiral'), 17)
        with self.assertRaises(ValueError):
            multiplets(spec, 2)

    def test_hyper_copies_and_weyl_orientation(self):
        spec = normalize({'schema_version': 'field-content-2', 'inventory_complete': True,
                          'gauge_factors': [{'id': 'x', 'family': 'U1', 'rank': 1}],
                          'matter': [
                              field(WEYL, {'x': {'charge': '0'}}, 2, 'none'),
                              field(SCALAR, {'x': {'charge': '0'}}, 2, 'real'),
                              field(WEYL, {'x': {'charge': '1'}}, 1, 'none'),
                              field(WEYL, {'x': {'charge': '-1'}}, 1, 'none'),
                              field(SCALAR, {'x': {'charge': '1'}}, 2, 'complex')]})
        self.assertEqual([row['kind'] for row in multiplets(spec, 2)], ['Vector', 'Hyper'])
        wrong_chirality = deepcopy(spec)
        for row in wrong_chirality['matter']:
            if row['lorentz'] == WEYL and row['gauge_representations']['x']['charge'] == '-1':
                row['gauge_representations']['x']['charge'] = '1'
        self.assertEqual(len(multiplets(wrong_chirality, 1)), 3)
        with self.assertRaisesRegex(ValueError, 'conjugate left-handed Weyl'):
            multiplets(wrong_chirality, 2)

    def test_cpt_complete_extended_vector(self):
        adjoint = {'weak': {'dynkin': [2]}}
        spec = normalize({'schema_version': 'field-content-2', 'inventory_complete': True,
                          'gauge_factors': [{'id': 'weak', 'family': 'A', 'rank': 1}],
                          'matter': [field(WEYL, adjoint, 4, 'none'), field(SCALAR, adjoint, 6, 'real')]})
        self.assertEqual(multiplets(spec, 3), multiplets(spec, 4))
        spec['matter'][-1]['copies'] -= 1
        with self.assertRaisesRegex(ValueError, 'real scalar'):
            multiplets(spec, 4)

    def test_half_hypermultiplet(self):
        adjoint = {'weak': {'dynkin': [2]}}
        doublet = {'weak': {'dynkin': [1]}}
        spec = normalize({'schema_version': 'field-content-2', 'inventory_complete': True,
                          'gauge_factors': [{'id': 'weak', 'family': 'A', 'rank': 1}],
                          'matter': [
                              field(WEYL, adjoint, 2, 'none'),
                              field(SCALAR, adjoint, 2, 'real'),
                              field(WEYL, doublet, 1, 'none'),
                              field(SCALAR, doublet, 1, 'complex')]})
        rows = multiplets(spec, 2)
        self.assertEqual([(row['kind'], row['copies']) for row in rows],
                         [('Vector', 1), ('Half-hyper', 1)])


if __name__ == '__main__':
    unittest.main()
