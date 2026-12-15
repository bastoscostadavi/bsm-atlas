"""Exact numerical orbit minima and provenance under bounded search."""
from copy import deepcopy
from random import Random
import unittest
from unittest.mock import patch

from bsm_atlas.catalogue_identity import (
    MAX_CANONICAL_CHOICES, _canonicalize_with_trace, canonicalize,
)
from bsm_atlas.completion_provenance import from_specification
from bsm_atlas.entry_validation import IncompleteContent
from bsm_atlas.factor_canonical_search import bounded_actions
from bsm_atlas.spacetime import SCALAR, WEYL


def specification(factors, matter):
    return {'schema_version': 'field-content-2', 'inventory_complete': True,
            'gauge_factors': factors, 'matter': matter}


def clockwork(sites):
    factors = [{'id': name, 'family': 'U1', 'rank': 1}
               for name in ['y', *(f'x{i}' for i in range(sites))]]

    def row(charges, scalar):
        return {'copies': 1 if scalar else 3,
                'reality': 'complex' if scalar else 'none',
                'lorentz': SCALAR if scalar else WEYL,
                'gauge_representations': {f['id']: {'charge': str(charges.get(f['id'], 0))}
                                          for f in factors}}

    return specification(factors, [row({'y': 1}, False),
                                   *(row({f'x{i}': 1, f'x{i+1}': -2}, True)
                                     for i in range(sites - 1))])


class CanonicalFactorSearch(unittest.TestCase):
    def test_matches_exhaustive_identity_and_assumption_trace(self):
        rng = Random(281204)
        for number in range(60):
            types = [('U1', 1)] * rng.randrange(4)
            types += [('A', 2)] * rng.randrange(1, 4)
            factors = [{'id': f'f{i}', 'family': kind, 'rank': rank}
                       for i, (kind, rank) in enumerate(types)]
            rng.shuffle(factors)
            matter = []
            for _ in range(rng.randrange(2, 9)):
                scalar = rng.choice((True, False))
                reps = {f['id']: ({'charge': str(rng.choice((0, 0, 1, -2, 10)))}
                                   if f['family'] == 'U1' else
                                   {'dynkin': [rng.choice((0, 0, 1, 2, 10)) for _ in range(f['rank'])]})
                        for f in factors}
                matter.append({'copies': rng.choice((1, 1, 2, 3, 10)),
                               'reality': 'complex' if scalar else 'none',
                               'lorentz': SCALAR if scalar else WEYL, 'gauge_representations': reps})
            if number % 4 == 0:
                matter.append(deepcopy(matter[0]))
                matter[-1]['copies'] = 3
            source = specification(factors, matter)
            marks = {'coordinates': 'specification', 'gauge_factors': [factors[-1]['id']],
                     'matter': [0], 'representations': [{'row': 1, 'factor': factors[0]['id']}]}
            expected = _canonicalize_with_trace(source)
            expected_marks = from_specification(source, marks)
            with self.subTest(number=number), patch('bsm_atlas.catalogue_identity.LEGACY_EXHAUSTIVE_CHOICES', 0), patch(
                    'bsm_atlas.factor_orbits.stabilizer_plan', return_value=(None, None, MAX_CANONICAL_CHOICES + 1)):
                self.assertEqual(_canonicalize_with_trace(source), expected)
                self.assertEqual(from_specification(source, marks), expected_marks)

    def test_signed_clockwork_matches_exhaustive_small_orbit(self):
        source = clockwork(4)
        marks = {'coordinates': 'specification', 'gauge_factors': ['x2'], 'matter': [2],
                 'representations': [{'row': 3, 'factor': 'x3'}]}
        brute = _canonicalize_with_trace(source)
        brute_marks = from_specification(source, marks)
        with patch('bsm_atlas.catalogue_identity.LEGACY_EXHAUSTIVE_CHOICES', 0), patch(
                'bsm_atlas.factor_orbits.stabilizer_plan', return_value=(None, None, MAX_CANONICAL_CHOICES + 1)):
            self.assertEqual(_canonicalize_with_trace(source), brute)
            self.assertEqual(from_specification(source, marks), brute_marks)

    def test_large_signed_orbit_keeps_identity_under_exact_relabellings(self):
        source = clockwork(11)
        reordered = deepcopy(source)
        reordered['gauge_factors'].reverse()
        reordered['matter'].reverse()
        for row in reordered['matter']:
            rep = row['gauge_representations']['x4']
            rep['charge'] = str(-int(rep['charge']))
        self.assertEqual(canonicalize(source), canonicalize(reordered))

    def test_high_rank_weyl_weights_keep_legacy_fingerprints(self):
        cases = (
            ('A', 150, False, '32e42ca20ba7ec58de399348cc6f3066e7e73758bd7162acaedfec3cd593be8f'),
            ('B', 65, True, '754c725e71300a12b0364479f7e90d96b8f11679271e5470ad9592a98bbd91e2'),
        )
        for family, rank, mixed, expected in cases:
            factors = [{'id': 'g', 'family': family, 'rank': rank}]
            reps = {'g': {'dynkin': [1] + [0] * (rank - 1)}}
            if mixed:
                factors.append({'id': 'u', 'family': 'U1', 'rank': 1})
                reps['u'] = {'charge': '2'}
            source = specification(factors, [{'copies': 1, 'lorentz': WEYL, 'reality': 'none',
                                              'gauge_representations': reps}])
            with self.subTest(family=family, rank=rank):
                self.assertEqual(_canonicalize_with_trace(source)['fingerprint'], expected)
                with patch('bsm_atlas.catalogue_identity.LEGACY_EXHAUSTIVE_CHOICES', 0), patch(
                        'bsm_atlas.factor_orbits.stabilizer_plan', return_value=(None, None, MAX_CANONICAL_CHOICES + 1)):
                    self.assertEqual(_canonicalize_with_trace(source)['fingerprint'], expected)

    def test_incomplete_search_raises_instead_of_returning_an_incumbent(self):
        direct = ('{"dynkin":[0]}',) * 4
        fields = [(direct, direct, {}, {}, False, 'tail', 1)]
        with self.assertRaisesRegex(IncompleteContent, 'search exceeds safe bound'):
            list(bounded_actions(fields, [(0, 1, 2, 3)], set(), 20))


if __name__ == '__main__':
    unittest.main()
