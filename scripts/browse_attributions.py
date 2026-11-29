#!/usr/bin/env python3
"""Run persistent browsing-enabled Terra attribution research; never publish."""
from argparse import ArgumentParser
from pathlib import Path
import json
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from bsm_atlas.browsing_research import run
from bsm_atlas.catalogue import write_json
from bsm_atlas.attribution_research import utc


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    p.add_argument('--workers',type=int,default=8)
    p.add_argument('--timeout',type=int,default=900)
    p.add_argument('--limit',type=int)
    p.add_argument('--entry',action='append')
    p.add_argument('--retry-failed',action='store_true')
    p.add_argument('--detach',action='store_true')
    args=p.parse_args()
    if not 1<=args.workers<=16:p.error('--workers must be between 1 and 16')
    if args.detach:
        directory=args.directory.resolve()
        with (directory/'run.log').open('a') as log:
            command=[sys.executable,'-B',str(Path(__file__).resolve()),*[v for v in sys.argv[1:] if v!='--detach']]
            proc=subprocess.Popen(command,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        launch={'pid':proc.pid,'started_at':utc(),'command':command,'log':str(directory/'run.log'),'model':'gpt-6.1-terra','web_search':'live','independent_verification':False}
        write_json(directory/'launch.json',launch);print(json.dumps(launch));return
    run(args.directory,workers=args.workers,timeout=args.timeout,limit=args.limit,entry_ids=args.entry,retry_failed=args.retry_failed)


if __name__=='__main__':main()
