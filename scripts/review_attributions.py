#!/usr/bin/env python3
"""Run independent, resumable primary-source attribution reviews."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from bsm_atlas.attribution_research import load_attributions, STORE as LUNA_STORE, utc
from bsm_atlas.attribution_review import run, STORE, OUTPUT
from bsm_atlas.catalogue import SOURCE, exclusive_lock, source_lock, write_json


def rebuild_local(output):
    from bsm_atlas import build
    from bsm_atlas.attribution_exports import cached_data
    path = Path(output) / 'status.json'
    def update(state, error=None):
        status = json.loads(path.read_text())
        status.update(exports_state=state, exports_updated_at=utc())
        status.pop('exports_error', None)
        if error is not None:
            status['exports_error'] = str(error)
        write_json(path, status)
    with exclusive_lock(Path(output) / 'review.lock'):
        update('building')
        try:
            with source_lock(SOURCE, wait=True):
                data = cached_data()
                build.write_outputs(build.main_data() if data is None else data)
        except BaseException as error:
            update('failed', error)
            raise
        update('complete')

def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=ROOT/'atlas/catalogue.json')
    parser.add_argument('--luna-store',type=Path,default=LUNA_STORE)
    parser.add_argument('--store',type=Path,default=STORE)
    parser.add_argument('--output',type=Path,default=OUTPUT)
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--detach',action='store_true')
    parser.add_argument('--workers',type=int,default=8)
    parser.add_argument('--limit',type=int)
    parser.add_argument('--timeout',type=int,default=900)
    parser.add_argument('--entry',action='append')
    parser.add_argument('--retry-failed',action='store_true')
    parser.add_argument('--routes',nargs='+',choices=['verify_credited','investigate_cited','reassess_uncertain','recover_source'],help='Review only the selected first-pass categories')
    parser.add_argument('--rebuild',action='store_true',help='Refresh local atlas exports when the review completes; never publish')
    args = parser.parse_args()
    if not 1 <= args.workers <= 32: parser.error('--workers must be between 1 and 32')
    if args.rebuild and (not args.run or args.source.resolve() != SOURCE.resolve()
                        or args.luna_store.resolve() != LUNA_STORE.resolve() or args.store.resolve() != STORE.resolve()):
        parser.error('--rebuild requires --run and the default source, first-pass, and review stores')
    if args.detach:
        if not args.run: parser.error('--detach requires --run')
        args.output.mkdir(parents=True,exist_ok=True)
        command = [sys.executable,'-B',str(Path(__file__).resolve()),*[v for v in sys.argv[1:] if v != '--detach']]
        with (args.output/'run.log').open('a') as log:
            process = subprocess.Popen(command,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        launch = {'pid':process.pid,'started_at':utc(),'command':command,'log':str((args.output/'run.log').resolve())}
        write_json(args.output/'launch.json',launch); print(json.dumps(launch)); return
    source = json.loads(args.source.read_text()); luna = load_attributions(args.luna_store)
    if args.run:
        run(source,luna,args.store,args.output,args.workers,args.limit,args.timeout,args.entry,args.retry_failed,route_filter=args.routes)
        if args.rebuild:
            status = json.loads((args.output/'status.json').read_text())
            if status.get('state') in {'complete','completed_with_failures'}:
                rebuild_local(args.output)
            else:
                status.update(exports_state='deferred',exports_updated_at=utc())
                write_json(args.output/'status.json',status)
    else: print(json.dumps({'entries':len(source['entries']),'first_pass_entries':len(luna),'model':'gpt-6.1-terra'}))
if __name__ == '__main__': main()
