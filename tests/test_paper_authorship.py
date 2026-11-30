import csv
from copy import deepcopy
import io
import unittest
from bsm_atlas.paper_authorship import attach,data,author_names
from bsm_atlas.author_directory import directory
from bsm_atlas.build import main_data,entry_csv,database
from bsm_atlas.catalogue import validate,identity,normalize
from bsm_atlas.web_bundle import make_bundle
from pathlib import Path
import json
import sqlite3
import tempfile


class PaperAuthorshipTests(unittest.TestCase):
    def test_punctuation_is_not_an_author(self):
        self.assertEqual(author_names({'id':'p','authors':'A. Author, B. Writer, .'}),['A. Author','B. Writer'])
        self.assertEqual(author_names({'id':'p','author_names':['A. Author','.','...','—'],'authors':'A. Author, .'}),['A. Author'])
        self.assertEqual(author_names({'id':'p','authors':'李明, A. Author'}),['李明','A. Author'])
        with self.assertRaises(ValueError):author_names({'id':'p','authors':'.'})
        out=data([{'id':'e','author_credit':{'authors':['A. Author','.'],'paper_id':'p',
            'url':'https://example.org/p','date':'2000','date_precision':'year'}}])
        self.assertEqual([a['name'] for a in out['authors']],['A. Author'])
        self.assertEqual(len(out['entry_authors']),1)

    def source(self):
        spec=normalize(json.loads(Path('atlas/examples/two-higgs-doublets.json').read_text()))
        return {'schema_version':'bsm-atlas-1','papers':[
            {'id':'new','arxiv':'hep-ph/9308234v2','title':'Later paper','authors':'Later Author'},
            {'id':'old','arxiv':'','url':'https://example.org/1973','title':'Earlier paper',
             'date':'1973-08-15','date_precision':'day','authors':'A. Author, B. Author','author_names':['A. Author','B. Author']}],
            'entries':[{'id':'model','name':'Model','specification':spec,'references':[{'paper_id':'new'},{'paper_id':'old'}]}]}

    def test_historical_paper_is_an_ordinary_reference_and_supplies_credit(self):
        source=self.source();validate(source)
        e=deepcopy(source['entries'][0]);e['attribution']={'notes':'Trash'};e['attribution_review']={'notes':'More trash'}
        attach(e,{p['id']:p for p in source['papers']})
        self.assertNotIn('attribution',e);self.assertNotIn('attribution_review',e)
        self.assertEqual(e['author_credit']['paper_id'],'old')
        self.assertEqual(e['author_credit']['authors'],['A. Author','B. Author'])
        out=data([e]);self.assertTrue(all(set(link)=={'entry_id','author_id'} for link in out['entry_authors']))
        e['name']='Model';index,credits=directory({'entries':[e],**out})
        self.assertEqual(credits[index[0]['id']][0]['source']['title'],'Earlier paper')

    def test_author_identity_and_link_do_not_depend_on_paper_or_activity(self):
        e={'id':'one','author_credit':{'authors':['A. Author',' A.  Author '],
            'paper_id':'p','url':'https://example.org/p','date':'2000','date_precision':'year'},
            'contributions':[{'id':'event','action':'added','at':'2026-11-27T12:00:00Z',
                'actor':{'kind':'ai','name':'Agent','provider':'openai','model':'model'}}]}
        before=deepcopy(e);first=data([e])
        self.assertEqual(len(first['authors']),1);self.assertEqual(len(first['entry_authors']),1)
        e['author_credit'].update(paper_id='older',url='https://example.org/older',date='1990')
        second=data([e])
        self.assertEqual(first['authors'],second['authors'])
        self.assertEqual(first['entry_authors'],second['entry_authors'])
        self.assertEqual(e['contributions'],before['contributions'])
        self.assertNotIn('date',second['entry_authors'][0])

    def test_sqlite_keeps_agent_history_out_of_authors(self):
        source=self.source()
        event={'id':'event','action':'added','at':'2026-11-27T12:00:00Z',
            'actor':{'kind':'ai','name':'Agent','provider':'openai','model':'model'}}
        source['entries'][0]['contributions']=[event]
        out=main_data(source,include_properties=False)
        out['entries'][0]['properties']={}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'data.sqlite';database(path,out)
            with sqlite3.connect(path) as con:
                self.assertEqual(con.execute('SELECT name FROM authors ORDER BY name').fetchall(),[('A. Author',),('B. Author',)])
                self.assertEqual(con.execute('SELECT count(*) FROM entry_authors').fetchone()[0],2)
                self.assertEqual(json.loads(con.execute('SELECT contribution_json FROM entry_contributions').fetchone()[0]),event)
                self.assertEqual(con.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_multiple_external_papers_round_trip_sqlite_and_clean_csv(self):
        source=self.source();source['papers'].append({**source['papers'][1],'id':'other','url':'https://example.org/other'})
        out=main_data(source,include_properties=False)
        for e in out['entries']:
            e['properties']={'anomalies':{'perturbative':{'status':'cancels'},'global':{'status':'not_assessed'}},'parameters':{'total':{'value':None},'physical':{'value':None}}}
        row=next(csv.DictReader(io.StringIO(entry_csv(out))))
        self.assertEqual(row['authors'],'A. Author; B. Author')
        self.assertNotIn('review_json',row);self.assertNotIn('attribution_json',row)
        annotations={kind:{'categories':[],kind:[],'assessed':[],'links':{}} for kind in ('problems','mechanisms')}
        files=make_bundle(out,annotations,source_sha256='a'*64)
        objects=[json.loads(raw) for name,raw in files.items() if name.endswith('.json')]
        self.assertTrue(any(isinstance(value,dict) and any(isinstance(v,dict) and v.get('author_credit',{}).get('paper_id')=='old' for v in value.values()) for value in objects))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'data.sqlite';database(path,out)
            with sqlite3.connect(path) as con:
                self.assertEqual(con.execute('SELECT count(*) FROM papers WHERE arxiv IS NULL').fetchone()[0],2)
                self.assertEqual(con.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('entry_attributions','entry_attribution_reviews','publication_details')").fetchone()[0],0)
                self.assertEqual(con.execute("SELECT url,date,date_precision,author_names_json FROM papers WHERE paper_id='old'").fetchone(),
                    ('https://example.org/1973','1973-08-15','day','["A. Author","B. Author"]'))

    def test_witness_is_bound_to_the_exact_inventory(self):
        source=self.source();ref=source['entries'][0]['references'][1]
        ref['inventory_witness']={'fingerprint':identity(source['entries'][0]['specification'])['fingerprint'],'model':'gpt-6.1-terra'}
        validate(source);ref['inventory_witness']['fingerprint']='0'*64
        with self.assertRaises(ValueError):validate(source)

    def test_external_paper_requires_url_and_date(self):
        for key in ('url','date','date_precision'):
            source=self.source();source['papers'][1].pop(key)
            with self.assertRaises(ValueError):validate(source)
