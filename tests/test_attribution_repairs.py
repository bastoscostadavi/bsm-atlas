import copy
import unittest
from bsm_atlas.attribution_review import digest, method_hash, source_provenance
from bsm_atlas.attribution_repairs import repair_initials, verified_metadata_names

class NamesTests(unittest.TestCase):
    def test_unambiguous_expansions(self):
        self.assertEqual(verified_metadata_names(['Michael Dine','Ann E. Nelson','Yuri Shirman'],'M. Dine, A. E. Nelson, Y. Shirman'),['M. Dine','A. E. Nelson','Y. Shirman'])
    def test_reject_missing_ambiguous_inverted_and_other_surnames(self):
        for names, meta in [(['Michael Dine'],'M. Dine, A. Nelson'),(['Michael Dine','Mary Dine'],'M. Dine, M. Dine'),(['John Smith'],'Smith, John'),(['John Smith'],'J. Smyth')]:
            self.assertIsNone(verified_metadata_names(names,meta))

class RepairTests(unittest.TestCase):
    def fixture(self):
        source={'source_id':'p','text':'We propose the model with the listed new field content.', 'url':'u','complete':True,
                'metadata':{'metadata_verified':True,'authors':'M. Dine, A. Nelson','title':'T','date':'2020','date_precision':'year'}}
        response={'decision':'confirmed','proposals':[{'source_id':'p','authors':['Michael Dine','Ann Nelson'],'title':'T','date':'2020','date_precision':'year','url':'u','evidence':[{'source_id':'p','locator':'line 1','quote':source['text']}]}], 'evidence':[],'notes':'','followups':[]}
        luna={'entry_id':'e','fingerprint':'a'*64,'priority_check':{'decision':'uncertain'},'original_proposal':None}
        record={'entry_id':'e','fingerprint':'a'*64,'route':'reassess_uncertain','luna_sha256':digest(luna),'method_sha256':method_hash(), 'source_sha256':digest(source_provenance([source])),'decision':'needs_evidence','followups':[], 'validation_issues':[{'kind':'synthesis','error':'Proposed author names do not match oldest-paper metadata','unvalidated':response}]}
        return record,luna,[source]
    def test_repair_revalidates_and_preserves_original(self):
        record,luna,sources=self.fixture(); before=copy.deepcopy(record)
        repaired=repair_initials(record,luna,sources,current_fingerprint='a'*64)
        self.assertEqual(record,before)
        self.assertEqual(repaired['decision'],'corrected')
        self.assertEqual(repaired['proposals'][0]['authors'],['M. Dine','A. Nelson'])
        self.assertEqual(repaired['unvalidated_response']['proposals'][0]['authors'],['Michael Dine','Ann Nelson'])
        self.assertEqual(repaired['history'][-1],before)
    def test_no_repair_for_stale_source_or_ungrounded_quote_or_gaps(self):
        for failure in ('source','quote','gap','fingerprint','date'):
            record,luna,sources=self.fixture()
            if failure=='source': sources[0]['text']+=' changed'
            if failure=='quote': record['validation_issues'][0]['unvalidated']['proposals'][0]['evidence'][0]['quote']='Invented text'
            if failure=='gap': record['followups']=[{'reason':'missing'}]
            if failure=='fingerprint': luna['fingerprint']='b'*64
            if failure=='date': record['validation_issues'][0]['unvalidated']['proposals'][0]['date']='2019'
            self.assertIsNone(repair_initials(record,luna,sources,current_fingerprint='a'*64),failure)

class RepairCommandSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        from pathlib import Path
        spec=importlib.util.spec_from_file_location('repair_initials_command',Path(__file__).resolve().parents[1]/'scripts/repair_attribution_initials.py')
        cls.command=importlib.util.module_from_spec(spec); spec.loader.exec_module(cls.command)
    def test_source_hash_mismatch_fails_closed(self):
        from unittest.mock import patch
        item={'complete':True,'metadata':{'arxiv':'1234.5678v1'},'text_sha256':'0'*64}
        with patch.object(self.command,'prepared_source',return_value={'text':'changed'}):
            with self.assertRaisesRegex(ValueError,'hash mismatch'): self.command.reconstruct_sources([item])
    def test_live_status_and_held_lock_refuse_write(self):
        import json,tempfile
        from pathlib import Path
        from bsm_atlas.catalogue import exclusive_lock
        with tempfile.TemporaryDirectory() as temp:
            output=Path(temp); status=output/'status.json'; status.write_text(json.dumps({'state':'running'}))
            with self.assertRaises(ValueError): self.command.run(write=True,output=output)
            status.write_text(json.dumps({'state':'complete'}))
            with exclusive_lock(output/'review.lock'):
                with self.assertRaises(ValueError): self.command.run(write=True,output=output)
            self.assertEqual(json.loads(status.read_text()),{'state':'complete'})
