"""Check the component expansion independently of the website presentation."""
from copy import deepcopy
import json
import unittest

from bsm_atlas.build import main_data
from bsm_atlas.catalogue import ROOT, IncompleteContent, identity, ingest, normalize
from bsm_atlas.completion_provenance import empty
from bsm_atlas.properties import assess, assess_entry
from bsm_atlas.spacetime import POINCARE, SCALAR, SUPER, WEYL, declared, multiplets, public_catalogue


def field(lorentz, reps, copies, reality):
    return {'lorentz': lorentz, 'gauge_representations': reps, 'copies': copies, 'reality': reality}


class SpacetimeTests(unittest.TestCase):
    def test_publication_and_intake_require_definite_assignments(self):
        spec = json.loads((ROOT / 'atlas/reference_spectra.json').read_text())['R_MSSM']['specification']
        paper = {'id': 'p', 'arxiv': '2401.00001v1', 'title': 'MSSM', 'authors': 'A. Author'}
        mssm = {'id': 'test-mssm', 'name': 'Test MSSM', 'specification': spec,
                'references': [{'paper_id': 'p'}]}
        resolved = {**mssm, 'spacetime': {'algebra': SUPER, 'N': 1, 'note': 'Audit evidence'}}
        uncertain = {**mssm, 'id': 'test-uncertain', 'spacetime': {'algebra': None, 'note': 'Audit evidence'}}
        source = {'schema_version': 'bsm-atlas-1', 'papers': [paper], 'entries': []}
        with self.assertRaisesRegex(IncompleteContent, 'definite spacetime assignment'):
            ingest(source, uncertain)
        stored, _ = ingest(source, resolved)
        expected = [{'algebra': SUPER, 'N': 1}]
        self.assertEqual([row['spacetime'] for row in stored['entries']], expected)
        public = public_catalogue({**source, 'entries': [resolved, uncertain]}, ROOT)
        self.assertEqual([row['id'] for row in public['entries']], ['test-mssm'])
        self.assertEqual([row['spacetime'] for row in public['entries']], expected)
        self.assertEqual(public['papers'], [paper])

    def test_publication_backfills_legacy_flags_without_editing_the_source(self):
        spec = normalize(json.loads((ROOT / 'atlas/examples/two-higgs-doublets.json').read_text()))
        hypercharge, = [f['id'] for f in spec['gauge_factors'] if f['family'] == 'U1']
        for row in spec['matter']:
            charge = row['gauge_representations'][hypercharge]
            charge['charge'] = str(-int(charge['charge']))
        source = {'schema_version': 'bsm-atlas-1',
                  'papers': [{'id': 'p', 'arxiv': '2401.00001v1', 'title': 'Test', 'authors': 'A'}],
                  'entries': [{'id': 'test', 'name': 'Example', 'specification': spec,
                               'references': [{'paper_id': 'p'}], 'spacetime': {'algebra': POINCARE}}]}
        original = deepcopy(source)
        public = public_catalogue(source, ROOT)
        entry, = public['entries']
        self.assertEqual(source, original)
        self.assertEqual(entry['specification'], normalize(spec))
        self.assertIs(entry['completion_assumed'], False)
        self.assertEqual(entry['references'][0]['assumed_parts'],
                         empty(identity(entry['specification'])['fingerprint']))
        self.assertEqual(public_catalogue(public, ROOT), public)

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

    def test_component_tables_and_properties_are_independent_of_audited_supersymmetry(self):
        adjoint = {'weak': {'dynkin': [2]}}
        spec = normalize({'schema_version': 'field-content-2', 'inventory_complete': True,
                          'gauge_factors': [{'id': 'weak', 'family': 'A', 'rank': 1}],
                          'matter': [field(WEYL, adjoint, 4, 'none'), field(SCALAR, adjoint, 6, 'real')]})
        paper = {'id': 'p', 'arxiv': '2401.00001v1', 'title': 'Example', 'authors': 'A. Author'}
        for n in (2, 4):
            with self.subTest(n=n):
                source = {'schema_version': 'bsm-atlas-1', 'papers': [paper], 'entries': [{
                    'id': 'example', 'name': 'Example', 'specification': spec,
                    'references': [{'paper_id': 'p'}], 'spacetime': {'algebra': SUPER, 'N': n}}]}
                result, = main_data(source)['entries']
                self.assertEqual(result['specification'], spec)
                matter = result['spacetime']['multiplets']
                self.assertEqual([(row['kind'], row['copies']) for row in matter],
                                 [('Hyper', 1)] if n == 2 else [])
                self.assertNotIn('superRows', result['regime'])
                self.assertEqual([(row['lorentz']['component'], row['copies'])
                                  for row in result['regime']['rows']], [('F', 4), ('S', 6)])
                self.assertEqual(result['properties'], assess(spec))
                self.assertEqual(result['properties'], assess_entry(source['entries'][0])['properties'])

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
