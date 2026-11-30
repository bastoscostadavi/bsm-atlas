import importlib.util
import json
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from bsm_atlas.build import main_data
from bsm_atlas.web_bundle import make_bundle

spec=importlib.util.spec_from_file_location('refresh_authors',Path(__file__).resolve().parents[1]/'scripts/refresh_published_authors.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class RefreshPublishedAuthorsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.site=self.root/'site';self.site.mkdir()
        source={'schema_version':'bsm-atlas-1','papers':[{'id':'p','arxiv':'2401.00001v1',
            'title':'Paper','authors':'A. Author, .'}],
            'entries':[{'id':'one','name':'One',
                'specification':json.loads(Path('atlas/examples/two-higgs-doublets.json').read_text()),
                'references':[{'paper_id':'p'}],
                'contributions':[{'id':'event','action':'added','at':'2026-11-27T12:00:00Z',
                    'actor':{'kind':'ai','name':'Agent','provider':'openai','model':'model'}}]}]}
        self.source=self.root/'catalogue.json';self.source.write_text(json.dumps(source))
        data=main_data(source,include_properties=False)
        annotations={kind:{'categories':[],kind:[],'assessed':[],'links':{}} for kind in ('problems','mechanisms')}
        source_hash=sha256(self.source.read_bytes()).hexdigest()
        files=make_bundle(data,annotations,source_sha256=source_hash)
        for path,raw in files.items():
            target=self.site/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        (self.site/'index.html').write_text('<script src="atlas-bootstrap.js?v=old"></script>\n')
        self.snapshot=self.root/'snapshot.json'
        self.snapshot.write_text(json.dumps({'sources':{'catalogue.json':{'sha256':source_hash}},
            'downloads':{'authors':'https://example.org/new-authors.csv.gz'}}))

    def manifest(self):
        name=json.loads((self.site/'atlas-bootstrap.js').read_text().split(' = ',1)[1].strip().removesuffix(';'))
        return json.loads((self.site/name).read_bytes())

    def records(self,manifest,kind):
        routes=json.loads((self.site/manifest['records'][kind]).read_bytes())
        return {k:v for path in routes.values() for k,v in json.loads((self.site/path).read_bytes()).items()}

    def test_refresh_preserves_science_and_contributions_and_updates_downloads(self):
        before=self.manifest();bodies=self.records(before,'entries')
        data=module.refresh(self.site,self.source,self.snapshot)
        after=self.manifest()
        self.assertEqual(bodies,self.records(after,'entries'))
        for key in set(before)-{'authors','catalogue','records'}:self.assertEqual(before[key],after[key])
        for key in set(before['records'])-{'author_credits','entries'}:
            self.assertEqual(before['records'][key],after['records'][key])
        self.assertEqual([a['name'] for a in data['authors']],['A. Author'])
        author=json.loads((self.site/after['authors']).read_bytes())[0]
        self.assertEqual(author['entryCount'],1);self.assertNotIn('creditCount',author)
        summary=json.loads((self.site/after['catalogue']).read_bytes())
        self.assertEqual(summary['downloads']['authors'],'https://example.org/new-authors.csv.gz')
        first={p.relative_to(self.site):p.read_bytes() for p in self.site.rglob('*') if p.is_file()}
        module.refresh(self.site,self.source,self.snapshot)
        self.assertEqual(first,{p.relative_to(self.site):p.read_bytes() for p in self.site.rglob('*') if p.is_file()})

    def test_mismatched_source_is_rejected_before_writing(self):
        before={p.relative_to(self.site):p.read_bytes() for p in self.site.rglob('*') if p.is_file()}
        self.source.write_text(self.source.read_text()+'\n')
        with self.assertRaises(ValueError):module.refresh(self.site,self.source,self.snapshot)
        self.assertEqual(before,{p.relative_to(self.site):p.read_bytes() for p in self.site.rglob('*') if p.is_file()})
