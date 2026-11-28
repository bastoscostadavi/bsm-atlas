import unittest
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from bsm_atlas.attribution_sources import _parts, _prepare_with_references, prepared_source


class AttributionSourceTests(unittest.TestCase):
    def test_parts_are_lossless_and_bounded_with_unicode_and_long_lines(self):
        text = 'αβγ\n' + 'é' * 100 + '\nend'
        parts = _parts(text, 19)
        self.assertEqual(''.join(p['text'] for p in parts), text)
        for part in parts:
            self.assertLessEqual(len(part['text'].encode()), 19)
            self.assertEqual(part['sha256'], sha256(part['text'].encode()).hexdigest())

    def test_inline_bibliography_restored(self):
        text = r'''\documentclass{article}
\begin{document}
A complete scientific claim.
\begin{thebibliography}{1}
\bibitem{early} The earlier paper.
\end{thebibliography}
\end{document}
'''
        assembled, _, meta = _prepare_with_references({'paper.tex': text})
        self.assertIn('The earlier paper.', assembled)
        self.assertIn('SOURCE BIBLIOGRAPHY: paper.tex, line 4', assembled)
        self.assertEqual(meta['bibliography_blocks_restored'], 1)

    def test_extensionless_source_is_verified_and_bibliography_retained(self):
        from bsm_atlas.corpus import paper_dir
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = paper_dir(root, 'hep-ph/9805273', 'v1')
            (target / 'source').mkdir(parents=True)
            body = ('\\documentclass{article}\n\\begin{document}\n' +
                    'The complete scientific inventory is specified here. ' * 20 +
                    '\n\\begin{thebibliography}{1}\n\\bibitem{earlier} Earlier primary paper.\n'
                    '\\end{thebibliography}\n\\end{document}\n').encode()
            path = target / 'source/main'; path.write_bytes(body)
            (target / 'meta.json').write_text(json.dumps({'arxiv':'hep-ph/9805273','version':'v1',
                'status':'ok','files':[{'path':'main','bytes':len(body),'sha256':sha256(body).hexdigest()}]}))
            paper = prepared_source('hep-ph/9805273v1', directory=root, root=root)
            self.assertIn('\\bibitem', paper['text'])
            self.assertEqual(''.join(p['text'] for p in paper['parts']), paper['text'])
            self.assertEqual(paper['provenance']['text_sha256'], sha256(paper['text'].encode()).hexdigest())
            self.assertEqual(paper['provenance']['kind'], 'verified_corpus_tex_with_references')
            self.assertEqual(path.read_bytes(), body)
            path.write_bytes(body.replace(b'inventory', b'inventorX'))
            with self.assertRaisesRegex(ValueError, 'source hash mismatch'):
                prepared_source('hep-ph/9805273v1', directory=root, root=root)


if __name__ == '__main__':
    unittest.main()
