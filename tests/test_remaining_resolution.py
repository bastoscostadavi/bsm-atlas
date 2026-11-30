import unittest,importlib.util,json
from pathlib import Path
from copy import deepcopy
from bsm_atlas.catalogue import identity, normalize
from tests.test_tex_source import archive
from bsm_atlas import tex_source_v3 as old

def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
from bsm_atlas import tex_source_v4 as tex, inventory_recipes as recipes
ROOT=Path(__file__).resolve().parents[1];REFS=json.loads((ROOT/'atlas/reference_spectra.json').read_text())
class SourceTests(unittest.TestCase):
 def clean(self,body):return tex.prepare_tex(archive({'main.tex':r'\documentclass{article}\begin{document}'+body+r'\end{document}'}))[0]
 def test_defined_bye_does_not_truncate_source(self):
  text=self.clean(r'\def\bye{{\bf y}_e}\bye MATRIX\appendix FULL FIELD TABLE');self.assertIn('FULL FIELD TABLE',text)
 def test_defined_endinput_does_not_truncate(self):self.assertIn('FULL TABLE',self.clean(r'\def\endinput{E}\endinput FULL TABLE'))
 def test_literal_termination_still_stops(self):self.assertNotIn('GHOST',self.clean(r'MATTER \bye GHOST'))
 def test_end_alias_still_stops(self):self.assertNotIn('GHOST',self.clean(r'\let\stop\bye MATTER \stop GHOST'))
 def test_fmffile_preserves_chapter_and_omits_actual_drawings(self):
  text=self.clean(r'\begin{fmffile}{f}\fmfcmd{DRAW CODE}\section{Supersymmetry}EXACT FIELDS\begin{fmfgraph}(20,20)DRAW GRAPH\end{fmfgraph}\end{fmffile}');self.assertIn('EXACT FIELDS',text);self.assertNotIn('DRAW CODE',text);self.assertNotIn('DRAW GRAPH',text)
 def test_old_profile_retained(self):self.assertEqual(old.CLEANER_VERSION,3);self.assertEqual(tex.CLEANER_VERSION,4)
class RecipeTests(unittest.TestCase):
 def base(self):return {'inventory_recipe':recipes.VERSION,'gauge_factors':deepcopy(REFS['R_MSSM']['specification']['gauge_factors']),'reference_sectors':[],'chiral_superfields':[],'matter':[]}
 def sector(self,name='R_MSSM',generations=3):return {'spectrum':name,'factor_map':{'colour':'colour','weak_L':'weak_L','hypercharge':'hypercharge'},'generations':generations}
 def test_mssm_identity_exact(self):
  s=self.base();s['reference_sectors']=[self.sector()];self.assertEqual(identity(recipes.expand(s,REFS))['fingerprint'],identity(REFS['R_MSSM']['specification'])['fingerprint'])
 def test_neutral_chiral_has_two_real_scalars_and_one_weyl(self):
  s=self.base();s['reference_sectors']=[self.sector()];s['chiral_superfields']=[{'copies':1,'gauge_representations':{}}];expanded=recipes.expand(s,REFS);manual=deepcopy(REFS['R_MSSM']['specification']);manual['matter']+=expanded['matter'][-2:];self.assertEqual(identity(expanded)['fingerprint'],identity(manual)['fingerprint']);norm=normalize(expanded);singlets=[r for r in norm['matter'] if all(v.get('charge','0')=='0' and not any(v.get('dynkin',[])) for v in r['gauge_representations'].values())];self.assertTrue(any(r['copies']==2 and r['reality']=='real_module' for r in singlets))
 def test_product_mssm_two_sectors_do_not_merge(self):
  s=self.base();f=deepcopy(s['gauge_factors']);s['gauge_factors'] += [{**a,'id':'hidden_'+a['id']} for a in f];h=self.sector(generations=1);h['factor_map']={k:'hidden_'+v for k,v in h['factor_map'].items()};s['reference_sectors']=[self.sector(),h];e=recipes.expand(s,REFS);self.assertEqual(len(e['matter']),34);self.assertTrue(all(r['gauge_representations']['hidden_colour']['dynkin']==[0,0] for r in e['matter'][:17]));self.assertTrue(all(r['gauge_representations']['colour']['dynkin']==[0,0] for r in e['matter'][17:]));self.assertEqual(e['matter'][17]['copies'],1);self.assertEqual(e['matter'][0]['copies'],3)
 def test_sparse_rank_is_lossless(self):
  s=self.base();s['gauge_factors']=[{'id':'G','family':'A','rank':2000}];s['chiral_superfields']=[{'copies':2,'gauge_representations':{'G':{'dynkin_sparse':[[1,1],[2000,2]]}}}];e=recipes.expand(s,REFS);self.assertEqual(e['matter'][0]['gauge_representations']['G']['dynkin'],[1]+[0]*1998+[2])
 def test_unknown_and_ambiguous_representation_rejected(self):
  for reps in [{'unknown':{'charge':'1'}},{'colour':{'dynkin_sparse':[[1,1],[1,2]]}},{'colour':{'dynkin_sparse':[[3,1]]}}]:
   s=self.base();s['chiral_superfields']=[{'copies':1,'gauge_representations':reps}]
   with self.assertRaises(ValueError):recipes.expand(s,REFS)
 def test_incompatible_reference_mapping_rejected(self):
  s=self.base();s['reference_sectors']=[self.sector()];s['reference_sectors'][0]['factor_map']['colour']='weak_L'
  with self.assertRaises(ValueError):recipes.expand(s,REFS)
 def test_dense_conventional_spec_not_changed(self):self.assertEqual(recipes.expand(REFS['R_SM']['specification'],REFS),REFS['R_SM']['specification'])
 def test_recipe_never_adds_gauginos_implicitly(self):
  s=self.base();s['chiral_superfields']=[{'copies':1,'gauge_representations':{}}];self.assertEqual(len(recipes.expand(s,REFS)['matter']),2)
if __name__=='__main__':unittest.main()
