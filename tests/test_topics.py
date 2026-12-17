"""Literal title/abstract navigation, version binding and coverage semantics."""
import gzip
import json
from pathlib import Path
import tempfile
import unittest
from bsm_atlas import topics


class TopicTests(unittest.TestCase):
    def setUp(self):
        self.dictionary = json.loads(topics.DICTIONARY.read_text())
        self.terms = topics.compile_terms(self.dictionary)

    def found(self, title='', abstract='', **extra):
        return topics.matches({'title': title, 'abstract': abstract, **extra}, self.terms)

    def test_only_title_and_abstract_whole_phrases(self):
        hit = self.found(title='Dark-matter and TYPE-1 SEE-SAW', body='relaxion')
        self.assertIn('dark_matter', hit['problems'])
        self.assertIn('type_i_seesaw', hit['mechanisms'])
        self.assertNotIn('type_ii_seesaw', hit['mechanisms'])
        self.assertNotIn('relaxion', hit['mechanisms'])
        self.assertNotIn('dark_matter', self.found(title='Dark', abstract='matter')['problems'])
        self.assertNotIn('relaxion', self.found(title='relaxionized')['mechanisms'])
        self.assertNotIn('peccei_quinn', self.found(title='Axion dark matter')['mechanisms'])

    def test_variants_acronyms_and_negation_are_literal(self):
        hit = self.found(abstract='Without Peccei–Quinn symmetry, co-annihilation or freezein; CKM and MSW.')
        for term in ('peccei_quinn', 'coannihilation', 'freeze_in', 'kobayashi_maskawa', 'msw'):
            self.assertIn(term, hit['mechanisms'])
        self.assertFalse(self.found(title='DM FN CW PQ AD GM')['mechanisms'])
        self.assertNotIn('kobayashi_maskawa', self.found(title='ckm')['mechanisms'])
        self.assertEqual(topics.normalize('flavour symmetries'), topics.normalize('flavor symmetries'))

    def test_extract_only_visible_literal_abstract(self):
        abstract = 'We study dark matter and neutrino masses in a simple model.'
        tex = r'\newcommand{\hidden}{\begin{abstract}relaxion dark matter hidden words here\end{abstract}}'
        tex += '\n% \\begin{abstract}commented text should not count ever\\end{abstract}\n'
        tex += r'\title{Test}\begin{document}\begin{abstract}'+abstract+r'\end{abstract}\section{Introduction}relaxion'
        self.assertEqual(topics.abstract_from_tex(tex), abstract)
        self.assertEqual(topics.abstract_from_tex(r'\abstract{'+abstract+'}'), abstract)
        self.assertIsNone(topics.abstract_from_tex(r'\section{Introduction}'+abstract))
        self.assertIsNone(topics.abstract_from_tex(r'\begin{abstract}'+abstract+r'\end{abstract}\begin{abstract}'+abstract+' Different.'+r'\end{abstract}'))

    def test_reference_join_version_mismatch_and_partial_coverage(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            catalogue = {'entries': [
                {'id': 'one', 'references': [{'paper_id': 'p'}, {'paper_id': 'q'}]},
                {'id': 'two', 'references': [{'paper_id': 'p'}]},
                {'id': 'none', 'references': [{'paper_id': 'r'}]},
                {'id': 'historical', 'references': [{'paper_id': 'h'}]}],
                'papers': [{'id': 'p', 'arxiv': '2401.00001v1', 'title': 'Dark matter'},
                           {'id': 'q', 'arxiv': '2401.00002v1', 'title': 'Neutrino masses'},
                           {'id': 'r', 'arxiv': '2401.00003v1', 'title': 'Unrelated'},
                           {'id': 'h', 'arxiv': None, 'title': 'Dark matter'}]}
            spec = json.loads((topics.DICTIONARY.parent/'examples/two-higgs-doublets.json').read_bytes())
            for entry in catalogue['entries']:
                entry.update(specification=spec, spacetime={'algebra': 'Poincaré'})
            catalogue['entries'].append({'id': 'excluded', 'specification': {'matter': []},
                                         'spacetime': {'algebra': None, 'note': 'Unresolved'},
                                         'references': [{'paper_id': 'p'}]})
            source = root/'catalogue.json'; source.write_text(json.dumps(catalogue))
            metadata = root/'metadata.gz'
            metadata.write_bytes(gzip.compress(json.dumps({'papers': {
                'p': {'arxiv': '2401.00001v1', 'title': 'Dark matter', 'abstract': 'No relaxion is needed.'},
                'r': {'arxiv': '2401.00003v2', 'title': 'Unrelated', 'abstract': 'Dark matter'}
            }}).encode()))
            payload = topics.preview('problems', source, metadata)
            self.assertEqual(payload['links']['one']['dark_matter'], payload['links']['two']['dark_matter'])
            self.assertIn('neutrino_masses', payload['links']['one'])
            self.assertNotIn('none', payload['links'])
            self.assertNotIn('historical', payload['links'])
            self.assertNotIn('excluded', payload['coverage'])
            self.assertEqual(payload['assessed'], ['two'])
            self.assertEqual(payload['coverage']['one'], {'papers': 2, 'complete': 1})
            row = payload['links']['one']['dark_matter'][0]
            self.assertEqual(row['matches'], [{'field': 'title', 'alias': 'dark matter'}])
            self.assertNotIn('needsReview', row)

    def test_collector_uses_only_hash_verified_versioned_source(self):
        from hashlib import sha256
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root/'papers/2401/2401.00001v1'
            (directory/'source').mkdir(parents=True)
            raw = br'\begin{abstract}We study dark matter and its production in the early Universe.\end{abstract}'
            path = directory/'source/main.tex'; path.write_bytes(raw)
            meta = {'arxiv': '2401.00001', 'version': 'v1',
                    'files': [{'path': 'main.tex', 'sha256': sha256(raw).hexdigest()}]}
            (directory/'meta.json').write_text(json.dumps(meta))
            paper = {'id': 'p', 'arxiv': '2401.00001v1', 'title': 'Test'}
            self.assertEqual(topics.collect_one((paper,root))[1]['abstract_status'], 'available')
            path.write_bytes(raw+b' changed')
            self.assertIsNone(topics.collect_one((paper,root))[1]['abstract'])
            meta['version'] = 'v2'; (directory/'meta.json').write_text(json.dumps(meta))
            self.assertIsNone(topics.collect_one((paper,root))[1]['abstract'])


if __name__ == '__main__':
    unittest.main()
