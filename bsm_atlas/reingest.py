"""Retained-TeX rerun with one multiplexed client and adaptive concurrency.

Scientific intake is unchanged. A fresh private catalogue isolates the new scope
from the old pass and its review. Every attempted call has one durable receipt;
resumes replay intake journals but never repeat a paid attempt automatically.
"""
from argparse import ArgumentParser
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
import sys
import time
from threading import Event

from . import joint_harvest as joint
from .shared_client import SharedClient, ClientError, server_config
from .catalogue import ROOT, exclusive_lock, write_json
from .entry_review import read_source, source_preparation_policy
from .corpus_queue import AwaitingSource
from .papers import job_id
from .extraction_quality import assessment

VERSION = 'shared-client-full-pass-2'
SCOPE = 'gauge-matter-inventory-4'
GIB = 1024**3
TERMINAL = {'ingested', 'retry', 'invalid', 'interrupted', 'source_unavailable'}


def host_sample(root_pid):
    """Process-tree RSS is a conservative bound; pressure also covers other apps."""
    sample = {'measured': joint.now(), 'ok': False}
    try:
        output = subprocess.check_output(['/bin/ps', '-axo', 'pid,ppid,rss,pcpu'], text=True, timeout=3)
        rows = [line.split() for line in output.splitlines()[1:]]
        owned = {root_pid}
        while True:
            new = owned | {int(p) for p, parent, *_ in rows if int(parent) in owned}
            if new == owned:
                break
            owned = new
        sample.update(rss_bytes=sum(int(rss)*1024 for pid, _, rss, _ in rows if int(pid) in owned),
                      cpu_percent=sum(float(cpu) for pid, _, _, cpu in rows if int(pid) in owned),
                      process_count=len(owned))
        pressure = subprocess.check_output(['/usr/bin/memory_pressure', '-Q'], text=True, timeout=3)
        match = re.search(r'memory free percentage:\s*(\d+)%', pressure)
        memory = int(subprocess.check_output(['/usr/sbin/sysctl', '-n', 'hw.memsize'], text=True, timeout=3))
        level = subprocess.run(['/usr/sbin/sysctl', '-n', 'kern.memorystatus_vm_pressure_level'],
                               capture_output=True, text=True, timeout=3)
        vm = subprocess.check_output(['/usr/bin/vm_stat'], text=True, timeout=3)
        page_size = int(re.search(r'page size of (\d+) bytes', vm)[1])
        swapouts = int(re.search(r'Swapouts:\s*(\d+)', vm)[1])
        sample.update(swapouts_bytes=swapouts*page_size, monotonic=time.monotonic())
        sample.update(available_estimate_bytes=memory*int(match[1])//100,
                      pressure_level=int(level.stdout.strip()) if level.returncode == 0 else None,
                      ok=True)
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        pass
    return sample


class Governor:
    def __init__(self, *, maximum=500, reserve_gib=2, rss_limit_gib=4, interval=120):
        if not 1 <= maximum <= 500 or reserve_gib < 1 or rss_limit_gib < 0.5:
            raise ValueError('Invalid adaptive resource limits')
        self.maximum = maximum
        self.target = min(8, maximum)
        self.reserve = reserve_gib*GIB
        self.rss_limit = rss_limit_gib*GIB
        self.interval = interval
        self.epoch = None
        self.epoch_count = 0
        self.previous_rate = None
        self.ceiling = maximum
        self.probe_after = None
        self.history = []
        self.hold = 'startup'
        self.last_swap = None
        self.paging_samples = 0

    def update(self, sample, completed, *, now=None, buffer_full=False, supply_limited=False):
        now = time.monotonic() if now is None else now
        if self.epoch is None:
            self.epoch, self.epoch_count = now, completed
        paging_rate = 0
        if sample.get('swapouts_bytes') is not None:
            current = (now, sample['swapouts_bytes'])
            if self.last_swap is not None and now > self.last_swap[0]:
                paging_rate = max(0, current[1]-self.last_swap[1])/(now-self.last_swap[0])
            self.last_swap = current
        sample['swapout_mib_per_second'] = round(paging_rate/1024**2, 2)
        self.paging_samples = self.paging_samples+1 if paging_rate > 8*1024**2 else 0
        pressure = sample.get('pressure_level') == 4 or self.paging_samples >= 2
        constrained = (not sample.get('ok') or sample.get('available_estimate_bytes', 0) < self.reserve
                       or pressure
                       or sample.get('rss_bytes', 0) > self.rss_limit
                       or sample.get('cpu_percent', 0) > 650 or buffer_full)
        if constrained:
            self.hold = 'memory/CPU margin or bounded intake queue'
            if self.target > 1:
                self.target = max(1, self.target//2)
                self.epoch, self.epoch_count = now, completed
                self.previous_rate = None
            return 0 if (not sample.get('ok') or sample.get('available_estimate_bytes', 0) < self.reserve
                         or pressure
                         or sample.get('rss_bytes', 0) > self.rss_limit) else self.target
        self.hold = None
        if self.probe_after is not None and now >= self.probe_after:
            self.ceiling = self.maximum
            self.probe_after = None
            self.previous_rate = None
        if supply_limited:
            self.hold = 'waiting for prepared papers; concurrency trial deferred'
            return self.target
        elapsed, count = now-self.epoch, completed-self.epoch_count
        if elapsed >= self.interval and count >= max(8, self.target//4):
            rate = count/elapsed
            change = {'at': joint.now(), 'concurrency': self.target,
                      'completed': count, 'seconds': round(elapsed, 2), 'papers_per_hour': round(rate*3600, 1),
                      'rss_bytes': sample.get('rss_bytes'), 'available_estimate_bytes': sample.get('available_estimate_bytes')}
            if self.previous_rate is not None and rate < self.previous_rate*1.05:
                self.ceiling = max(1, self.target//2)
                self.probe_after = now+600
                self.target = min(self.target, self.ceiling)
                change['decision'] = 'hold_lower_concurrency_no_measured_gain'
                self.previous_rate = None
            elif self.target < self.ceiling:
                self.previous_rate = rate
                self.target = min(self.ceiling, self.target*2)
                change['decision'] = 'increase'
            else:
                change['decision'] = 'hold'
            self.history.append(change)
            self.history = self.history[-100:]
            self.epoch, self.epoch_count = now, completed
        return self.target


class Ledger:
    def __init__(self, path, papers):
        self.db = sqlite3.connect(path)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS jobs (arxiv TEXT PRIMARY KEY, position INTEGER UNIQUE, state TEXT NOT NULL)')
        self.db.execute('CREATE INDEX IF NOT EXISTS jobs_state_position ON jobs(state,position)')
        if not self.db.execute('SELECT 1 FROM jobs LIMIT 1').fetchone():
            self.db.executemany('INSERT INTO jobs VALUES (?, ?, ?)',
                                [(p['arxiv'], i, 'pending') for i, p in enumerate(papers)])
            self.db.commit()
        if self.db.execute('SELECT count(*) FROM jobs').fetchone()[0] != len(papers):
            raise ValueError('Ledger/manifest size mismatch')

    def set(self, arxiv, state):
        self.db.execute('UPDATE jobs SET state=? WHERE arxiv=?', (state, arxiv))
        self.db.commit()

    def take(self, count):
        return [x[0] for x in self.db.execute("SELECT position FROM jobs WHERE state='pending' ORDER BY position LIMIT ?", (count,))]

    def counts(self):
        return dict(self.db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))

    def unfinished(self):
        return list(self.db.execute("SELECT arxiv,state FROM jobs WHERE state NOT IN ('pending','ingested','retry','invalid','interrupted','source_unavailable')"))

    def close(self):
        self.db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        self.db.close()



def prepare_source(identifier, corpus):
    """Retry only transient local file access, before any model call is possible."""
    transient_errors = []
    for attempt in range(3):
        try:
            body, provenance = read_source(identifier, corpus)
        except (AwaitingSource, ValueError, OSError) as error:
            transient = (isinstance(error, OSError) and error.errno in (35, 60, 89)) or bool(
                re.search(r'\[Errno (?:35|60|89)\]', str(error))) or str(error).startswith(
                    'Retained source preparation timed out:')
            if not transient or attempt == 2:
                raise
            transient_errors.append(str(error)[:500])
            time.sleep(0.5*(attempt+1))
        else:
            provenance = dict(provenance)
            provenance['local_read_attempts'] = attempt+1
            if transient_errors:
                provenance['transient_local_read_errors'] = transient_errors
            return body, provenance


def extract(client, job, paper, body, provenance, instructions, definitions, schema, reasoning="medium"):
    job.mkdir(parents=True, exist_ok=True)
    write_json(job/'source.json', provenance)
    write_json(job/'state.json', {'state': 'running', 'paper': paper, 'started': joint.now(),
        'scope_revision': SCOPE, 'transport': 'shared-app-server'})
    metrics = {'provider': 'openai', 'model': joint.MODEL, 'reasoning': reasoning, 'usage': None,
               'transport': 'shared-app-server'}
    started = time.monotonic()
    requested = False
    try:
        message = joint.assemble(paper, body, instructions, definitions)
        metrics.update(prompt_chars=len(message), prompt_bytes=len(message.encode()))
        requested = True
        result, usage, raw = client.extract(message, schema)
        if usage is not None:
            metrics['usage'] = {'input_tokens': usage.get('inputTokens', 0),
                'cached_input_tokens': usage.get('cachedInputTokens', 0),
                'output_tokens': usage.get('outputTokens', 0),
                'reasoning_output_tokens': usage.get('reasoningOutputTokens', 0)}
        try:
            entries, annotations = joint.validate_response(paper, result, body, definitions)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
            row = {'state': 'invalid', 'reason': str(error), 'paper': paper, 'infrastructure': False}
        else:
            row = {key: result[key] for key in ('outcome', 'coverage', 'reason', 'confidence', 'uncertainty_reason')}
            row.update(state='retry' if result['outcome'] == 'retry' else 'ready', paper=paper,
                       entries=entries, annotations=annotations, infrastructure=False,
                       result_sha256=joint.digest(raw.encode()))
        row['quality'] = assessment(row, result)
    except TimeoutError as error:
        row = {'state': 'retry', 'category': 'worker_timeout', 'reason': str(error),
               'paper': paper, 'infrastructure': False}
        row['quality'] = assessment(row)
    except Exception as error:
        row = {'state': 'retry', 'reason': str(error)[:2000], 'paper': paper,
               'infrastructure': requested}
        row['quality'] = assessment(row)
    finally:
        metrics.update(elapsed_seconds=round(time.monotonic()-started, 3), finished=joint.now())
        write_json(job/'metrics.json', metrics)
    # Validated deltas survive coordinator failure. These are deleted by intake;
    # raw messages, reasoning, prompts and responses were never written to disk.
    write_json(job/'intake.json', row)
    return row


def run(directory, *, execute=False, maximum=500, reserve_gib=2, rss_limit_gib=4,
        readers=16, max_papers=None, reasoning="medium"):
    directory = Path(directory).resolve()
    manifest_path = directory/'papers.json'
    papers = joint.read(manifest_path)['papers']
    by_arxiv = {p['arxiv']: p for p in papers}
    if len(by_arxiv) != len(papers):
        raise ValueError('Repeated arXiv version in manifest')
    source = directory/'catalogue.json'
    production = ROOT/'atlas'/'catalogue.json'
    if source.resolve() == production.resolve():
        raise ValueError('Full rerun requires its own private catalogue')
    executable = joint.DEFAULT_EXECUTABLE
    instructions, definitions, schema = joint.context(), joint.taxonomies(), joint.response_schema()
    corpus = ROOT/'corpus'/'hep-ph'
    config = {'version': VERSION, 'model': joint.MODEL, 'reasoning': reasoning,
        'manifest_sha256': joint.digest(manifest_path.read_bytes()), 'papers': len(papers),
        'context_sha256': joint.digest(instructions.encode()),
        'joint_instructions_sha256': joint.digest(joint.JOINT_INSTRUCTIONS.encode()),
        'taxonomies_sha256': joint.digest(json.dumps(definitions, sort_keys=True).encode()),
        'schema_sha256': joint.digest(json.dumps(schema, sort_keys=True).encode()),
        'runner_sha256': joint.digest(Path(__file__).read_bytes()),
        'client_sha256': joint.digest(Path(__file__).with_name('shared_client.py').read_bytes()),
        'source': str(source), 'corpus': str(corpus), 'executable': executable,
        'max_concurrency': maximum, 'reserve_gib': reserve_gib, 'rss_limit_gib': rss_limit_gib,
        'source_readers': readers, 'local_file_access_policy': 'at-most-three-transient-reads-before-model',
        'scientific_settings': server_config(reasoning), 'scope_revision': SCOPE,
        **source_preparation_policy()}
    if not execute:
        return {'dry_run': True, **config}
    if not 1 <= readers <= 32:
        raise ValueError('At most thirty-two bounded local TeX readers')
    governor = Governor(maximum=maximum, reserve_gib=reserve_gib, rss_limit_gib=rss_limit_gib)
    with exclusive_lock(directory/'run.lock'):
        if (directory/'config.json').exists() and joint.read(directory/'config.json') != config:
            raise ValueError('Frozen scientific/operational configuration changed')
        write_json(directory/'config.json', config)
        write_json(directory/'response.schema.json', schema)
        jobs = directory/'jobs'
        jobs.mkdir(exist_ok=True)
        ledger = Ledger(directory/'ledger.sqlite', papers)
        # Recover only validated journals. Never repeat an ambiguously completed call.
        for arxiv, state in ledger.unfinished():
            job = jobs/job_id(arxiv)
            if (job/'intake.json').exists():
                joint.intake(directory, [joint.read(job/'intake.json')], source)
                ledger.set(arxiv, joint.read(job/'state.json')['state'])
            elif (job/'state.json').exists() and joint.read(job/'state.json')['state'] in TERMINAL:
                ledger.set(arxiv, joint.read(job/'state.json')['state'])
            elif state in ('preparing', 'prepared'):
                ledger.set(arxiv, 'pending')
            else:
                row = {'state': 'interrupted', 'paper': by_arxiv[arxiv],
                       'reason': 'Prior paid attempt interrupted; never automatically resubmitted'}
                joint.intake(directory, [row], source)
                ledger.set(arxiv, 'interrupted')
        terminating = Event()
        handlers = {sig: signal.signal(sig, lambda *_: terminating.set()) for sig in (signal.SIGINT, signal.SIGTERM)}
        old_nice = os.nice(0)
        if old_nice < 10:
            os.nice(10-old_nice)
        source_futures, active = {}, {}
        prepared, results = deque(), []
        prepared_bytes = 0
        writer = None
        writer_rows = []
        stop_reason = None
        completed = 0
        dispatched = 0
        started = time.monotonic()
        last_status = last_sample = last_flush = 0
        sample = {'ok': False}
        allowed = 0
        counters = Counter()
        client = None
        phase = 'starting'
        try:
            client = SharedClient(executable, reasoning=reasoning)
            with ThreadPoolExecutor(max_workers=readers, thread_name_prefix='atlas-tex') as prep_pool, \
                 ThreadPoolExecutor(max_workers=maximum, thread_name_prefix='atlas-paper') as model_pool, \
                 ThreadPoolExecutor(max_workers=1, thread_name_prefix='atlas-intake') as writer_pool:
                while True:
                    now = time.monotonic()
                    if any((directory/p).exists() for p in ('STOP', 'PAUSE')) or (directory.parent/'STOP').exists():
                        stop_reason = 'User STOP/pause marker; submitted calls drain'
                    if terminating.is_set():
                        stop_reason = 'Termination requested; submitted calls drain'
                    if max_papers is not None and dispatched >= max_papers:
                        stop_reason = 'Bounded capacity pilot finished; ready for continuation without repeats'
                    for future in list(active):
                        if not future.done():
                            continue
                        arxiv = active.pop(future)
                        row = future.result()
                        results.append(row)
                        ledger.set(arxiv, 'intake_pending')
                        completed += 1
                        counters[row['state']] += 1
                        if row.get('infrastructure'):
                            stop_reason = row['reason']
                    if writer is not None and writer.done():
                        writer.result()
                        for row in writer_rows:
                            arxiv = row['paper']['arxiv']
                            ledger.set(arxiv, joint.read(jobs/job_id(arxiv)/'state.json')['state'])
                        writer = None
                        writer_rows = []
                        last_flush = now
                    if results and writer is None and (len(results) >= 64 or now-last_flush > 15 or stop_reason):
                        writer_rows, results = results[:128], results[128:]
                        writer = writer_pool.submit(joint.intake, directory, writer_rows, source)
                    for future in list(source_futures):
                        if not future.done():
                            continue
                        paper = source_futures.pop(future)
                        try:
                            body, provenance = future.result()
                        except (AwaitingSource, ValueError, OSError) as error:
                            job = jobs/job_id(paper['arxiv'])
                            job.mkdir(exist_ok=True)
                            row = {'state': 'source_unavailable', 'paper': paper, 'reason': str(error)[:1000]}
                            write_json(job/'intake.json', row)
                            results.append(row)
                            ledger.set(paper['arxiv'], 'intake_pending')
                        else:
                            prepared.append((paper, body, provenance))
                            prepared_bytes += len(body.encode())
                            ledger.set(paper['arxiv'], 'prepared')
                    if now-last_sample >= 15:
                        sample = host_sample(os.getpid())
                        allowed = governor.update(sample, completed, now=now,
                            buffer_full=len(results)+len(writer_rows) > 256,
                            supply_limited=not prepared and len(active) < governor.target*0.75)
                        last_sample = now
                    if not stop_reason:
                        while prepared and len(active) < allowed and len(results)+len(writer_rows) < 256:
                            paper, body, provenance = prepared.popleft()
                            prepared_bytes -= len(body.encode())
                            ledger.set(paper['arxiv'], 'running')
                            active[model_pool.submit(extract, client, jobs/job_id(paper['arxiv']),
                                paper, body, provenance, instructions, definitions, schema, reasoning)] = paper['arxiv']
                            dispatched += 1
                            if max_papers is not None and dispatched >= max_papers:
                                break
                        if (len(prepared) < readers and prepared_bytes < 32*1024**2 and allowed
                                and sample.get('cpu_percent', 0) < 650
                                and sample.get('available_estimate_bytes', 0) >= governor.reserve+GIB/2):
                            for position in ledger.take(readers-len(source_futures)):
                                paper = papers[position]
                                ledger.set(paper['arxiv'], 'preparing')
                                source_futures[prep_pool.submit(prepare_source, paper['arxiv'], corpus)] = paper
                    if now-last_status >= 15:
                        counts = ledger.counts()
                        phase = 'draining' if stop_reason else ('running' if active else 'waiting_for_resources')
                        write_json(directory/'status.json', {'updated': joint.now(), 'phase': phase,
                            'pid': os.getpid(), 'model': joint.MODEL, 'reasoning': reasoning,
                            'reason': stop_reason, 'counts': counts, 'papers': len(papers),
                            'calls_running': len(active), 'source_readers_running': len(source_futures),
                            'prepared': len(prepared), 'prepared_bytes': prepared_bytes,
                            'intake_buffered': len(results)+len(writer_rows),
                            'completed_this_invocation': completed, 'dispatched_this_invocation': dispatched,
                            'concurrency_target': governor.target, 'dispatch_limit': allowed,
                            'resource_hold': governor.hold, 'resources': sample,
                            'capacity_trials': governor.history, 'elapsed_seconds': round(now-started, 2)})
                        last_status = now
                    counts = ledger.counts() if not active and not source_futures else None
                    if not active and not source_futures and not results and writer is None:
                        if stop_reason or (not prepared and not counts.get('pending')):
                            phase = 'stopped' if stop_reason else 'completed'
                            break
                    time.sleep(0.2)
        except BaseException as error:
            phase = 'failed'
            stop_reason = str(error)[:2000]
            raise
        finally:
            if client is not None:
                client.close()
            for paper, *_ in prepared:
                ledger.set(paper['arxiv'], 'pending')
            counts = ledger.counts()
            old = joint.read(directory/'status.json') if (directory/'status.json').exists() else {}
            write_json(directory/'status.json', {**old, 'updated': joint.now(), 'phase': phase,
                'reason': stop_reason, 'counts': counts, 'calls_running': 0,
                'source_readers_running': 0, 'prepared': 0, 'prepared_bytes': 0,
                'intake_buffered': 0, 'completed_this_invocation': completed})
            ledger.close()
            for sig, handler in handlers.items():
                signal.signal(sig, handler)
        return joint.read(directory/'status.json')


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--max-concurrency', type=int, default=500)
    parser.add_argument('--reserve-gib', type=float, default=2)
    parser.add_argument('--rss-limit-gib', type=float, default=4)
    parser.add_argument('--readers', type=int, default=16)
    parser.add_argument('--max-papers', type=int)
    parser.add_argument('--reasoning', choices=('low','medium','high'), default='medium')
    args = parser.parse_args()
    print(json.dumps(run(args.run_dir, execute=args.execute, maximum=args.max_concurrency,
        reserve_gib=args.reserve_gib, rss_limit_gib=args.rss_limit_gib,
        readers=args.readers, max_papers=args.max_papers, reasoning=args.reasoning), indent=2))


if __name__ == '__main__':
    main()
