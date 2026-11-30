"""Report-component authorship must bind an exact retained heading and byline."""
import copy
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from bsm_atlas.attribution_browsing import recorded_browsing_sources

class ComponentAttributionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'source.txt'
        self.text='\\chapter{A new construction}\n\\label{model}\n{\\it J.~Doe, A.~Smith and H.-S.~Lee}\nModel definition.\n'
        self.path.write_text(self.text)
        self.proposal={'source_id':'report','title':'A new construction','authors':['J. Doe','A. Smith','H.-S. Lee'],'url':'https://arxiv.org/abs/2001.00001v1','date':'2020-01','date_precision':'month','date_basis':'submission'}
        self.source={**self.proposal,'title':'Collected working group report','primary':True,'access':'full_text','read_scope':'relevant_sections','local_text_path':str(self.path),'text_sha256':sha256(self.path.read_bytes()).hexdigest(),'sections_checked':['Named chapter']}
    def result(self):return {'proposals':[self.proposal],'sources':[self.source]}
    def test_exact_chapter_author_credit_retains_container_title(self):
        before=copy.deepcopy(self.result());source=recorded_browsing_sources(self.result())[0]
        self.assertEqual(source['metadata']['title'],'A new construction')
        self.assertEqual(source['metadata']['container_title'],'Collected working group report')
        self.assertEqual(source['provenance']['component_authorship']['component_heading_line'],1)
        self.assertEqual(self.result(),before)
    def test_changed_source_cannot_prove_component(self):
        self.path.write_text('changed')
        with self.assertRaisesRegex(ValueError,'hash mismatch'):recorded_browsing_sources(self.result())
    def test_report_contributors_cannot_replace_component_authors(self):
        self.proposal['authors']=['Other Author'];self.source['authors']=['Other Author']
        with self.assertRaises(ValueError):recorded_browsing_sources(self.result())
    def test_title_mention_without_immediate_author_binding_rejected(self):
        self.path.write_text('\\chapter{A new construction}\nNo author byline.\n');self.source['text_sha256']=sha256(self.path.read_bytes()).hexdigest()
        with self.assertRaises(ValueError):recorded_browsing_sources(self.result())
    def test_unretained_or_ambiguous_heading_rejected(self):
        self.source.pop('local_text_path')
        with self.assertRaises(ValueError):recorded_browsing_sources(self.result())
        self.source['local_text_path']=str(self.path);self.path.write_text(self.text+self.text);self.source['text_sha256']=sha256(self.path.read_bytes()).hexdigest()
        with self.assertRaises(ValueError):recorded_browsing_sources(self.result())

if __name__=='__main__':unittest.main()
