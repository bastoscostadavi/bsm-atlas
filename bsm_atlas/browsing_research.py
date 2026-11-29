"""Resumable, browsing-enabled Terra research; never writes canonical credits."""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import threading
import time

from .attribution_research import utc, validate_date
from .attribution_sources import prepared_source
from .attribution_review import MODEL, digest
from .catalogue import ROOT, SOURCE, exclusive_lock, write_json
from .shared_client import SharedClient, ClientError


def obj(properties):
    return {'type':'object','additionalProperties':False,'properties':properties,'required':list(properties)}


STRING = {'type':'string'}
STRINGS = {'type':'array','items':STRING}
EVIDENCE = obj({k:STRING for k in ('source_id','locator','quote')})
PROPOSAL = obj({**{k:STRING for k in ('source_id','title','url','date')},
    'authors':STRINGS,'date_precision':{'type':'string','enum':['year','month','day']},
    'date_basis':{'type':'string','enum':['submission','publication','version']},
    'evidence':{'type':'array','items':EVIDENCE}})
PRIMARY = obj({**{k:STRING for k in ('source_id','url','title','date','date_precision','local_text_path','text_sha256')},
    'authors':STRINGS,'primary':{'type':'boolean'},
    'access':{'type':'string','enum':['full_text','abstract','metadata','unavailable']},
    'read_scope':{'type':'string','enum':['complete','relevant_sections','abstract_only','metadata_only']},
    'sections_checked':STRINGS})
RESPONSE = obj({'schema_version':{'type':'string','enum':['bsm-atlas-browsing-attribution-result-1']},
    **{k:STRING for k in ('entry_id','fingerprint','model','completed_at','priority_explanation','notes')},
    'decision':{'type':'string','enum':['supported_proposal','documented_use','atlas_completion','needs_evidence','rejected']},
    'proposals':{'type':'array','items':PROPOSAL},'sources':{'type':'array','items':PRIMARY},
    'documented_uses':{'type':'array','items':PROPOSAL,
        'description':'Matching primary uses with unresolved original priority; these never create proposer credits.'},
    'inventory_match':obj({'matches':{'type':['boolean','null']},'explanation':STRING,'atlas_assumptions':STRINGS}),
    'remaining_leads':{'type':'array','items':obj({k:STRING for k in ('citation','url','reason')})},
    'browsing_log':{'type':'array','items':obj({k:STRING for k in ('query','url','outcome')})},
    'baseline_comparison':obj({k:STRING for k in ('baseline_decision','what_changed')})})


def retained_sources(packet, directory):
    """Read verified retained bytes only; missing local text remains a web lead."""
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    ready=[]; seen=set(); gaps=[]
    for s in packet.get('local_primary_sources',[]):
        try:
            data=Path(s['text_path']).read_bytes()
            if sha256(data).hexdigest()!=s['text_sha256']:raise ValueError('Retained source hash mismatch')
            ready.append({**s,'text':data.decode('utf-8')});seen.add(s['source_id'])
        except (ValueError,OSError,KeyError) as error:gaps.append(str(error))
    sources=list(packet.get('baseline_review',{}).get('sources',[]))
    lead=(packet.get('first_pass',{}).get('earliest_linked_papers') or [{}])[0]
    if lead.get('arxiv') and not any(s.get('metadata',{}).get('arxiv')==lead['arxiv'] for s in sources):
        sources.insert(0,{'source_id':lead.get('paper_id'),'url':'https://arxiv.org/abs/'+lead['arxiv'],
                         'metadata':lead,'complete':True})
    for source in sources:
        if not source.get('complete') or source.get('source_id') in seen:continue
        meta=source.get('metadata',{});origin=source.get('provenance',{})
        try:
            if meta.get('arxiv'):
                text=prepared_source(meta['arxiv'])['text']
            elif origin.get('pdf_path'):
                pdf=Path(origin['pdf_path'])
                if sha256(pdf.read_bytes()).hexdigest()!=origin.get('pdf_sha256'):raise ValueError('Retained PDF hash mismatch')
                text=subprocess.run(['pdftotext','-layout',str(pdf),'-'],capture_output=True,timeout=60,check=True).stdout.decode('utf-8',errors='replace')
            else:continue
            key=sha256(text.encode()).hexdigest();path=directory/(key+'.txt')
            # Each job owns a separate directory, so workers never race on this file.
            path.write_bytes(text.encode())
            ready.append({'source_id':source['source_id'],'url':source.get('url',''),'metadata':meta,
                          'text_path':str(path.resolve()),'text_sha256':key,'text':text})
            seen.add(source['source_id'])
        except (ValueError,OSError,subprocess.SubprocessError) as error:gaps.append(str(error))
    return ready,gaps


def validate_result(result, entry, tool_log):
    if not tool_log:raise ValueError('Research turn performed no browsing; not accepted as browsing-enabled work')
    if result.get('schema_version')!='bsm-atlas-browsing-attribution-result-1':raise ValueError('Invalid result schema')
    for field in ('entry_id','fingerprint'):
        if result.get(field)!=entry[field]:raise ValueError('Result '+field+' mismatch')
    if result.get('model')!=MODEL:raise ValueError('Unexpected research model')
    positive=result.get('decision')=='supported_proposal'
    if bool(result.get('proposals'))!=positive:raise ValueError('Only supported proposals may carry positive credits')
    sources={s['source_id']:s for s in result['sources']};quoted=Counter()
    for use in result.get('documented_uses',[]):
        identifier=use.get('source_id')
        if not identifier or identifier not in sources:
            raise ValueError('Unbound documented use source')
        for evidence in use.get('evidence',[]):
            if evidence.get('source_id')!=identifier or not evidence.get('locator') or not evidence.get('quote'):
                raise ValueError('Unbound documented use evidence')
    if positive and result['inventory_match']['matches'] is not True:raise ValueError('No recorded exact inventory match')
    for proposal in result.get('proposals',[]):
        source=sources.get(proposal['source_id'],{})
        if not (source.get('primary') and source.get('access')=='full_text' and source.get('read_scope') in {'complete','relevant_sections'}):
            raise ValueError('Proposal requires recorded primary full-text access')
        if not proposal.get('authors') or not proposal.get('evidence'):raise ValueError('Proposal authors/evidence missing')
        validate_date(proposal['date'],proposal['date_precision'])
        for evidence in proposal['evidence']:
            if evidence['source_id']!=proposal['source_id'] or not evidence['locator'] or not evidence['quote']:raise ValueError('Unbound proposal evidence')
            quoted[evidence['source_id']]+=len(evidence['quote'].split())
    if any(n>24 for n in quoted.values()):raise ValueError('Excerpts exceed 24 words per source')
    return result


def run(directory, *, workers=8, timeout=900, limit=None, entry_ids=None, retry_failed=False):
    directory=Path(directory).resolve()
    manifest=json.loads((directory/'manifest.json').read_bytes())
    if manifest['model']!=MODEL or manifest.get('independent_verification') is not False:raise ValueError('Unexpected research manifest')
    if sha256(SOURCE.read_bytes()).hexdigest()!=manifest['source_sha256']:raise ValueError('Source changed since this queue was frozen')
    for name in ('results','receipts','errors','sources'):(directory/name).mkdir(exist_ok=True)
    stop=threading.Event();active={};failed=0;done=0;consecutive_failures=0;state_lock=threading.Lock()
    entries=[e for e in manifest['entries'] if not entry_ids or e['entry_id'] in entry_ids]
    jobs=[e for e in entries if not (directory/'results'/(e['entry_id']+'.json')).exists()
          and (retry_failed or not (directory/'errors'/(e['entry_id']+'.json')).exists())]
    if limit is not None:jobs=jobs[:limit]
    def checkpoint(state,error=None):
        with state_lock:
            completed=[json.loads(p.read_bytes()) for p in (directory/'results').glob('*.json')]
            errors=list((directory/'errors').glob('*.json'))
            status={'state':state,'model':MODEL,'web_search':'live','independent_verification':False,
                'workers':workers,'queued':len(manifest['entries']),'completed':len(completed),
                'failed':len(errors),'remaining':len(manifest['entries'])-len(completed),
                'completed_this_run':done,'failed_this_run':failed,'active_entry_ids':list(active),
                'decisions':dict(Counter(r['decision'] for r in completed)),
                'pid':os.getpid(),'updated_at':utc(), 'run_directory':str(directory)}
            if error:status['error']=str(error)
            write_json(directory/'status.json',status)
    def handle_signal(*args):stop.set()
    previous_signals={s:signal.signal(s,handle_signal) for s in (signal.SIGTERM,signal.SIGINT)}
    try:
        with exclusive_lock(directory/'research.lock'):
            executable=shutil.which('codex')
            if not executable:raise RuntimeError('Existing Codex executable unavailable')
            checkpoint('starting')
            with_client=SharedClient(executable,model=MODEL,reasoning='medium',browsing=True)
            try:
                protocol=(directory/'PROTOCOL.md').read_text()
                matching=(directory/'matching-guidance.txt').read_text()
                chain_mode=manifest.get('research_mode')=='citation_chain'
                def work(entry):
                    id=entry['entry_id'];packet=json.loads((directory/entry['pack']).read_bytes())
                    local,gaps=retained_sources(packet,directory/'sources'/id)
                    compact={k:v for k,v in packet.items() if k not in {'local_primary_sources','source_helper'}}
                    previous_path=directory/'receipts'/(id+'.json')
                    if retry_failed and (directory/'errors'/(id+'.json')).exists():
                        compact['retry_error']=json.loads((directory/'errors'/(id+'.json')).read_bytes())
                        if previous_path.exists():
                            previous_raw=previous_path.read_bytes()
                            compact['previous_failed_result']=json.loads(previous_raw).get('result')
                            archive=directory/'attempts'/id/('receipt-'+sha256(previous_raw).hexdigest()+'.json')
                            archive.parent.mkdir(parents=True,exist_ok=True)
                            if not archive.exists():archive.write_bytes(previous_raw)
                    prompt=('Research this ONE entry. Use active web search and open primary sources; browsing is required. '
                      'You have browsing tools, but no shell or file tools. Local complete primary texts are supplied below, '
                      'so do not try to execute helpers. Follow predecessor citations and inspect the exact inventory, proposal wording and references. '
                      'No independent verification pass. Return only the requested JSON. Use the exact entry_id/fingerprint and model gpt-6.1-terra. '
                      'For newly browsed sources with no retained local file, return empty local_text_path and text_sha256; do not invent paths or hashes. '
                      'Copy only literal quotations including raw math spelling; at most 24 quoted words per source total. '
                      'Prefer one or two short excerpts per source. Each proposal evidence.source_id MUST exactly match its proposal.source_id '
                      'and an actual primary source in sources. proposals MUST be empty unless decision is supported_proposal; '
                      'record matching uses with unresolved priority in documented_uses instead. '
                      'The coordinator saves your JSON; do not attempt filesystem checkpointing. '
                      'A documented matching use does not establish original proposal. Keep all honest source/priority gaps.\n\n'
                      +'ACTIVE ENTRY ID: '+id+'\nACTIVE INVENTORY FINGERPRINT: '+entry['fingerprint']+'\n'
                      +protocol+'\n\n'+matching+'\nENTRY PACKET:\n'+json.dumps(compact,ensure_ascii=False)
                      +'\nRETAINED LOCAL PRIMARY SOURCES (complete text available, cite actual read_scope):\n'
                      +json.dumps(local,ensure_ascii=False)+'\nLOCAL ACCESS GAPS:\n'+json.dumps(gaps))
                    if len(prompt)>1_200_000:raise ValueError('Research prompt exceeds complete-source limit; requires manual browsing assignment')
                    tools=[]
                    if chain_mode:
                        from .citation_chains import response_schema
                        schema=response_schema(RESPONSE)
                    else:schema=deepcopy(RESPONSE)
                    for field,value in (('entry_id',id),('fingerprint',entry['fingerprint']),('model',MODEL)):
                        schema['properties'][field]={'type':'string','enum':[value]}
                    result,usage,raw=with_client.extract(prompt,schema,timeout=timeout,tool_log=tools)
                    receipt={'entry_id':id,'model':MODEL,'web_search':'live','independent_verification':False,
                        'research_mode':manifest.get('research_mode','browsing'),
                        'request_sha256':sha256(prompt.encode()).hexdigest(),'result':result,'usage':usage,
                        'transport_browsing_log':tools,'completed_at':utc()}
                    write_json(directory/'receipts'/(id+'.json'),receipt)
                    from .browsing_recovery import recover_result
                    result,repairs=recover_result(result,entry,tools)
                    if chain_mode:
                        from .citation_chains import validate_chain
                        validate_chain(result)
                    if repairs:
                        result['output_repairs']={'policy':'browsing-output-recovery-1','actions':repairs,
                            'original_receipt_sha256':sha256((directory/'receipts'/(id+'.json')).read_bytes()).hexdigest()}
                    result['completed_at']=utc()
                    write_json(directory/'results'/(id+'.json'),result)
                    (directory/'errors'/(id+'.json')).unlink(missing_ok=True)
                iterator=iter(jobs)
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    futures={}
                    def dispatch():
                        while not stop.is_set() and len(futures)<workers:
                            try:entry=next(iterator)
                            except StopIteration:break
                            active[entry['entry_id']]=True;futures[pool.submit(work,entry)]=entry
                    dispatch();checkpoint('running')
                    while futures:
                        finished,_=wait(futures,timeout=5,return_when=FIRST_COMPLETED)
                        if not finished:continue
                        for future in finished:
                            entry=futures.pop(future);id=entry['entry_id'];active.pop(id,None)
                            try:future.result()
                            except Exception as error:
                                failed+=1
                                consecutive_failures = consecutive_failures+1 if isinstance(error,(ClientError,TimeoutError)) else 0
                                write_json(directory/'errors'/(id+'.json'),{'entry_id':id,'error':str(error),'failed_at':utc()})
                                print(id,'FAILED',str(error),flush=True)
                                if consecutive_failures>=3:stop.set()
                            else:
                                done+=1;consecutive_failures=0;print(id,'completed',flush=True)
                        dispatch();checkpoint('stopping' if stop.is_set() else 'running')
                remaining=len(manifest['entries'])-len(list((directory/'results').glob('*.json')))
                state=('stopped' if stop.is_set() else 'complete' if not remaining
                       else 'batch_complete' if limit is not None or entry_ids else 'completed_with_failures')
                checkpoint(state)
            finally:with_client.close()
    except BaseException as error:
        checkpoint('failed',error);raise
    finally:
        for s,handler in previous_signals.items():signal.signal(s,handler)
