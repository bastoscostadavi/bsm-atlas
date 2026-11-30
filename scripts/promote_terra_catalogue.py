#!/usr/bin/env python3
"""Stage and atomically install broader Terra inventory corrections, preserving authorship files."""
from argparse import ArgumentParser
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from bsm_atlas.catalogue import source_lock,exclusive_lock,write_json
from bsm_atlas.terra_promotion import merge_catalogues
FILES=('catalogue.json','literature_links.json','extraction_reviews.json')

def digest(raw):return sha256(raw).hexdigest()

def stage(incoming_dir,output):
 incoming_dir,output=Path(incoming_dir).resolve(),Path(output).resolve();output.mkdir(parents=True,exist_ok=True)
 if (output/'promotion.json').exists():raise ValueError('Stage already exists; install or choose a fresh output')
 sources=[ROOT/'atlas/catalogue.json',incoming_dir/'catalogue.json']
 with ExitStack() as stack:
  for p in sorted(sources):stack.enter_context(source_lock(p,wait=True))
  before={name:(ROOT/'atlas'/name).read_bytes() for name in FILES};incoming={name:(incoming_dir/name).read_bytes() for name in FILES}
 parsed=[json.loads(before[n]) for n in FILES]+[json.loads(incoming[n]) for n in FILES]
 data,links,registry,report=merge_catalogues(*parsed)
 for name,content in zip(FILES,(data,links,registry)):write_json(output/name,content)
 (output/'before').mkdir()
 for name,raw in before.items():(output/'before'/name).write_bytes(raw)
 report.update(source=str(incoming_dir),production_before_sha256={n:digest(v) for n,v in before.items()},incoming_sha256={n:digest(v) for n,v in incoming.items()},staged_sha256={n:digest((output/n).read_bytes()) for n in FILES},installed=False,attribution_stores_excluded=True)
 write_json(output/'promotion.json',report)
 return {k:v for k,v in report.items() if k not in ('incoming_entry_id_map','paper_id_map','conflicting_aliases_omitted')}

def install(output):
 output=Path(output).resolve();report=json.loads((output/'promotion.json').read_bytes());production=ROOT/'atlas'
 # Keep the worker ownership lock separate from short catalogue write locks.
 with exclusive_lock((production/'catalogue.json').with_suffix('.review.json.lock')):
  with source_lock(production/'catalogue.json',wait=True):
   for name in FILES:
    raw=(output/name).read_bytes()
    if digest(raw)!=report['staged_sha256'][name]:raise ValueError('Staged file changed: '+name)
    current=digest((production/name).read_bytes())
    if current not in (report['production_before_sha256'][name],report['staged_sha256'][name]):raise ValueError('Production changed since staging: '+name)
   write_json(output/'install-journal.json',{'state':'installing','files':list(FILES),'staged_sha256':report['staged_sha256']})
   for name in FILES:
    if digest((production/name).read_bytes())!=report['staged_sha256'][name]:write_json(production/name,json.loads((output/name).read_bytes()))
   assert all(digest((production/n).read_bytes())==report['staged_sha256'][n] for n in FILES)
   write_json(output/'install-journal.json',{'state':'complete','files':list(FILES),'staged_sha256':report['staged_sha256']})
 report['installed']=True;write_json(output/'promotion.json',report)
 return {'installed':True,'production_entries':report['merged_entries'],'production_papers':report['merged_papers'],'authorship_stores_modified':False}

def main():
 p=ArgumentParser(description=__doc__);p.add_argument('--incoming-dir',type=Path);p.add_argument('--output',required=True,type=Path);p.add_argument('--install',action='store_true');a=p.parse_args()
 if a.install:result=install(a.output)
 else:
  if not a.incoming_dir:p.error('--incoming-dir is required for staging')
  result=stage(a.incoming_dir,a.output)
 print(json.dumps(result,indent=2))
if __name__=='__main__':main()
