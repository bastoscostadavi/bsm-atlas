#!/usr/bin/env python3
"""Audit verified author-initial repairs offline; write only with --write."""
import argparse
import copy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from bsm_atlas.attribution_research import load_attributions, STORE as LUNA_STORE, utc
from bsm_atlas.attribution_review import OUTPUT, STORE, SCHEMA, PROTOCOL, load_reviews
from bsm_atlas.attribution_repairs import repair_initials, REPAIR_POLICY
from bsm_atlas.attribution_sources import prepared_source
from bsm_atlas.catalogue import SOURCE, exclusive_lock, source_lock, identity, write_json


def reconstruct_sources(provenance):
    """Read exact stored sources locally, checking bytes and extracted text."""
    result=[]
    for item in provenance:
        if not item.get('complete'): raise ValueError('Incomplete primary source')
        arxiv = item.get('metadata',{}).get('arxiv')
        if arxiv:
            text = prepared_source(arxiv)['text']
        else:
            origin=item.get('provenance',{}); path=Path(origin.get('pdf_path',''))
            raw=path.read_bytes()
            if sha256(raw).hexdigest() != origin.get('pdf_sha256'): raise ValueError('PDF hash mismatch')
            with TemporaryDirectory() as directory:
                local=Path(directory)/'source.pdf'; local.write_bytes(raw)
                result_process=subprocess.run(['pdftotext','-layout',str(local),'-'],capture_output=True,check=True,timeout=60)
            text=result_process.stdout.decode('utf-8',errors='replace')
        if sha256(text.encode()).hexdigest() != item.get('text_sha256'): raise ValueError('Primary text hash mismatch')
        result.append({k:copy.deepcopy(v) for k,v in item.items() if k != 'text_sha256'} | {'text':text})
    return result


def require_finished(output):
    path=Path(output)/'status.json'
    status = json.loads(path.read_text()) if path.is_file() else {}
    if status.get('state') not in {'complete','completed_with_failures'} or status.get('exports_state') == 'building':
        raise ValueError('Attribution review is not complete; repair is unavailable while the run is active or interrupted')


def run(*, write=False, output=OUTPUT, store=STORE, luna_store=LUNA_STORE, source=SOURCE):
    output,store,source=Path(output),Path(store),Path(source)
    # Both dry and write paths acquire the same locks as their corresponding writers.
    if write: require_finished(output)
    with exclusive_lock(output/'review.lock'), source_lock(source):
        if write: require_finished(output)
        catalogue=json.loads(source.read_text())
        entries={e['id']:e for e in catalogue['entries']}
        luna=load_attributions(luna_store); records=load_reviews(store)
        audit=[]; candidates={}; counts={'examined':0,'eligible':0,'skipped':0}
        for key, record in records.items():
            if record.get('route') not in {'investigate_cited','reassess_uncertain','recover_source'}: continue
            if not any(i.get('kind') == 'synthesis' and i.get('error') == 'Proposed author names do not match oldest-paper metadata' for i in record.get('validation_issues',[])): continue
            counts['examined']+=1
            try:
                if key not in entries or key not in luna: raise ValueError('Current catalogue or first pass missing')
                fingerprint=identity(entries[key]['specification'])['fingerprint']
                receipt_path=output/'receipts'/(key+'.json')
                raw=receipt_path.read_bytes(); receipt=json.loads(raw)
                if receipt.get('state') != 'complete' or receipt.get('record') != record: raise ValueError('Receipt does not match review store')
                sources=reconstruct_sources(record.get('sources',[]))
                repaired=repair_initials(record,luna[key],sources,current_fingerprint=fingerprint)
                if repaired is None: raise ValueError('Repair validation declined')
                repaired['repaired_at']=utc()
                candidates[key]=(repaired,receipt,raw,receipt_path)
                counts['eligible']+=1
                audit.append({'entry_id':key,'result':'eligible','authors':[p['authors'] for p in repaired['proposals']]})
            except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError) as error:
                counts['skipped']+=1; audit.append({'entry_id':key,'result':'skipped','reason':str(error)})
        report={'policy':REPAIR_POLICY,'generated_at':utc(),'written':write,'counts':counts,'entries':audit}
        if write:
            for key,(repaired,receipt,raw,receipt_path) in candidates.items():
                archive=output/'attempts'/key/(sha256(raw).hexdigest()+'.json'); archive.parent.mkdir(parents=True,exist_ok=True)
                if not archive.exists(): archive.write_bytes(raw)
                receipt['record']=repaired; receipt['offline_repair_policy']=REPAIR_POLICY
                write_json(receipt_path,receipt); records[key]=repaired
            write_json(store,{'schema_version':SCHEMA,'protocol':PROTOCOL,'entries':list(records.values())})
            status_path=output/'status.json'; status=json.loads(status_path.read_text())
            status['decision_counts']={x:sum(r.get('decision')==x for r in records.values()) for x in ('confirmed','corrected','rejected','needs_evidence')}
            status['route_counts']={x:sum(r.get('route')==x for r in records.values()) for x in ('verify_credited','investigate_cited','reassess_uncertain','recover_source')}
            status['initials_repair']={'policy':REPAIR_POLICY,'updated_at':utc(),**counts}
            if candidates:
                status['exports_state']='stale'
            write_json(status_path,status); write_json(output/'initials-repair-report.json',report)
        return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true',help='Apply validated repairs after the review has finished')
    args=parser.parse_args()
    report=run(write=args.write)
    print(json.dumps({'written':report['written'],**report['counts']}))
if __name__=='__main__': main()
