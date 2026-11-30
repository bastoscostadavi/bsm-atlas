#!/usr/bin/env python3
"""Repair saved output shape/excerpt failures; never change scientific decisions."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from bsm_atlas.browsing_recovery import recover_result
from bsm_atlas.browsing_research import validate_result
from bsm_atlas.catalogue import exclusive_lock, write_json
from bsm_atlas.attribution_research import utc


def recover(directory, *, write=False):
    directory=Path(directory).resolve();out=directory/'recovery-20261129';out.mkdir(exist_ok=True)
    run_manifest=json.loads((directory/'manifest.json').read_bytes())
    chain_mode=run_manifest.get('research_mode')=='citation_chain'
    manifest={e['entry_id']:e for e in run_manifest['entries']}
    def validate_mode(result):
        if chain_mode:
            from bsm_atlas.citation_chains import validate_chain
            validate_chain(result)
    with exclusive_lock(directory/'research.lock'):
        selection_path=out/'failed-selection.json'
        if selection_path.exists():selection=json.loads(selection_path.read_bytes())
        else:
            selection=[{'entry_id':p.stem,'error_sha256':sha256(p.read_bytes()).hexdigest()} for p in sorted((directory/'errors').glob('*.json'))]
            write_json(selection_path,selection)
        repaired=[];retry=[];retried=[];counts=Counter();audit=[]
        for selected in selection:
            id=selected['entry_id'];error_path=directory/'errors'/(id+'.json');receipt_path=directory/'receipts'/(id+'.json')
            audit_path=out/(id+'.json');result_path=directory/'results'/(id+'.json')
            if result_path.exists() and audit_path.exists():
                prior=json.loads(audit_path.read_bytes())
                if prior.get('state')=='repaired':
                    current=json.loads(result_path.read_bytes())
                    if sha256(json.dumps(current,sort_keys=True,ensure_ascii=False).encode()).hexdigest()!=prior['result_sha256']:
                        raise ValueError('Repaired checkpoint changed: '+id)
                    repaired.append(id);counts.update(a['action'] for a in prior['actions']);audit.append(prior);continue
            if not error_path.exists():
                if result_path.exists():
                    current=json.loads(result_path.read_bytes());receipt=json.loads(receipt_path.read_bytes())
                    validate_result(current,manifest[id],receipt.get('transport_browsing_log',[]))
                    validate_mode(current)
                    retried.append(id);audit.append({'entry_id':id,'state':'retry_completed','decision':current['decision']})
                else:
                    retry.append(id);audit.append({'entry_id':id,'state':'missing_error'})
                continue
            error_raw=error_path.read_bytes();entry=manifest[id]
            receipt_raw=receipt_path.read_bytes() if receipt_path.exists() else None
            row={'entry_id':id,'original_error':json.loads(error_raw),'error_sha256':sha256(error_raw).hexdigest()}
            if write:
                archive=directory/'attempts'/id;archive.mkdir(parents=True,exist_ok=True)
                error_archive=archive/('error-'+sha256(error_raw).hexdigest()+'.json')
                if not error_archive.exists():error_archive.write_bytes(error_raw)
                if receipt_raw:
                    receipt_archive=archive/('receipt-'+sha256(receipt_raw).hexdigest()+'.json')
                    if not receipt_archive.exists():receipt_archive.write_bytes(receipt_raw)
            try:
                if receipt_raw is None:raise ValueError('No completed model response; retry required')
                receipt=json.loads(receipt_raw);tools=receipt.get('transport_browsing_log',[])
                result,actions=recover_result(receipt['result'],entry,tools)
                result['output_repairs']={'policy':'browsing-output-recovery-1',
                    'original_receipt_sha256':sha256(receipt_raw).hexdigest(),'actions':actions}
                validate_result(result,entry,tools)
                validate_mode(result)
            except (ValueError,KeyError,TypeError) as error:
                row.update(state='retry_required',reason=str(error));retry.append(id)
            else:
                row.update(state='repaired',actions=actions,result_sha256=sha256(json.dumps(result,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
                if write:
                    write_json(result_path,result);write_json(audit_path,row);error_path.unlink()
                repaired.append(id);counts.update(a['action'] for a in actions)
            audit.append(row)
            if write and row['state']!='repaired':write_json(audit_path,row)
        report={'written':write,'policy':'browsing-output-recovery-1','original_failed':len(selection),
            'repaired':len(repaired),'retry_required':len(retry),'action_counts':dict(counts),
            'retry_completed':len(retried),'retry_completed_entry_ids':retried,
            'repaired_entry_ids':repaired,'retry_entry_ids':retry,'entries':audit,
            'updated_at':utc(),'independent_verification':False}
        write_json(out/'report.json',report)
        if write:
            status_path=directory/'status.json';status=json.loads(status_path.read_bytes())
            backup=out/'status-before.json'
            if not backup.exists():backup.write_bytes(status_path.read_bytes())
            results=[json.loads(p.read_bytes()) for p in (directory/'results').glob('*.json')]
            status.update(state='repaired_pending_retry' if retry else 'complete',completed=len(results),
                failed=len(list((directory/'errors').glob('*.json'))),remaining=len(manifest)-len(results),
                active_entry_ids=[],decisions=dict(Counter(r['decision'] for r in results)),
                recovered_outputs=len(repaired),updated_at=utc())
            write_json(status_path,status)
        return report


def main():
    p=ArgumentParser(description=__doc__);p.add_argument('directory',type=Path);p.add_argument('--write',action='store_true')
    a=p.parse_args();r=recover(a.directory,write=a.write)
    print(json.dumps({k:r[k] for k in ['written','original_failed','repaired','retry_required','action_counts','independent_verification']},indent=2))


if __name__=='__main__':main()
