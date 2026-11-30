import copy
import json
from pathlib import Path
import tempfile
import unittest

from bsm_atlas.attribution_browsing import promoted_record, promoted_saved_record, uncredited_saved_record
from bsm_atlas.attribution_review import BROWSING_PROTOCOL, SCHEMA, load_reviews
from bsm_atlas.authorship import attach_review, authorship_data
from bsm_atlas.catalogue import identity


class BrowsingImportTests(unittest.TestCase):
    def setUp(self):
        spec = json.loads((Path(__file__).resolve().parents[1] / 'atlas/reference_spectra.json').read_text())['R_SM']['specification']
        self.entry = {'id':'entry', 'specification':spec}
        self.fingerprint = identity(spec)['fingerprint']
        self.first = {'fingerprint':self.fingerprint,'status':'needs_investigation'}
        self.proposal = {'source_id':'paper','authors':['Jane Doe'],'title':'A model',
            'date':'2020-01-02','date_precision':'day','date_basis':'submission',
            'url':'https://arxiv.org/abs/2001.00001v1',
            'evidence':[{'source_id':'paper','locator':'Section 2','quote':'We propose this exact model.'}]}
        self.source = {'source_id':'paper','url':self.proposal['url'],'complete':True,
            'text':'We propose this exact model. The inventory follows.', 'provenance':{},
            'metadata':{k:self.proposal[k] for k in ('title','authors','date','date_precision')} | {'metadata_verified':True}}
        self.result = {'schema_version':'bsm-atlas-browsing-attribution-result-1',
            'entry_id':'entry','fingerprint':self.fingerprint,'model':'gpt-6.1-terra',
            'decision':'supported_proposal','completed_at':'2026-11-28T18:00:00Z',
            'proposals':[self.proposal], 'sources':[], 'browsing_log':[{'url':self.proposal['url'],'outcome':'Read primary text'}],
            'inventory_match':{'matches':True}, 'priority_explanation':'Exact proposal.'}

    def promote(self, **kwargs):
        return promoted_record(self.entry,self.first,None,self.result,[self.source],
            protocol_text='Research protocol',result_sha256='f'*64,**kwargs)

    def test_import_creates_bound_author_credit_without_independent_review(self):
        record = self.promote()
        self.assertEqual(record['protocol'],BROWSING_PROTOCOL)
        self.assertFalse(record['independent_verification'])
        self.assertEqual(record['proposals'][0]['date_basis'],'submission')
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'reviews.json'
            path.write_text(json.dumps({'schema_version':SCHEMA,'entries':[record]}))
            reviews=load_reviews(path)
        entry={'id':'entry','identity':{'fingerprint':self.fingerprint},'attribution':self.first}
        attach_review(entry,reviews)
        links=authorship_data([entry])['entry_authors']
        self.assertEqual(len(links),1)
        self.assertEqual(links[0]['role'],'original_proposer')
        self.assertEqual(links[0]['date'],'2020-01-02')

    def test_stale_or_nonpositive_findings_cannot_add_authors(self):
        for key,value in [('fingerprint','0'*64),('decision','documented_use'),('model','other')]:
            with self.subTest(key=key):
                old=self.result[key]; self.result[key]=value
                with self.assertRaises(ValueError):self.promote()
                self.result[key]=old

    def test_literal_transcription_is_audited_and_input_is_unchanged(self):
        self.proposal['evidence'][0]['quote']='Rendered math'
        record=self.promote(transcriptions={'Rendered math':'We propose this exact model.'})
        self.assertEqual(record['evidence_transcriptions'][0]['original'],'Rendered math')
        self.assertEqual(self.proposal['evidence'][0]['quote'],'Rendered math')
        with self.assertRaises(ValueError):self.promote(transcriptions={'Rendered math':'Invented excerpt'})

    def test_reimport_preserves_record_and_previous_assessment_is_retained(self):
        previous={'decision':'needs_evidence','notes':'Earlier source unavailable'}
        record=promoted_record(self.entry,self.first,previous,self.result,[self.source],
            protocol_text='Research protocol',result_sha256='f'*64)
        self.assertEqual(record['history'],[previous])
        again=promoted_record(self.entry,self.first,record,self.result,[self.source],
            protocol_text='Research protocol',result_sha256='f'*64)
        self.assertEqual(again,record)

    def test_saved_web_read_preserves_dates_and_does_not_invent_text_hash(self):
        self.result['citation_chain']=[{'source_id':'paper','status':'proposes_here','locator':'Section 2'}]
        self.result['terminal_reason']='Proposing primary reached'
        self.result['sources'] = [{**self.proposal, 'primary':True, 'access':'full_text',
            'read_scope':'relevant_sections','date':'2020-01-05',
            'url':'https://arxiv.org/pdf/2001.00001v2','sections_checked':['Section 2']}]
        record = promoted_saved_record(self.entry,self.first,None,self.result,
            protocol_text='Protocol',result_sha256='f'*64,
            transport_log=[{'type':'webSearch','action':{'type':'openPage'}}])
        source=record['sources'][0]
        self.assertNotIn('text_sha256',source)
        self.assertEqual(source['metadata']['date'],'2020-01-02')
        self.assertEqual(source['provenance']['recorded_source_date'],'2020-01-05')
        self.assertEqual(source['provenance']['access_url'],'https://arxiv.org/pdf/2001.00001v2')
        self.assertFalse(record['independent_verification'])
        self.assertEqual(record['citation_chain'],self.result['citation_chain'])
        self.assertEqual(record['terminal_reason'],'Proposing primary reached')
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'reviews.json'
            path.write_text(json.dumps({'schema_version':SCHEMA,'entries':[record]}))
            self.assertEqual(load_reviews(path)['entry'],record)

    def test_uncredited_update_keeps_matching_uses_out_of_author_links(self):
        result = copy.deepcopy(self.result)
        result.update(decision='documented_use', proposals=[], documented_uses=[self.proposal],
                      sources=[{**self.proposal,'primary':True,'access':'full_text',
                                'read_scope':'relevant_sections','sections_checked':['Section 2']}],
                      remaining_leads=[{'citation':'An earlier source','url':'','reason':'Check origin'}],
                      terminal_reason='Earlier primary still unavailable')
        previous = {'decision':'needs_evidence','notes':'Prior investigation'}
        record = uncredited_saved_record(self.entry,self.first,previous,result,
            protocol_text='Protocol',result_sha256='f'*64)
        self.assertEqual(record['decision'],'needs_evidence')
        self.assertEqual(record['research_decision'],'documented_use')
        self.assertEqual(record['proposals'],[])
        self.assertEqual(record['documented_uses'],[self.proposal])
        self.assertEqual(record['terminal_reason'],result['terminal_reason'])
        self.assertEqual(record['history'],[previous])
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'reviews.json'
            path.write_text(json.dumps({'schema_version':SCHEMA,'entries':[record]}))
            reviews=load_reviews(path)
        entry={'id':'entry','identity':{'fingerprint':self.fingerprint},'attribution':self.first}
        attach_review(entry,reviews)
        self.assertEqual(authorship_data([entry])['entry_authors'],[])
        self.assertEqual(uncredited_saved_record(self.entry,self.first,record,result,
            protocol_text='Protocol',result_sha256='f'*64),record)

    def test_uncredited_retention_failure_is_an_explicit_gap_without_a_fabricated_hash(self):
        result = copy.deepcopy(self.result); result.update(decision='needs_evidence',proposals=[])
        result['sources']=[{**self.proposal,'primary':True,'access':'full_text',
                            'read_scope':'relevant_sections','local_text_path':'/missing/retained-primary.txt',
                            'text_sha256':'a'*64}]
        original=copy.deepcopy(result)
        record=uncredited_saved_record(self.entry,self.first,None,result,
            protocol_text='Protocol',result_sha256='f'*64)
        self.assertEqual(result,original)
        self.assertEqual(record['proposals'],[])
        self.assertFalse(record['sources'][0]['complete'])
        self.assertNotIn('text_sha256',record['sources'][0])
        self.assertEqual(record['retained_source_gaps'],[{'source_id':'paper',
                         'reason':'Declared retained text is unavailable'}])

    def test_uncredited_update_never_replaces_existing_credit_or_stale_inventory(self):
        result = copy.deepcopy(self.result); result.update(decision='needs_evidence',proposals=[])
        for previous in [self.promote(),None]:
            first = self.first if previous else {**self.first,'status':'researched','original_proposal':self.proposal}
            with self.assertRaisesRegex(ValueError,'existing proposer credit'):
                uncredited_saved_record(self.entry,first,previous,result,
                    protocol_text='Protocol',result_sha256='e'*64)
        with self.assertRaises(ValueError):
            uncredited_saved_record(self.entry,self.first,None,self.result,
                protocol_text='Protocol',result_sha256='e'*64)
        result['fingerprint']='0'*64
        with self.assertRaises(ValueError):
            uncredited_saved_record(self.entry,self.first,None,result,
                protocol_text='Protocol',result_sha256='e'*64)

    def test_saved_web_import_refuses_abstracts_and_mismatched_authors(self):
        self.result['sources'] = [{**self.proposal,'primary':True,'access':'abstract',
            'read_scope':'abstract_only','sections_checked':[]}]
        def promote():
            return promoted_saved_record(self.entry,self.first,None,self.result,
                protocol_text='Protocol',result_sha256='f'*64)
        with self.assertRaises(ValueError):promote()
        self.result['sources'][0].update(access='full_text',read_scope='relevant_sections',authors=['Other Person'])
        with self.assertRaises(ValueError):promote()
