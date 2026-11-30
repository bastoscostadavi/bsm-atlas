from pathlib import Path
from hashlib import sha256
import json,tempfile,unittest
from unittest.mock import patch
from scripts import promote_terra_catalogue as promotion
from bsm_atlas.catalogue import write_json
class InstallTests(unittest.TestCase):
 def fixture(self,root):
  atlas=root/'atlas';atlas.mkdir();stage=root/'stage';stage.mkdir();before={};after={}
  for name in promotion.FILES:
   write_json(atlas/name,{'value':'old-'+name});write_json(stage/name,{'value':'new-'+name});before[name]=sha256((atlas/name).read_bytes()).hexdigest();after[name]=sha256((stage/name).read_bytes()).hexdigest()
  write_json(stage/'promotion.json',{'production_before_sha256':before,'staged_sha256':after,'merged_entries':1,'merged_papers':1});(atlas/'attributions.json').write_text('untouched authors');return atlas,stage
 def test_installs_all_three_sources_without_writing_authorship(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);atlas,stage=self.fixture(root)
   with patch.object(promotion,'ROOT',root):promotion.install(stage)
   self.assertTrue(all((atlas/n).read_bytes()==(stage/n).read_bytes() for n in promotion.FILES));self.assertEqual((atlas/'attributions.json').read_text(),'untouched authors')
 def test_partial_install_replays_without_overwriting_unrelated_work(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);atlas,stage=self.fixture(root)
   def fail(path,data):
    if Path(path)==atlas/'literature_links.json':raise OSError('simulated interruption')
    return write_json(path,data)
   with patch.object(promotion,'ROOT',root),patch.object(promotion,'write_json',side_effect=fail):
    with self.assertRaises(OSError):promotion.install(stage)
   self.assertEqual((atlas/'catalogue.json').read_bytes(),(stage/'catalogue.json').read_bytes())
   with patch.object(promotion,'ROOT',root):promotion.install(stage)
   self.assertTrue(all((atlas/n).read_bytes()==(stage/n).read_bytes() for n in promotion.FILES))
 def test_concurrent_source_edit_is_detected_before_any_install(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);atlas,stage=self.fixture(root);first=(atlas/'catalogue.json').read_bytes();write_json(atlas/'extraction_reviews.json',{'value':'someone else updated this'})
   with patch.object(promotion,'ROOT',root):
    with self.assertRaisesRegex(ValueError,'Production changed'):promotion.install(stage)
   self.assertEqual((atlas/'catalogue.json').read_bytes(),first)
if __name__=='__main__':unittest.main()
