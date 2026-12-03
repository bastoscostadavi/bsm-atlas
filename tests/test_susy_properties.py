"""Check SUSY counting against directly enumerated benchmark theories."""
import json
import unittest

from bsm_atlas.catalogue import ROOT, normalize
from bsm_atlas.properties import assess
from bsm_atlas.spacetime import SCALAR, SUPER, WEYL, declared
from bsm_atlas.susy_parameters import assess as susy_parameters


def field(lorentz, reps, copies=1):
    return {'lorentz': lorentz, 'gauge_representations': reps, 'copies': copies,
            'reality': 'real_module' if lorentz == SCALAR else 'none'}


def calculate(factors, matter, n=1):
    spec = normalize({'schema_version': 'field-content-2', 'inventory_complete': True,
                      'gauge_factors': factors, 'matter': matter})
    return assess(spec, spacetime={'algebra': SUPER, 'N': n})


class SusyPropertiesTests(unittest.TestCase):
    def test_mssm_without_matter_parity(self):
        spec = json.loads((ROOT / 'atlas/reference_spectra.json').read_text())['R_MSSM']['specification']
        result = assess(spec, spacetime={'algebra': SUPER, 'N': 1})
        self.assertEqual(result['anomalies']['perturbative']['status'], 'cancels')
        self.assertEqual(result['anomalies']['fermion_basis'], 'expanded supermultiplets')
        total = result['parameters']['total']
        # Four H_u D_i masses. Cubics: 9 H_u Q U, 36 D_i Q D^c, 18 D_i D_j E,
        # and 9 U^c D^c D^c (D_i denotes the four doublets of Y=-1/2).
        self.assertEqual(total['superpotential_complex_coefficients_by_degree'], [0, 4, 72])
        self.assertEqual(total['value'], 158)

    def test_one_neutral_chiral(self):
        spec = {'gauge_factors': [], 'matter': [field(WEYL, {}), field(SCALAR, {}, 2)]}
        result = susy_parameters(spec, declared(spec, {'algebra': SUPER, 'N': 1}))
        self.assertEqual(result['total']['superpotential_complex_coefficients_by_degree'], [1, 1, 1])
        self.assertEqual(result['total']['value'], 6)

    def test_sqed_and_missing_conjugate(self):
        gauge = [{'id': 'q', 'family': 'U1', 'rank': 1}]
        plus, minus, neutral = ({'q': {'charge': q}} for q in ('1', '-1', '0'))
        rows = [field(WEYL, neutral), field(WEYL, plus), field(SCALAR, plus)]
        chiral = calculate(gauge, rows)
        self.assertEqual(chiral['anomalies']['perturbative']['status'], 'nonzero')
        self.assertEqual(chiral['parameters']['total']['value'], 2)
        result = calculate(gauge, rows + [field(WEYL, minus), field(SCALAR, minus)])
        self.assertEqual(result['anomalies']['perturbative']['status'], 'cancels')
        self.assertEqual(result['parameters']['total']['value'], 4)

    def test_extended_and_pure_gauge(self):
        gauge = [{'id': 'g', 'family': 'A', 'rank': 1}]
        adj = {'g': {'dynkin': [2]}}
        self.assertEqual(calculate(gauge, [field(WEYL, adj)])['parameters']['total']['value'], 2)
        result = calculate(gauge, [field(WEYL, adj, 4), field(SCALAR, adj, 6)], 4)
        self.assertEqual(result['parameters']['total']['value'], 2)
        self.assertEqual(result['anomalies']['perturbative']['status'], 'cancels')
        result = calculate(gauge, [field(WEYL, adj, 2), field(SCALAR, adj, 2)], 2)
        self.assertIsNone(result['parameters']['total']['value'])
        self.assertEqual(result['anomalies']['perturbative']['status'], 'cancels')
