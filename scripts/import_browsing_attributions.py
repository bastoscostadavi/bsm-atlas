#!/usr/bin/env python3
"""Import saved Terra findings and optionally update still-uncredited investigations."""
from argparse import ArgumentParser
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from bsm_atlas.attribution_browsing import promoted_saved_record, uncredited_saved_record
from bsm_atlas.attribution_research import load_attributions, utc
from bsm_atlas.attribution_review import STORE, OUTPUT, SCHEMA, PROTOCOL, load_reviews
from bsm_atlas.authorship import authorship_data
from bsm_atlas.browsing_recovery import recover_result
from bsm_atlas.catalogue import SOURCE, source_lock, exclusive_lock, write_json


def checked_transport_log(result, receipt, entry, receipt_sha256):
    """Allow only the recorded mechanical transformation of an original reply."""
    tools=receipt.get('transport_browsing_log')
    if not tools:raise ValueError('Native receipt contains no browsing actions')
    original=deepcopy(receipt['result']);saved=deepcopy(result)
    original.pop('completed_at',None);saved.pop('completed_at',None)
    saved.pop('output_repairs',None)
    if original!=saved:
        normalized,actions=recover_result(receipt['result'],entry,tools)
        normalized.pop('completed_at',None)
        audit=result.get('output_repairs',{})
        if (normalized!=saved or audit.get('actions')!=actions
                or audit.get('original_receipt_sha256')!=receipt_sha256):
            raise ValueError('Accepted result differs from its receipt and recorded output repair')
    return tools


def import_selected(directory, selection, *, write=False, include_uncredited=False):
    directory=Path(directory).resolve();selection=Path(selection).resolve()
    chosen=json.loads(selection.read_bytes())
    if len({r['entry_id'] for r in chosen})!=len(chosen):raise ValueError('Duplicate selection')
    protocol=(directory/'PROTOCOL.md').read_text()
    manifest_path=directory/'manifest.json'
    chain_mode=manifest_path.exists() and json.loads(manifest_path.read_bytes()).get('research_mode')=='citation_chain'
    with source_lock(SOURCE), exclusive_lock(OUTPUT/'review.lock'), exclusive_lock(ROOT/'output/attribution-research/research.lock'):
        before=STORE.read_bytes();reviews=load_reviews();first=load_attributions()
        entries={e['id']:e for e in json.loads(SOURCE.read_bytes())['entries']}
        exported=[];imported=[]
        for n,row in enumerate(chosen):
            id=row['entry_id'];raw=(directory/'results'/(id+'.json')).read_bytes()
            if sha256(raw).hexdigest()!=row['result_sha256']:raise ValueError('Selected result changed: '+id)
            result=json.loads(raw);receipt_path=directory/'receipts'/(id+'.json')
            tools=None;receipt_sha=None
            if receipt_path.exists():
                receipt_raw=receipt_path.read_bytes();receipt=json.loads(receipt_raw)
                receipt_sha=sha256(receipt_raw).hexdigest()
                if chain_mode and receipt.get('research_mode')!='citation_chain':
                    raise ValueError('Citation-chain run requires a matching native receipt mode')
                tools=checked_transport_log(result,receipt,
                    {'entry_id':id,'fingerprint':first[id]['fingerprint']},receipt_sha)
            result,repairs=recover_result(result, {'entry_id':id,'fingerprint':first[id]['fingerprint']},
                                         tools or result.get('browsing_log',[]))
            if chain_mode:
                from bsm_atlas.citation_chains import validate_chain
                validate_chain(result)
            promote=promoted_saved_record
            if result['decision']!='supported_proposal':
                if not include_uncredited:raise ValueError('Uncredited research requires explicit --include-uncredited')
                promote=uncredited_saved_record
            reviews[id]=promote(entries[id],first[id],reviews.get(id),result,
                protocol_text=protocol,result_sha256=row['result_sha256'],transport_log=tools,receipt_sha256=receipt_sha)
            if repairs:reviews[id]['import_output_repairs']=repairs
            exported.append({'id':id,'attribution':first[id],'attribution_review':reviews[id]});imported.append(id)
            if (n+1)%25==0:print('Prepared',n+1,'of',len(chosen),flush=True)
        data={'schema_version':SCHEMA,'protocol':PROTOCOL,'entries':list(reviews.values())}
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'reviews.json';write_json(path,data);load_reviews(path)
        links=authorship_data(exported)['entry_authors']
        report={'written':write,'imported_entry_ids':imported,'supported_entries':sum(bool(reviews[id]['proposals']) for id in imported),
                'uncredited_research_updates':sum(not reviews[id]['proposals'] for id in imported),
                'proposal_papers':sum(len(reviews[id]['proposals']) for id in imported),
                'author_links':len(links),'independent_verification':False,
                'imported_at':utc(),'selection_sha256':sha256(selection.read_bytes()).hexdigest()}
        if write:
            backup=selection.parent/('reviews-before-'+sha256(before).hexdigest()+'.json')
            if not backup.exists():backup.write_bytes(before)
            write_json(STORE,data);report['store_sha256']=sha256(STORE.read_bytes()).hexdigest()
        write_json(selection.parent/'import-report.json',report)
        return report


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path);parser.add_argument('--selection',required=True,type=Path)
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--include-uncredited',action='store_true',help='Update research notes for uncredited entries; never clear existing proposer credits')
    args=parser.parse_args()
    report=import_selected(args.directory,args.selection,write=args.write,include_uncredited=args.include_uncredited)
    print(json.dumps({k:v for k,v in report.items() if k!='imported_entry_ids'},indent=2))


if __name__=='__main__':main()
