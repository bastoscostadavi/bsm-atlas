"""Exact Abelian changes of generators, with complete Atlas matter inventories."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bsm_atlas.abelian_basis import charge_presentation, match, screening_key
from bsm_atlas.build import database, main_data
from bsm_atlas.catalogue import FingerprintIndex, check, identity, ingest, normalize, prepare, validate
from bsm_atlas.completion_provenance import from_specification, refresh_flag, validate_assumptions
from bsm_atlas.entry_validation import IncompleteContent
from bsm_atlas.parameterized_entry import normalize_parameterized
from bsm_atlas.spacetime import SCALAR, SUPER, WEYL


def spectrum(charges, *, copies=None, parameters=(), constraints=()):
    factors = [{'id': f'u{i}', 'family': 'U1', 'rank': 1}
               for i in range(len(charges[0]))]
    rows = []
    for i, vector in enumerate(charges):
        rows.append({'lorentz': deepcopy(WEYL), 'reality': 'none',
                     'copies': copies[i] if copies is not None else i + 1,
                     'gauge_representations': {
                         factor['id']: {'charge': str(value)}
                         for factor, value in zip(factors, vector)}})
    result = {'schema_version': 'field-content-2', 'inventory_complete': True,
              'gauge_factors': factors, 'matter': rows}
    if parameters:
        result.update(schema_version='field-content-3',
                      parameters={p: {'domain': 'integer'} for p in parameters},
                      constraints=list(constraints))
    return result


def sm_extension(second_column):
    # Both catalogue examples have three SM generations, three singlet Weyl
    # neutrinos, a scalar doublet, and a singlet scalar, in this row order.
    y = (1, -4, 2, -3, 6, 0, 3, 0)
    spec = spectrum(list(zip(y, second_column)), copies=(3,) * 6 + (1, 1))
    spec['gauge_factors'][:0] = [{'id': 'c', 'family': 'A', 'rank': 2},
                                 {'id': 'w', 'family': 'A', 'rank': 1}]
    for i, row in enumerate(spec['matter']):
        colour = ([1, 0] if i == 0 else [0, 1] if i in (1, 2) else [0, 0])
        row['gauge_representations'].update(c={'dynkin': colour},
                                             w={'dynkin': [int(i in (0, 3, 6))]})
        if i >= 6:
            row.update(lorentz=deepcopy(SCALAR), reality='real_module')
    return spec


def theory(slug, spec, paper):
    return {'id': slug, 'name': slug, 'spacetime': {'algebra': 'Poincaré'},
            'specification': normalize(spec), 'references': [{'paper_id': paper}]}


def catalogue(entry):
    return {'schema_version': 'bsm-atlas-1', 'entries': [entry],
            'papers': [{'id': p, 'arxiv': f'2501.0000{i}v1', 'authors': 'A', 'title': p}
                       for i, p in enumerate(('p1', 'p2'), 1)]}


class AbelianBasisTests(unittest.TestCase):
    def assertMatch(self, a, b):
        a, b = normalize(a), normalize(b)
        self.assertEqual(screening_key(a), screening_key(b))
        self.assertIsNotNone(match(b, a))
        witness = match(a, b)
        self.assertIsNotNone(witness)
        return witness

    def assertDistinct(self, a, b):
        a, b = normalize(a), normalize(b)
        self.assertIsNone(match(a, b))
        self.assertIsNone(match(b, a))

    def test_tied_horizontal_charges_keep_relative_signs_and_multiplicities(self):
        # The quark sector of the horizontal U(1) example has two charge magnitudes.
        copies = (2, 1, 2, 1, 2, 1)
        charges = (1, -2, -1, 2, -1, 2)
        for sign in (1, -1):
            spec = spectrum([(sign * q,) for q in charges], copies=copies)
            rows = normalize(spec)['matter']
            self.assertEqual([(r['copies'], int(r['gauge_representations']['u0']['charge']))
                              for r in rows], list(zip(copies, (-1, 2, 1, -2, 1, -2))))

    def test_standard_display_is_independent_of_the_rational_generator_basis(self):
        original = [(1, 0), (0, 1), (2, -1)]
        changed = [('1/2', 1), (1, 1), (0, 1)]
        expected = [['1', '0'], ['0', '1'], ['2', '-1']]
        for charges in (original, changed):
            spec = spectrum(charges)
            basis = charge_presentation(spec)
            self.assertEqual([basis.apply(row) for row in charges], expected)
            self.assertEqual(prepare(spec)['charge_presentation']['charges'], expected)

    def test_standard_display_preserves_the_generator_count_and_rank_one_sign(self):
        dependent = [(2, 4, 0), (-2, -4, 0), (0, 0, 0)]
        dependent_basis = charge_presentation(spectrum(dependent))
        self.assertEqual([dependent_basis.apply(row) for row in dependent],
                         [['1', '0', '0'], ['-1', '0', '0'], ['0', '0', '0']])
        neutral = [(0, 0), (0, 0)]
        neutral_basis = charge_presentation(spectrum(neutral))
        self.assertEqual([neutral_basis.apply(row) for row in neutral], [['0', '0'], ['0', '0']])
        rank_one = [('-1/3',), ('1',), ('-2',)]
        one_basis = charge_presentation(spectrum(rank_one))
        self.assertEqual([one_basis.apply(row) for row in rank_one], [['1'], ['-3'], ['6']])

    def test_website_preserves_evidence_coordinates_with_displayed_charge_columns(self):
        source = theory('basis-display', spectrum([(1, 1), (1, -1), (3, -1)]), 'p1')
        spec = source['specification']
        source['references'][0]['assumed_parts'] = from_specification(spec, {
            'coordinates': 'specification', 'gauge_factors': [], 'matter': [],
            'representations': [{'row': 0, 'factor': 'u0'}],
        })
        refresh_flag(source)
        record = main_data(catalogue(source))['entries'][0]
        self.assertEqual(record['specification'], spec)
        self.assertEqual(record['identity']['fingerprint'], identity(spec)['fingerprint'])
        self.assertEqual(record['references'], source['references'])
        validate_assumptions(record['references'][0], spec)
        self.assertEqual([factor['role'] for factor in record['regime']['factors']], ['1', '2'])
        self.assertEqual([[cell['value'] for cell in row['components']]
                          for row in record['regime']['rows']], [['1', '0'], ['0', '1'], ['1', '2']])
        self.assertEqual(record['regime']['abelianBasis']['transform'], [['1/2', '1/2'], ['1/2', '-1/2']])
        self.assertTrue(record['completionRegime']['rows'])

    def test_multiplets_use_evidence_basis_and_components_use_display_basis(self):
        spec = spectrum([(0, 0), (1, 1), (1, -1)], copies=(2, 1, 1))
        for field in tuple(spec['matter'][1:]):
            spec['matter'].append({**deepcopy(field), 'lorentz': deepcopy(SCALAR), 'reality': 'real_module'})
        source = theory('abelian-super-display', spec, 'p1')
        source['spacetime'] = {'algebra': SUPER, 'N': 1}
        record = main_data(catalogue(source))['entries'][0]
        self.assertNotIn('superRows', record['regime'])
        self.assertEqual({tuple(cell['value'] for cell in row['components'])
                          for row in record['regime']['rows']}, {('0', '0'), ('1', '0'), ('0', '1')})
        self.assertEqual({tuple(row['gauge_representations'][key]['charge'] for key in ('u0', 'u1'))
                          for row in record['spacetime']['multiplets']}, {('1', '1'), ('1', '-1')})

    def test_published_shear_and_index_five_basis(self):
        # minimal-ux-xh-minus-2 -> conformal-u1prime-xh2, x' = y + x.
        # minimal-bl-pure -> minimal-u1-r-b-minus-l-three-neutrinos, x' = 5b - y.
        examples = [
            ((0, 1, -1, 0, -1, 1, -1, 2), (1, -3, 1, -3, 5, 1, 2, 2)),
            ((1, -1, -1, -3, 3, 3, 0, 6), (4, -1, -7, -12, 9, 15, -3, 30)),
        ]
        for before, after in examples:
            with self.subTest(before=before):
                a, b = sm_extension(before), sm_extension(after)
                self.assertNotEqual(identity(a)['fingerprint'], identity(b)['fingerprint'])
                b['matter'].reverse()
                b['gauge_factors'].reverse()
                self.assertMatch(a, b)

    def test_exact_rational_witness_and_nonmatch_of_same_rank(self):
        # Unique multiplicities anchor the row correspondence, so the inverse
        # map must contain halves even though both displayed columns are primitive.
        a = spectrum([(1, 1), (1, -1), (3, -1)])
        b = spectrum([(1, 0), (0, 1), (1, 2)])
        witness = self.assertMatch(a, b)
        matrix = [[Fraction(x) for x in row] for row in witness['matrix']]
        self.assertEqual(matrix, [[Fraction(1, 2), Fraction(1, 2)],
                                  [Fraction(1, 2), Fraction(-1, 2)]])
        self.assertDistinct(b, spectrum([(1, 0), (0, 1), (1, 3)]))
        large = 10**24
        self.assertDistinct(spectrum([(1, 0), (0, 1), (large, 1)]),
                            spectrum([(1, 0), (0, 1), (large + 1, 1)]))

    def test_dependent_generators_and_zero_charge_directions(self):
        a = spectrum([(1, 0), (-2, 0), (0, 0)])
        b = spectrum([(1, 1), (-2, -2), (0, 0)])
        witness = self.assertMatch(a, b)
        (p, q), (r, s) = [[Fraction(x) for x in row] for row in witness['matrix']]
        self.assertNotEqual(p*s - q*r, 0)
        self.assertDistinct(a, spectrum([(1,), (-2,), (0,)]))
        self.assertDistinct(a, spectrum([(1, 0), (-2, 0), (0, 1)]))
        neutral = spectrum([(0, 0), (0, 0)])
        self.assertMatch(neutral, neutral)

    def test_scalar_full_dual_and_oriented_weyl(self):
        a = spectrum([(1, 0), (0, 1), (1, 2), (1, 3)])
        b = spectrum([(1, 0), (-1, 1), (-1, 2), (-2, 3)])
        for spec in (a, b):
            spec['gauge_factors'].insert(0, {'id': 'c', 'family': 'A', 'rank': 2})
            for row in spec['matter']:
                row['gauge_representations']['c'] = {'dynkin': [1, 0]}
            spec['matter'][-1].update(lorentz=deepcopy(SCALAR), reality='real_module')
        # Normalization reverses both charges and conjugates the colour of b's scalar.
        self.assertMatch(a, b)
        wrong = deepcopy(b)
        wrong['matter'][-1]['gauge_representations']['c']['dynkin'] = [0, 1]
        self.assertDistinct(a, wrong)
        wrong = deepcopy(b)
        for key in ('u0', 'u1'):
            charge = wrong['matter'][2]['gauge_representations'][key]
            charge['charge'] = str(-int(charge['charge']))
        # A sign on one Weyl row preserves its norm and the Gram matrix.
        # Passing the catalogue's screening step is insufficient for a match.
        self.assertEqual(screening_key(normalize(a)), screening_key(normalize(wrong)))
        self.assertDistinct(a, wrong)
        for row in b['matter']:
            row['gauge_representations']['c']['dynkin'].reverse()
        self.assertMatch(a, b)

    def test_indistinguishable_rows_can_permute_and_split(self):
        a = spectrum([(1, 0), (0, 1), (1, 2), (3, 7)], copies=[2]*4)
        b = spectrum([(1, 1), (0, 1), (1, 3), (3, 10)], copies=[2]*4)
        b['matter'][2]['copies'] = 1
        b['matter'].insert(0, deepcopy(b['matter'][2]))
        b['matter'].reverse()
        self.assertMatch(a, b)
        b['matter'][0]['copies'] += 1
        self.assertDistinct(a, b)

    def test_symbolic_identity_requires_one_constant_map_for_all_monomials(self):
        a = spectrum([(1, 0), (0, 'z'), ('z**2', 1)], parameters=('z',))
        b = spectrum([(1, 1), (0, 't'), ('t**2', 't**2 + 1')], parameters=('t',))
        self.assertMatch(a, b)
        # Every specialization is a shear, but the needed shear coefficient is z.
        pointwise = spectrum([(1, 'z'), (0, 'z'), ('z**2', 'z**3 + 1')], parameters=('z',))
        self.assertDistinct(a, pointwise)
        b['constraints'] = ['t != 0']
        self.assertDistinct(a, b)
        self.assertDistinct(a, spectrum([(1, 0), (0, 1), (1, 1)]))

    def test_symmetric_parameter_rows_allow_a_bounded_exact_nonmatch(self):
        names = tuple(f'p{i}' for i in range(7))
        left = normalize_parameterized(spectrum(
            [(1, 0), (0, 1), (1, 2)] + [(0, name) for name in names],
            copies=[2, 3, 4] + [1] * len(names), parameters=names))
        right = deepcopy(left)
        right['matter'][2]['gauge_representations']['u0']['charge'] = '-1'
        right['matter'][2]['gauge_representations']['u1']['charge'] = '-2'
        self.assertEqual(screening_key(left), screening_key(right))
        # Seven interchangeable parameters formerly required 7! exact checks.
        with patch('bsm_atlas.abelian_basis.MAX_SEARCH', 100):
            self.assertIsNone(match(left, right))

    def test_joint_permutations_of_parameters_and_isomorphic_simple_factors(self):
        a = spectrum([('p', 0), (0, 'q'), ('p*q', 1)],
                     parameters=('p', 'q'), constraints=['p < q'])
        b = spectrum([('s', 's'), (0, 'r'), ('r*s', 'r*s + 1')],
                     parameters=('r', 's'), constraints=['s < r'])
        for spec, left, right in ((a, 'weak', 'dark'), (b, 'dark', 'weak')):
            spec['gauge_factors'][:0] = [
                {'id': key, 'family': 'A', 'rank': 1} for key in ('weak', 'dark')]
            for i, row in enumerate(spec['matter']):
                row['gauge_representations'][left] = {'dynkin': [int(i == 0)]}
                row['gauge_representations'][right] = {'dynkin': [int(i != 0)]}
        self.assertMatch(a, b)
        b['constraints'] = ['s > r']
        self.assertDistinct(a, b)

    def test_sqlite_lookup_and_ingestion_reuse_original_theory(self):
        numeric = (spectrum([(1, 0), (0, 1), (1, 2)]),
                   spectrum([(1, 1), (0, 1), (1, 3)]))
        symbolic = (spectrum([(1, 0), (0, 'z'), ('z**2', 1)], parameters=('z',)),
                    spectrum([(1, 1), (0, 'n'), ('n**2', 'n**2+1')], parameters=('n',)))
        for kind, (left, right) in [('numeric', numeric), ('symbolic', symbolic)]:
            old = theory('original', left, 'p1')
            incoming = theory('new-coordinates', right, 'p2')
            if kind == 'symbolic':
                incoming['references'][0]['parameter_names'] = {'n': 'z1'}
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                data = catalogue(old)
                path = Path(directory) / 'atlas.sqlite'
                database(path, main_data(data))
                self.assertEqual([m['entry_id'] for m in check(right, path)['matches']], ['original'])
                for batch in (False, True):
                    with self.subTest(batch=batch):
                        work = deepcopy(data)
                        index = {identity(old['specification'])['fingerprint']:work['entries'][0]} if batch else None
                        merged, key = ingest(work, incoming, _fingerprints=index)
                        self.assertEqual(key, 'original')
                        merged, key = ingest(merged, incoming, _fingerprints=index)
                        validate(merged)
                        self.assertEqual(len(merged['entries']), 1)
                        saved = merged['entries'][0]
                        self.assertEqual(saved['specification'], old['specification'])
                        self.assertEqual([a['id'] for a in saved['aliases']], ['new-coordinates'])
                        self.assertEqual(saved['references'], old['references'] + incoming['references'])

    def test_source_basis_charge_assumptions_survive_reconciliation_and_replay(self):
        old = theory('original', spectrum([(1, 0), (0, 1), (1, 2)]), 'p1')
        incoming = theory('new-coordinates', spectrum([(1, 1), (0, 1), (1, 3)]), 'p1')
        incoming['references'][0]['locators'] = ['Table 2']
        for entry, axis in ((old, 'u0'), (incoming, 'u1')):
            entry['references'][0]['assumed_parts'] = from_specification(
                entry['specification'], {'coordinates':'specification', 'gauge_factors':[],
                                         'matter':[], 'representations':[{'row':2,'factor':axis}]})
            refresh_flag(entry)
        data, _ = ingest(catalogue(old), incoming)
        data, _ = ingest(data, incoming)
        validate(data)
        reference = data['entries'][0]['references'][0]
        parts = reference['assumed_parts']
        self.assertEqual(reference['locators'], ['Table 2'])
        self.assertEqual(parts['coordinates'], 'source-bases-1')
        self.assertEqual(parts['fingerprint'], identity(old['specification'])['fingerprint'])
        self.assertEqual(len(parts['assessments']), 2)
        recorded = {item['assumed_parts']['fingerprint']:item for item in parts['assessments']}
        for entry in (old, incoming):
            spec = entry['specification']
            assessment = recorded[identity(spec)['fingerprint']]
            self.assertEqual(assessment['assumed_parts'], entry['references'][0]['assumed_parts'])
            self.assertEqual(assessment.get('specification', old['specification']), spec)
        forged = deepcopy(reference)
        forged['assumed_parts']['assessments'][0]['assumed_parts']['fingerprint'] = '0'*64
        with self.assertRaises(IncompleteContent):
            validate_assumptions(forged, old['specification'])

    def test_matching_components_in_distinct_spacetime_assignments(self):
        # Two neutral gauginos and three types of chiral multiplets furnish a
        # valid N=1 assignment. A source may specify only ordinary Poincaré.
        a = spectrum([(0, 0), (1, 0), (0, 1), (1, 2)], copies=(2, 1, 2, 3))
        b = spectrum([(0, 0), (1, 1), (0, 1), (1, 3)], copies=(2, 1, 2, 3))
        for spec in (a, b):
            for field in spec['matter'][1:]:
                scalar = deepcopy(field)
                scalar.update(lorentz=deepcopy(SCALAR), reality='real_module')
                spec['matter'].append(scalar)
        ordinary = theory('ordinary', a, 'p1')
        ordinary_in_b = theory('ordinary-in-b', b, 'p2')
        supersymmetric = theory('supersymmetric', b, 'p2')
        supersymmetric['spacetime'] = {'algebra':'super-Poincaré', 'N':1}
        supersymmetric_in_a = theory('susy-in-a', a, 'p1')
        supersymmetric_in_a['spacetime'] = deepcopy(supersymmetric['spacetime'])
        for mode in ('single', 'batch', 'mapping'):
            with self.subTest(mode=mode):
                data = catalogue(deepcopy(ordinary))
                index = None
                if mode == 'batch':
                    index = FingerprintIndex(data['entries'])
                elif mode == 'mapping':
                    index = {identity(ordinary['specification'])['fingerprint']:data['entries'][0]}
                for candidate, expected in [(ordinary_in_b, 'ordinary'), (supersymmetric, 'supersymmetric'),
                                            (supersymmetric_in_a, 'supersymmetric'), (ordinary_in_b, 'ordinary'),
                                            (supersymmetric_in_a, 'supersymmetric')]:
                    data, key = ingest(data, candidate, _fingerprints=index)
                    self.assertEqual(key, expected)
                self.assertEqual(len(data['entries']), 2)
                if index is not None:
                    for entry in data['entries']:
                        self.assertIs(index[identity(entry['specification'])['fingerprint']], entry)
                validate(data)


if __name__ == '__main__':
    unittest.main()
