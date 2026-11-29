from copy import deepcopy
import unittest

from scripts.import_browsing_attributions import checked_transport_log
from bsm_atlas.browsing_recovery import recover_result


class ImportReceiptTests(unittest.TestCase):
    def fixture(self):
        entry={'entry_id':'entry','fingerprint':'a'*64}
        raw={'schema_version':'bsm-atlas-browsing-attribution-result-1',**entry,
             'model':'gpt-6.1-terra','decision':'documented_use','sources':[{'source_id':'paper'}],
             'proposals':[{'source_id':'paper','evidence':[{'source_id':'paper','locator':'Section 1','quote':'Original text'}]}]}
        log=[{'type':'webSearch'}]
        saved,actions=recover_result(raw,entry,log)
        saved['output_repairs']={'actions':actions,'original_receipt_sha256':'b'*64}
        return entry,{'result':raw,'transport_browsing_log':log},saved

    def test_import_accepts_only_audited_mechanical_repair(self):
        entry,receipt,saved=self.fixture()
        self.assertEqual(checked_transport_log(saved,receipt,entry,'b'*64),receipt['transport_browsing_log'])
        saved['output_repairs']['original_receipt_sha256']='c'*64
        with self.assertRaises(ValueError):checked_transport_log(saved,receipt,entry,'b'*64)

    def test_arbitrary_changes_are_not_excused_as_output_repairs(self):
        entry,receipt,saved=self.fixture()
        saved['documented_uses'][0]['evidence'][0]['quote']='Changed source text'
        with self.assertRaises(ValueError):checked_transport_log(saved,receipt,entry,'b'*64)
