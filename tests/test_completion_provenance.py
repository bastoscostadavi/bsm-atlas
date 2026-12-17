"""Structural provenance follows the exact mathematical normalization."""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import json,sqlite3,tempfile,unittest
from bsm_atlas.catalogue import ROOT,normalize,identity,validate,ingest
from bsm_atlas.completion_provenance import empty,from_specification,refresh_flag,display,with_completion_defaults
from bsm_atlas.parameterized_entry import specialize
from bsm_atlas.anomalies import assess
from bsm_atlas import build,harvest,inventory_worker,joint_harvest
from tests.test_symbolic_identity import renamed

PAPER={'id':'arxiv-2007-08733v5','arxiv':'2007.08733v5','title':'Anomaly-free U(1)^m extensions of the Standard Model','authors':'Davi B. Costa'}
def flags(*,factors=(),rows=(),cells=()):
    return {'coordinates':'specification','gauge_factors':list(factors),'matter':list(rows),
            'representations':[{'row':r,'factor':a} for r,a in cells]}
def raw_example():return json.loads((ROOT/'atlas/examples/free-higgs-charge-entry.json').read_text())
def example():
    e=raw_example();e['specification']=normalize(e['specification']);return e

def small():
    def row(irreps,charge,reality='none',copies=1):
        return {'lorentz':{'dimension':4,'scheme':'jL_jR','irreps':irreps},'reality':reality,'copies':copies,
                'gauge_representations':{'x':{'charge':charge}}}
    return {'schema_version':'field-content-2','inventory_complete':True,'gauge_factors':[{'id':'x','family':'U1','rank':1}],
            'matter':[row([['1/2','0']],'1',copies=3),row([['1/2','0']],'-1',copies=3)]}

def independent_families():
    s=deepcopy(raw_example()['specification']);s['parameters']={k:{'domain':'integer'} for k in ['a1','a2','a3','b1','b2','b3','q_H']};rows=[]
    for row in s['matter']:
        if row['lorentz']['irreps']==[['0','0']]:rows.append(row);continue
        for i in (1,2,3):
            r=deepcopy(row);r['copies']=1;r['gauge_representations']['X']['charge']=row['gauge_representations']['X']['charge'].replace('a','a'+str(i)).replace('b','b'+str(i));rows.append(r)
    s['matter']=rows;return s

class CompletionProvenanceTests(unittest.TestCase):
    def test_flag_validated_but_provenance_not_part_of_identity(self):
        e=example();data={'schema_version':'bsm-atlas-1','papers':[PAPER],'entries':[e]};validate(data)
        old=deepcopy(e);old.pop('completion_assumed');old['references'][0].pop('assumed_parts');validate({**data,'entries':[old]})
        self.assertEqual(identity(e['specification']),identity(old['specification']))
        for bad in (1,'true',None):
            wrong=deepcopy(e);wrong['completion_assumed']=bad
            with self.assertRaises(ValueError):validate({**data,'entries':[wrong]})
        wrong=deepcopy(e);wrong['references'][0]['assumed_parts']=empty(identity(e['specification'])['fingerprint'])
        with self.assertRaises(ValueError):validate({**data,'entries':[wrong]})

    def test_direct_paper_reuses_model_and_keeps_each_papers_flags(self):
        e=example();p2={**PAPER,'id':'paper-2','arxiv':'2501.00001v1'};data={'schema_version':'bsm-atlas-1','papers':[PAPER,p2],'entries':[e]}
        direct=deepcopy(e);direct['id']='another-name';direct['references']=[{'paper_id':p2['id'],'assumed_parts':empty(identity(e['specification'])['fingerprint'])}];direct['completion_assumed']=False
        merged,target=ingest(data,direct)
        self.assertEqual(target,e['id']);self.assertEqual(len(merged['entries']),1);self.assertIs(merged['entries'][0]['completion_assumed'],False)
        self.assertTrue(merged['entries'][0]['references'][0]['assumed_parts']['matter']);self.assertEqual(merged['entries'][0]['references'][1]['assumed_parts'],empty(identity(e['specification'])['fingerprint']))
        # A source-complete reassessment of that same paper clears its flags.
        direct['references'][0]['paper_id']=PAPER['id'];merged,_=ingest(data,direct)
        self.assertEqual(merged['entries'][0]['references'][0]['assumed_parts'],empty(identity(e['specification'])['fingerprint']))

    def test_link_without_recorded_assumptions_needs_no_completion(self):
        e = example()
        e['references'].append({'paper_id': 'other'})
        refresh_flag(e)
        self.assertIs(e['completion_assumed'], False)
        complete = with_completion_defaults(e)
        self.assertEqual(e['references'][1], {'paper_id': 'other'})
        self.assertEqual(complete['references'][0], e['references'][0])
        self.assertEqual(complete['references'][1]['assumed_parts'],
                         empty(identity(e['specification'])['fingerprint']))
        self.assertEqual(with_completion_defaults(complete), complete)

    def test_legacy_omission_preserves_explicit_same_paper_assumptions(self):
        e=example();old=deepcopy(e);old.pop('completion_assumed');old['references'][0].pop('assumed_parts')
        data={'schema_version':'bsm-atlas-1','papers':[PAPER],'entries':[old]};merged,_=ingest(data,e)
        self.assertIs(merged['entries'][0]['completion_assumed'],True)
        replayed,_=ingest(merged,old)
        self.assertEqual(replayed['entries'][0]['references'],e['references'])
        from tests.test_inventory_worker import InventoryWorkerTests
        f=InventoryWorkerTests();f.setUp()
        try:
            result=deepcopy(f.result);result['entries'][0].pop('assumed_parts')
            with self.assertRaises(ValueError):inventory_worker.validate_response(f.paper,result)
            entries=inventory_worker.validate_response(f.paper,result,legacy=True)
            self.assertIs(entries[0]['completion_assumed'],False);self.assertNotIn('assumed_parts',entries[0]['references'][0])
        finally:f.doCleanups()

    def test_source_indices_are_checked_and_new_contract_is_structural(self):
        s=small()
        for bad in (flags(factors=['missing']),flags(rows=[True]),flags(rows=[-1]),flags(rows=[2]),flags(rows=[0,0]),flags(cells=[(0,'missing')]),flags(rows=[0],cells=[(0,'x')])):
            with self.subTest(bad=bad),self.assertRaises(ValueError):from_specification(s,bad)
        context=harvest.context();self.assertIn('gauge-matter-inventory-4',context);self.assertIn('independent integer `q_H`',context)
        self.assertNotIn('completion_assumptions',context)
        for schema in (harvest.RESULT_SCHEMA,inventory_worker.response_schema(),joint_harvest.response_schema()):
            entry=schema['properties']['entries']['items'];self.assertIn('assumed_parts',entry['required']);self.assertNotIn('completion_assumptions',entry['properties'])

    def test_stored_flags_reject_invalid_targets_and_overcounts(self):
        e=example();p=e['references'][0]['assumed_parts']
        for mutate in (lambda p:p['gauge_factors'].append(99),lambda p:p['matter'][0].update(copies=999),lambda p:p.update(label='unknown'),lambda p:p['representations'].append({'row':p['matter'][0]['row'],'factor':0,'copies':1})):
            bad=deepcopy(e);mutate(bad['references'][0]['assumed_parts'])
            with self.assertRaises(ValueError):validate({'schema_version':'bsm-atlas-1','papers':[PAPER],'entries':[bad]})

    def test_flags_are_bound_to_the_exact_inventory_even_when_indices_still_fit(self):
        e=example();changed=deepcopy(e);changed['specification']['matter'][0]['copies']+=1
        with self.assertRaisesRegex(ValueError,'different mathematical inventory'):
            validate({'schema_version':'bsm-atlas-1','papers':[PAPER],'entries':[changed]})
        changed=deepcopy(e);changed['references'][0]['assumed_parts']['fingerprint']='0'*64
        with self.assertRaises(ValueError):validate({'schema_version':'bsm-atlas-1','papers':[PAPER],'entries':[changed]})

    def test_higgs_charge_does_not_change_fermion_anomalies(self):
        raw=raw_example()['specification']
        for q in (0,1,17,-9):self.assertEqual(assess(normalize(specialize(raw,{'a':2,'b':3,'q_H':q})))['perturbative']['status'],'cancels')

    def test_sqlite_and_lazy_bundle_roundtrip_exact_parts(self):
        from bsm_atlas.web_bundle import make_bundle
        e=example();data=build.main_data({'schema_version':'bsm-atlas-1','papers':[PAPER],'entries':[e]})
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'db.sqlite';build.database(path,data)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('SELECT completion_assumed FROM entries').fetchone()[0],1)
                self.assertEqual(json.loads(db.execute('SELECT assumed_parts_json FROM entry_papers').fetchone()[0]),e['references'][0]['assumed_parts'])
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                with self.assertRaises(sqlite3.IntegrityError):db.execute("UPDATE entry_papers SET assumed_parts_json='[]'")
        annotations={kind:{'categories':[],kind:[],'assessed':[],'links':{}} for kind in ('problems','mechanisms')};files=make_bundle(data,annotations,source_sha256='0'*64)
        manifest=json.loads(next(raw for name,raw in files.items() if name.startswith('data/manifest-')));boot=json.loads(files[manifest['catalogue']]);self.assertNotIn('assumedParts',boot['entries'][0])
        routes=json.loads(files[manifest['records']['entries']]);bodies={k:v for path in set(routes.values()) for k,v in json.loads(files[path]).items()};body=bodies[e['id']]
        self.assertEqual(body['assumedParts'][PAPER['id']],e['references'][0]['assumed_parts']);self.assertEqual(len(body['completionRegime']['rows']),len(data['entries'][0]['identity']['canonical']['matter']))

class NormalizationTraceTests(unittest.TestCase):
    def test_scalar_realification_and_partial_row_aggregation(self):
        s=small();r={'lorentz':{'dimension':4,'scheme':'jL_jR','irreps':[['0','0']]},'reality':'complex','copies':1,'gauge_representations':{'x':{'charge':'0'}}};s['matter'].append(r)
        # One added complex neutral scalar and two source real scalars share a row.
        known=deepcopy(r);known.update(reality='real',copies=2);s['matter'].append(known)
        p=from_specification(s,flags(rows=[2]));canon=json.loads(identity(s)['canonical_json']);row=p['matter'][0]
        self.assertEqual(row['copies'],2);self.assertEqual(canon['matter'][row['row']]['copies'],4)
        # Splitting that assumed complex field into its two real components preserves flags.
        t=deepcopy(s);t['matter'][2].update(reality='real',copies=1);t['matter'].append(deepcopy(t['matter'][2]))
        self.assertEqual(p,from_specification(t,flags(rows=[2,4])))

    def test_cell_flags_count_only_the_assumed_copies_of_a_merged_row(self):
        s=small();s['matter'][0]['copies']=1
        extra=deepcopy(s['matter'][0]);extra['copies']=2;s['matter'].append(extra)
        p=from_specification(s,flags(cells=[(2,'x')]))
        row=p['representations'][0]
        self.assertEqual(row['copies'],2)
        self.assertEqual(json.loads(identity(s)['canonical_json'])['matter'][row['row']]['copies'],3)

    def test_dirac_splitting_and_rh_conjugation(self):
        s=small();s['matter'][0]['lorentz']['irreps']=[['1/2','0'],['0','1/2']]
        p=from_specification(s,flags(rows=[0]));self.assertEqual(sum(r['copies'] for r in p['matter']),6);self.assertEqual(len(p['matter']),2)
        s=small();s['matter'][0]['lorentz']['irreps']=[['0','1/2']]
        p=from_specification(s,flags(cells=[(0,'x')]))
        self.assertEqual(p['representations'][0]['copies'],3)

    def test_factor_names_order_charge_units_and_row_order_do_not_move_flags(self):
        s=raw_example()['specification'];p=from_specification(s,flags(rows=[6],cells=[(0,'X')],factors=['X']))
        t=renamed(s,{name:'parameter'+str(i) for i,name in enumerate(s['parameters'])});t['matter'].reverse();t['gauge_factors'].reverse()
        for a in t['gauge_factors']:a['id']='new_'+a['id']
        for row in t['matter']:row['gauge_representations']={'new_'+k:v for k,v in row['gauge_representations'].items()}
        self.assertEqual(p,from_specification(t,flags(rows=[0],cells=[(6,'new_X')],factors=['new_X'])))
        n=small();a=from_specification(n,flags(cells=[(0,'x')]))
        for row in n['matter']:row['gauge_representations']['x']['charge']=str(int(row['gauge_representations']['x']['charge'])*-12)
        self.assertEqual(a,from_specification(n,flags(cells=[(0,'x')])))

    def test_symmetric_repeated_factors_use_a_consistent_provenance_map(self):
        s=small();s['gauge_factors']=[{'id':name,'family':'A','rank':1} for name in ('a','b')]
        for i,r in enumerate(s['matter']):r['gauge_representations']={'a':{'dynkin':[i]},'b':{'dynkin':[1-i]}}
        p=from_specification(s,flags(rows=[0],factors=['a']))
        t=deepcopy(s);t['gauge_factors'].reverse();t['matter'].reverse()
        self.assertEqual(p,from_specification(t,flags(rows=[1],factors=['a'])))

    def test_raw_flags_remain_correct_when_an_equivalent_entry_is_merged(self):
        e=example();data={'schema_version':'bsm-atlas-1','papers':[PAPER],'entries':[e]}
        raw=raw_example();raw['id']='input-alias';raw['specification']['matter'].reverse()
        raw['references'][0]['assumed_parts']=flags(rows=[next(i for i,r in enumerate(raw['specification']['matter']) if r['lorentz']['irreps']==[['0','0']])])
        merged,target=ingest(data,raw)
        self.assertEqual(target,e['id']);self.assertEqual(merged['entries'][0]['references'][0]['assumed_parts'],e['references'][0]['assumed_parts'])

class LargerCompletionFamilyTests(unittest.TestCase):
    def test_independent_generation_family_is_rename_invariant(self):
        s=independent_families();a=identity(s);t=renamed(s,{name:'parameter'+str(i) for i,name in enumerate(reversed(s['parameters']))});t['gauge_factors'].reverse();t['matter'].reverse()
        self.assertEqual(a['fingerprint'],identity(t)['fingerprint']);self.assertEqual(normalize(s),normalize(normalize(s)))
        self.assertEqual(from_specification(s,flags(rows=[len(s['matter'])-1])),from_specification(t,flags(rows=[0])))

    def test_large_symbolic_row_splitting_preserves_assumed_copy_counts(self):
        s=independent_families();s['matter'][0]['copies']=2
        p=from_specification(s,flags(rows=[0]))
        t=deepcopy(s);t['matter'][0]['copies']=1;t['matter'].append(deepcopy(t['matter'][0]))
        self.assertEqual(p,from_specification(t,flags(rows=[0,len(t['matter'])-1])))

if __name__=='__main__':unittest.main()
