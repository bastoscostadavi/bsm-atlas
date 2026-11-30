"""The simplified export retains bibliography, scientific data and actor history."""
from contextlib import closing
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from bsm_atlas.build import database, entry_csv, main_data
from bsm_atlas.web_bundle import make_bundle, public_review


class AttributionExports(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'catalogue.sqlite'
        self.event={'id':'event','action':'added','at':'2026-11-27T12:00:00Z',
            'recorded_at':'2026-11-27T12:00:01Z',
            'actor':{'kind':'ai','name':'Extraction agent','provider':'openai','model':'test-model'}}
        self.source={'schema_version':'bsm-atlas-1',
            'papers':[{'id':'p','arxiv':'hep-ph/0011335v3','title':'Paper','authors':'Paper Author',
                       'extractor':{'provider':'openai','model':'test-model','reasoning':'medium'}}],
            'entries':[{'id':'model','name':'Model',
                'specification':json.loads(Path('atlas/examples/two-higgs-doublets.json').read_text()),
                'aliases':[{'id':'old-model','name':'Older model name'}],
                'references':[{'paper_id':'p','locators':['Section 2']}],
                'contributions':[deepcopy(self.event)]}]}
        self.data=main_data(self.source,include_properties=False)
        self.data['entries'][0]['properties']={'anomalies':{'perturbative':{'status':'cancels'},'global':{'status':'not_assessed'}},
            'parameters':{'total':{'value':None},'physical':{'value':None}}}
        database(self.path,self.data)

    def test_exact_table_and_column_contract(self):
        with closing(sqlite3.connect(self.path)) as con:
            tables={row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertEqual(tables,{'metadata','authors','entry_authors','papers','entries','entry_papers','aliases',
                'gauge_factors','matter','matter_representations','entry_parameters','entry_constraints','entry_properties',
                'semisimple_algebras','full_gauge_algebras','nonabelian_cores','entry_contributions'})
            self.assertEqual([r[1] for r in con.execute('PRAGMA table_info(authors)')],['author_id','name','orcid'])
            self.assertEqual([r[1] for r in con.execute('PRAGMA table_info(entry_authors)')],['entry_id','author_id'])
            self.assertEqual(con.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(con.execute('PRAGMA foreign_key_check').fetchall(),[])
        self.assertEqual(self.data['schema_version'],'bsm-atlas-export-2')
        self.assertEqual(set(self.data['authors'][0]),{'id','name','orcid'})
        self.assertEqual(set(self.data['entry_authors'][0]),{'entry_id','author_id'})

    def test_paper_contains_resolved_dates_url_and_extractor(self):
        with closing(sqlite3.connect(self.path)) as con:
            self.assertEqual(con.execute('SELECT url,date,date_precision,author_names_json,extractor_provider,extractor_model,extractor_reasoning FROM papers').fetchone(),
                ('https://arxiv.org/abs/hep-ph/0011335v3','2000-11','month',None,'openai','test-model','medium'))

    def test_aliases_groups_and_exact_specification_survive(self):
        entry=self.data['entries'][0]
        with closing(sqlite3.connect(self.path)) as con:
            self.assertEqual(con.execute('SELECT * FROM aliases').fetchone(),('old-model','model','Older model name'))
            self.assertEqual(json.loads(con.execute('SELECT specification_json FROM entries').fetchone()[0]),entry['specification'])
            self.assertEqual(json.loads(con.execute('SELECT properties_json FROM entry_properties').fetchone()[0]),entry['properties'])
            self.assertEqual(con.execute('SELECT semisimple_id,full_algebra_id,core_id FROM entries').fetchone(),
                (entry['semisimpleId'],entry['fullAlgebraId'],entry['coreId']))
            for table,groups in [('semisimple_algebras',self.data['semisimpleAlgebras']),('full_gauge_algebras',self.data['fullAlgebras']),('nonabelian_cores',self.data['cores'])]:
                self.assertEqual(json.loads(con.execute('SELECT canonical_json FROM '+table).fetchone()[0]),groups[0]['canonical'])

    def test_contributor_and_both_timestamps_stay_separate(self):
        with closing(sqlite3.connect(self.path)) as con:
            self.assertEqual(con.execute('SELECT action,occurred_at,actor_kind,provider,model FROM entry_contributions').fetchone(),
                ('added',self.event['at'],'ai','openai','test-model'))
            self.assertEqual(json.loads(con.execute('SELECT contribution_json FROM entry_contributions').fetchone()[0]),self.event)
            self.assertEqual(con.execute('SELECT name FROM authors').fetchall(),[('Paper Author',)])
        row=next(csv.DictReader(io.StringIO(entry_csv(self.data))))
        self.assertEqual(json.loads(row['contributions_json']),[self.event])
        self.assertEqual((row['authors'],row['paper_date'],row['paper_url']),('Paper Author','2000-11','https://arxiv.org/abs/hep-ph/0011335v3'))
        self.assertNotIn('role',row);self.assertNotIn('attribution_json',row);self.assertNotIn('review_json',row)

    def test_pair_primary_key_foreign_keys_and_orcid_uniqueness(self):
        author_id=self.data['authors'][0]['id']
        with closing(sqlite3.connect(self.path)) as con:
            con.execute('PRAGMA foreign_keys=ON')
            for pair in [('model',author_id),('missing-entry',author_id),('model','missing-author')]:
                with self.subTest(pair=pair),self.assertRaises(sqlite3.IntegrityError):
                    con.execute('INSERT INTO entry_authors VALUES (?,?)',pair)
            for author in [('blank-name',' ',None),('blank-orcid','Author',' ')]:
                with self.subTest(author=author),self.assertRaises(sqlite3.IntegrityError):
                    con.execute('INSERT INTO authors VALUES (?,?,?)',author)
            con.execute('INSERT INTO authors VALUES (?,?,?)',('known','Known Author','0000-0002-1825-0097'))
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute('INSERT INTO authors VALUES (?,?,?)',('duplicate','Other spelling','0000-0002-1825-0097'))

    def test_entry_bodies_keep_credit_and_history_out_of_bootstrap(self):
        annotations={kind:{'categories':[],kind:[],'assessed':[],'links':{}} for kind in ('problems','mechanisms')}
        files=make_bundle(self.data,annotations,source_sha256='a'*64)
        manifest=json.loads(next(raw for name,raw in files.items() if name.startswith('data/manifest-')))
        summary=json.loads(files[manifest['catalogue']])
        self.assertNotIn('contributions',summary['entries'][0])
        routes=json.loads(files[manifest['records']['entries']])
        bodies={key:value for path in routes.values() for key,value in json.loads(files[path]).items()}
        self.assertEqual(bodies['model']['contributions'],[self.event])
        self.assertEqual(bodies['model']['author_credit']['authors'],['Paper Author'])
        self.assertNotIn('attribution',bodies['model']);self.assertNotIn('attribution_review',bodies['model'])

    def test_legacy_review_projection_does_not_expose_private_paths(self):
        review=public_review({'decision':'needs_evidence','model':'model','reviewed_at':'2026-11-27',
            'sources':[{'source_id':'s','url':'https://example.org/p','pdf_path':'/Users/private/source.pdf',
                        'metadata':{'title':'Paper','corpus_meta':'/private/tmp/meta'}}],
            'findings':'private-debug','unvalidated_response':'private-debug',
            'followups':[{'reason':'Follow a citation','followup':{'citation':'[1]','pdf_path':'/private/tmp/secret'}}]})
        self.assertEqual(review['sources'][0]['metadata'],{'title':'Paper'})
        for private in ('/Users/','/private/','private-debug','pdf_path','corpus_meta'):
            self.assertNotIn(private,json.dumps(review))
