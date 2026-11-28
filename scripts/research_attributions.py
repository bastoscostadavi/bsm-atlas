#!/usr/bin/env python3
"""Prepare or resume evidence-bound, per-entry original-authorship research."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys
import subprocess

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bsm_atlas.attribution_research import STORE, load_attributions, prepare, run, utc
from bsm_atlas.catalogue import SOURCE, source_lock, write_json, exclusive_lock
from bsm_atlas.attribution_exports import cached_data


def rebuild_local(output):
    """Refresh local exports after research; never publish a public snapshot."""
    from bsm_atlas import build
    status_path = Path(output) / 'status.json'

    def update(state, error=None):
        status = json.loads(status_path.read_text()) if status_path.exists() else {}
        status.update(exports_state=state, exports_updated_at=utc())
        status.pop('exports_error', None)
        if error is not None:
            status['exports_error'] = str(error)
        write_json(status_path, status)

    # The research lock keeps another researcher from changing the store while
    # the standard source lock serializes against catalogue ingestion/builds.
    with exclusive_lock(Path(output) / 'research.lock'):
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
    parser.add_argument('--source', type=Path, default=ROOT / 'atlas/catalogue.json')
    parser.add_argument('--store', type=Path, default=STORE)
    parser.add_argument('--output', type=Path, default=ROOT / 'output/attribution-research')
    parser.add_argument('--run', action='store_true', help='Run actual model workers; default only prepares research leads')
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--limit', type=int)
    parser.add_argument('--timeout', type=int, default=900)
    parser.add_argument('--retry-failed', action='store_true', help='Explicitly retry earlier failed model calls')
    parser.add_argument('--entry', action='append', help='Research only this entry ID (repeatable)')
    parser.add_argument('--retry-unresolved', action='store_true', help='Explicitly investigate already-completed unresolved records again')
    parser.add_argument('--detach', action='store_true', help='Start a durable background run and record its PID/log paths')
    parser.add_argument('--rebuild', action='store_true', help='Refresh local atlas outputs when research returns; never publish')
    args = parser.parse_args()
    if not 1 <= args.workers <= 16:
        parser.error('--workers must be between 1 and 16')
    if args.rebuild and (not args.run or args.source.resolve() != SOURCE.resolve() or args.store.resolve() != STORE.resolve()):
        parser.error('--rebuild requires --run and the default authoritative source/store paths')
    if args.detach:
        if not args.run:
            parser.error('--detach requires --run')
        args.output.mkdir(parents=True, exist_ok=True)
        command = [sys.executable, '-B', str(Path(__file__).resolve()),
                   *[value for value in sys.argv[1:] if value != '--detach']]
        log = args.output / 'run.log'
        with log.open('a') as handle:
            process = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL,
                stdout=handle, stderr=subprocess.STDOUT, start_new_session=True)
        launched = {'pid': process.pid, 'started_at': utc(), 'command': command,
                    'log': str(log.resolve()), 'status': str((args.output / 'status.json').resolve())}
        write_json(args.output / 'launch.json', launched)
        print(json.dumps(launched))
        return
    source = json.loads(args.source.read_text())
    if args.run:
        run(source, args.store, args.output, args.workers, args.limit, args.timeout, args.retry_failed, args.entry, args.retry_unresolved)
        if args.rebuild:
            status = json.loads((args.output / 'status.json').read_text())
            if status.get('state') in {'complete', 'completed_with_failures'}:
                rebuild_local(args.output)
            else:
                status.update(exports_state='deferred', exports_updated_at=utc())
                write_json(args.output / 'status.json', status)
    else:
        args.output.mkdir(parents=True, exist_ok=True)
        with exclusive_lock(args.output / 'research.lock'):
            data = prepare(source, load_attributions(args.store))
            write_json(args.store, data)
        print(json.dumps({'entries': len(data['entries']), 'store': str(args.store)}))


if __name__ == '__main__':
    main()
