"""Audit/consolidate gauge-automorphism duplicates; dry-run unless --write.

Coordinate-specific fingerprints are preserved for each survivor. Obsolete
entry IDs become aliases and exact evidence is transported along the proved
global relabelling. Original authoritative files are backed up before writing.
"""
from argparse import ArgumentParser
from collections import defaultdict
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import gzip
import json

from .catalogue import SOURCE, ROOT, identity, ingest, source_lock, validate, write_json
from .completion_provenance import refresh_flag
from .gauge_automorphisms import orbit_identity, rebind_reference, screening_key


def audit(source=SOURCE):
    raw=Path(source).read_bytes();data=json.loads(raw);buckets=defaultdict(list)
    for entry in data['entries']:
        buckets[screening_key(entry['specification'])].append(entry)
    groups=[];compared=0
    for bucket in buckets.values():
        if len(bucket)<2:
            continue
        exact=defaultdict(list)
        for entry in bucket:
            exact[orbit_identity(entry['specification'])['fingerprint']].append(entry)
        groups.extend(group for group in exact.values() if len(group)>1)
        compared+=len(bucket)
    return {'source_sha256':sha256(raw).hexdigest(),'entries':len(data['entries']),
            'screened_entries':len(data['entries']),'exact_comparisons':compared,
            'groups':[[{'id':e['id'],'name':e['name'],'references':len(e['references']),
                        'fingerprint':identity(e['specification'])['fingerprint']}
                       for e in group] for group in groups]}


def merge_values(left,right):
    """Combine annotations only; conflicting scalar metadata is never guessed."""
    if left==right:
        return left
    if isinstance(left,list) and isinstance(right,list):
        return left+[item for item in right if item not in left]
    if isinstance(left,dict) and isinstance(right,dict):
        for key,value in right.items():
            left[key]=merge_values(left[key],value) if key in left else value
        return left
    raise ValueError('Conflicting metadata while consolidating automorphic entries')


def remap(value,mapping):
    """Map exact IDs/fingerprints, including dictionary keys, not evidence text."""
    if isinstance(value,str):
        return mapping.get(value,value)
    if isinstance(value,list):
        return [remap(item,mapping) for item in value]
    if isinstance(value,dict):
        result={}
        for key,item in value.items():
            newkey=mapping.get(key,key);item=remap(item,mapping)
            result[newkey]=merge_values(result[newkey],item) if newkey in result else item
        return result
    return value


def remap_sidecar(value,mapping):
    result=remap(value,mapping)
    papers=result.get('papers',{})
    if isinstance(papers,dict):
        for receipt in papers.values():
            if 'models' in receipt:
                models={}
                for model in receipt['models']:
                    key=model['entry_id']
                    models[key]=merge_values(models[key],model) if key in models else model
                receipt['models']=list(models.values())
    return result


def consolidate(data,plan,*,rebind=rebind_reference,check_pair=None):
    """Pure in-memory consolidation with reference and old-URL preservation."""
    data=deepcopy(data);entries={e['id']:e for e in data['entries']}
    idmap={};fpmap={};merged=[]
    papers={p['id']:p for p in data['papers']}
    before_links={(e['id'],r['paper_id']) for e in data['entries'] for r in e['references']}
    old_names={key for e in data['entries'] for key in [e['id'],*[a['id'] for a in e.get('aliases',[])]]}
    for group in plan['groups']:
        # Preserve the first established catalogue slot, not the shortest hash.
        target=entries[group[0]['id']];target_fp=identity(target['specification'])['fingerprint']
        for row in group:
            if identity(entries[row['id']]['specification'])['fingerprint']!=row['fingerprint']:
                raise ValueError('Audit no longer matches the entry: '+row['id'])
        for row in group[1:]:
            old=entries[row['id']];candidate=deepcopy(old)
            if check_pair is not None:
                check_pair(old,target)
            candidate['references']=[rebind(ref,old['specification'],target['specification'])
                                     for ref in old['references']]
            candidate['specification']=deepcopy(target['specification']);refresh_flag(candidate)
            # The normal intake merges evidence into the same survivor object.
            # Only papers actually referenced by the candidate are needed for
            # its validation; the full catalogue is validated before writing.
            local={'schema_version':data['schema_version'],'entries':[target],
                   'papers':[papers[ref['paper_id']] for ref in candidate['references']]}
            _,saved=ingest(local,candidate,_fingerprints={target_fp:target})
            if saved!=target['id']:
                raise ValueError('Consolidation did not reuse the intended theory')
            idmap[old['id']]=target['id'];fpmap[row['fingerprint']]=target_fp
            merged.append({'removed_id':old['id'],'retained_id':target['id'],
                           'old_fingerprint':row['fingerprint'],'retained_fingerprint':target_fp})
    data['entries']=[e for e in data['entries'] if e['id'] not in idmap]
    after_links={(e['id'],r['paper_id']) for e in data['entries'] for r in e['references']}
    if {(idmap.get(e,e),p) for e,p in before_links} != after_links:
        raise ValueError('Consolidation changed the paper-reference membership')
    names={key for e in data['entries'] for key in [e['id'],*[a['id'] for a in e.get('aliases',[])]]}
    if names!=old_names:
        raise ValueError('Consolidation lost an established entry or alias URL')
    # Validate changed entries immediately; the final full validation is done by
    # the write operation before any authoritative source is replaced.
    changed={m['retained_id'] for m in merged}
    validate({**data,'entries':[e for e in data['entries'] if e['id'] in changed]})
    return data,{**idmap,**fpmap},merged


def apply(plan,source=SOURCE,report=None,backup=None,*,consolidator=consolidate,
          remap_store=None,policy=None):
    source=Path(source)
    report=Path(report or ROOT/'atlas/reviews/2026-11-30-gauge-automorphisms.json')
    backup=Path(backup or ROOT/'output/gauge-automorphism-consolidation-20261130/backups')
    with source_lock(source):
        raw=source.read_bytes()
        if sha256(raw).hexdigest()!=plan['source_sha256']:
            raise ValueError('Catalogue changed since the audit; run a fresh audit')
        if report.exists():
            raise ValueError('Refusing to overwrite an earlier consolidation report')
        data,mapping,merges=consolidator(json.loads(raw),plan)
        if not merges:
            return {'before':len(data['entries']),'after':len(data['entries']),
                    'merged_entries':0,'merges':[]}
        print('Validating the complete consolidated catalogue...',flush=True)
        validate(data)
        sidecars={}
        for name in ('literature_links.json','extraction_reviews.json','literature_baseline.json',
                     'attributions.json','attribution_reviews.json'):
            path=source.with_name(name)
            if not path.exists():
                continue
            original=path.read_bytes();old=json.loads(original)
            new=remap_store(name,old,mapping) if remap_store else remap_sidecar(old,mapping)
            if new!=old:
                sidecars[path]=(original,new)
        backup.mkdir(parents=True,exist_ok=False)
        originals={source:raw,**{p:v[0] for p,v in sidecars.items()}}
        hashes={}
        for path,body in originals.items():
            target=backup/(path.name+'.gz')
            target.write_bytes(gzip.compress(body,compresslevel=6,mtime=0))
            if gzip.decompress(target.read_bytes())!=body:
                raise ValueError('Backup verification failed')
            hashes[path.name]=sha256(body).hexdigest()
        result={**plan,'applied_at':datetime.now(timezone.utc).isoformat(),
                'before':plan['entries'],'after':len(data['entries']),
                'merged_entries':len(merges),'merges':merges,'original_sha256':hashes,
                'backup_directory':str(backup.relative_to(ROOT)) if backup.is_relative_to(ROOT) else str(backup),
                'updated_sidecars':[p.name for p in sidecars],
                'policy':policy or 'Global finite Dynkin-diagram automorphisms on complete inventories; existing coordinate fingerprints retained; numerical/family overlaps unchanged.'}
        report.parent.mkdir(parents=True,exist_ok=True)
        # A journal plus verified originals makes this multi-file update
        # recoverable if interrupted between individually atomic replacements.
        write_json(backup.parent/'journal.json',result)
        for path,(_,new) in sidecars.items():
            write_json(path,new)
        write_json(source,data)
        write_json(report,result)
        return result


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=SOURCE)
    parser.add_argument('--plan',type=Path,help='Reuse a source-hash-guarded audit')
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    plan=json.loads(args.plan.read_text()) if args.plan else audit(args.source)
    if args.write:
        result=apply(plan,args.source,args.report)
        print(json.dumps({k:result[k] for k in ('before','after','merged_entries')},indent=2))
    else:
        print(json.dumps(plan,indent=2))


if __name__=='__main__':
    main()
