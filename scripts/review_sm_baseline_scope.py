#!/usr/bin/env python3
"""Apply the curator's SM-baseline withdrawals; dry-run unless --write.

Withdraw precisely the eight reviewed Higgsless inventories and three reduced
SM-generation inventories. Other symbolic hypercharge families, independent
new-sector generation counts, and bibliography records are unchanged.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from bsm_atlas.catalogue import identity, source_lock, validate, write_json
from bsm_atlas.gauge_automorphisms import specifications

EXPECTED={
    'top-condensation-seesaw-fermionic-eft':'35f754a7e210d60e2a38233099ed3e4dac99fd032578f77084679fdd69657720',
    'top-seesaw-four-fermion-eft':'20d4c54dc9cb9441b8ffb72834f76ad2eae8ac5f4e8885336e9406243a18d3e9',
    'minimal-sextet-quark-condensation-model-4013320a2208':'4013320a22086b33b60d8d3760ce34124a591bea8341fd25e2a2a8e655e948e7',
    'sm-sextet-quark-doublet-no-higgs':'854be69f36cdd5ca8d073f9f14665494e477497ee941e8532df0faefe25cc933',
    'electroweak-model-without-higgs-particle':'08bdec43a8bf0d6b33cd9b0cc2a946f86f947d158203d978d0414dc6dcfaff91',
    'sm-three-right-handed-neutrinos-neutrino-condensation':'44dc17ded932ab4da3834aecce13c64a48647d1a5c10b5e950fd75e5db59cd91',
    'fermion-condensate-electroweak-model':'7fc2d2a8ad6b819c2b1e036a9327ee289ac145813c6e7c1cb6ecb1f45bbaa889',
    'qcd-dual-electric-sm':'9caff4f8d291a78904dcb45e1bd01f881e08bf6fb639ccf5e5c8a3f4ddd434d0',
    'two-generation-type-i-seesaw':'b57b157b15d95536e4bc53ed3f0ddcfbbc194816c01f7363458c557fe7f9f0f3',
    'one-family-neutral-right-handed-neutrino':'af77b9da8dad23087dfa25a486200fbc85ea8c45fe03d9d18b878c786b0af6e1',
    'one-family-dirac-neutrino-hypercharge-family':'72d49fce40dd6c6be74e8e2cc810665edeed9582a0d8c5fdcbd387da674a6162',
}
REDUCED={'two-generation-type-i-seesaw','one-family-neutral-right-handed-neutrino',
         'one-family-dirac-neutrino-hypercharge-family'}
REPORT=ROOT/'atlas/reviews/2026-11-30-sm-baseline-withdrawals.json'
REASON='Curator excludes this reviewed Higgsless or reduced-SM-generation inventory; do not restore it from historical extraction approvals.'


def review(data,links,registry,baseline,*,expected=EXPECTED,report_name=REPORT.name):
    originals={e['id']:e for e in data['entries'] if e['id'] in expected}
    if set(originals)!=set(expected):
        raise ValueError('Expected withdrawal entries missing; review may already be applied')
    for key,entry in originals.items():
        if identity(entry['specification'])['fingerprint']!=expected[key]:
            raise ValueError('Reviewed inventory changed: '+key)
    owners={name:entry['id'] for entry in originals.values()
            for name in [entry['id'],*[a['id'] for a in entry.get('aliases',[])]]}
    updated={**data,'entries':[e for e in data['entries'] if e['id'] not in originals]}
    annotations={**links,'papers':dict(links['papers'])}
    records={**registry,'papers':dict(registry['papers'])}
    frozen=deepcopy(baseline)
    report={'date':'2026-11-30','authority':'Explicit user instruction in the SM-inventory analysis',
        'scope':'Eight identified Higgsless SM inventories and three one-/two-generation SM inventories; other symbolic charge families are retained.',
        'before_counts':{'entries':len(data['entries']),'papers':len(data['papers'])},
        'after_counts':{'entries':len(updated['entries']),'papers':len(updated['papers'])},
        'superseded_entries':deepcopy(originals),
        'original_positions':{e['id']:i for i,e in enumerate(data['entries']) if e['id'] in originals},
        'withdrawals':{key:{'action':'withdrawn_by_curator','reason':'reduced_SM_generations' if key in REDUCED else 'identified_Higgsless_inventory',
                            'fingerprint':expected[key]} for key in originals},
        'previous_annotation_receipts':{},'previous_review_records':{},'detached_baseline':{}}
    for paper_id,receipt in links['papers'].items():
        detached=[m for m in receipt['models'] if m['entry_id'] in owners]
        bound=[key for key in receipt.get('model_fingerprints',{}) if key in owners]
        if not detached and not bound:continue
        report['previous_annotation_receipts'][paper_id]=deepcopy(receipt)
        new=deepcopy(receipt);new['models']=[m for m in new['models'] if m['entry_id'] not in owners]
        for model in detached:
            fp=receipt.get('model_fingerprints',{}).get(model['entry_id'],expected[owners[model['entry_id']]])
            item={'fingerprint':fp,'model':deepcopy(model)}
            if item not in new.setdefault('detached_models',[]):new['detached_models'].append(item)
        for key in bound:new.get('model_fingerprints',{}).pop(key,None)
        annotations['papers'][paper_id]=new
    for key,entry in originals.items():
        # The existing publication filter applies exclusions globally. Place
        # them only on real existing review records, so independent papers are
        # not accidentally converted into unreviewed Luna-origin records.
        paper_ids={r['paper_id'] for r in entry['references']} & records['papers'].keys()
        if not paper_ids:raise ValueError('No existing publication-review record for '+key)
        fingerprints=sorted({identity(image)['fingerprint'] for image in specifications(entry['specification'])})
        report['withdrawals'][key]['excluded_coordinate_fingerprints']=fingerprints
        for pid in paper_ids:
            if pid not in report['previous_review_records']:
                report['previous_review_records'][pid]=deepcopy(registry['papers'][pid])
                records['papers'][pid]=deepcopy(registry['papers'][pid])
            exclusions=records['papers'][pid].setdefault('manual_exclusions',[])
            for fp in fingerprints:
                if not any(row['fingerprint']==fp for row in exclusions):
                    exclusions.append({'fingerprint':fp,'entry_id':key,'reason':REASON,'review':report_name})
    saved_fps={key:value for key,value in frozen.get('entry_fingerprints',{}).items() if key in owners}
    report['detached_baseline']['entry_fingerprints']=saved_fps
    for key in saved_fps:del frozen['entry_fingerprints'][key]
    for kind in ('problems','mechanisms'):
        if kind not in frozen:continue
        payload=frozen[kind]
        report['detached_baseline'][kind]={
            'assessed_positions':[[i,key] for i,key in enumerate(payload['assessed']) if key in owners],
            'links':{key:value for key,value in payload['links'].items() if key in owners}}
        payload['assessed']=[key for key in payload['assessed'] if key not in owners]
        payload['links']={key:value for key,value in payload['links'].items() if key not in owners}
    if len(data['entries'])-len(updated['entries'])!=len(expected):raise AssertionError('Unexpected removal count')
    if updated['papers']!=data['papers']:raise AssertionError('Bibliography changed')
    return updated,annotations,records,frozen,report


def validation_cache(data,source_hash):
    """Reuse the prior full validation only for its exact certified bytes.

    Deletion leaves all retained specifications and reference coordinates
    unchanged. Cached fingerprints come from reference bindings checked during
    that full validation; unassessed spectra are recomputed normally.
    """
    previous=ROOT/'atlas/reviews/2026-11-30-gauge-automorphisms.json'
    if not previous.exists():return {}
    certificate=json.loads(previous.read_text()).get('verification',{})
    if (certificate.get('consolidated_source_sha256')!=source_hash
            or certificate.get('complete_catalogue_validation')!='passed'):return {}
    result={}
    for entry in data['entries']:
        known={r[key]['fingerprint'] for r in entry['references']
               for key in ('assumed_parts','inventory_witness') if key in r}
        if len(known)>1:raise ValueError('Inconsistent certified reference fingerprints')
        fp=next(iter(known)) if known else identity(entry['specification'])['fingerprint']
        result[json.dumps(entry['specification'],sort_keys=True,separators=(',',':'))]=fp
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=ROOT/'atlas/catalogue.json')
    parser.add_argument('--report',type=Path,default=REPORT)
    parser.add_argument('--write',action='store_true');args=parser.parse_args()
    with source_lock(args.source):
        if args.write and args.report.exists():raise ValueError('Refusing to overwrite an existing withdrawal audit')
        paths=[args.source,args.source.with_name('literature_links.json'),
               args.source.with_name('extraction_reviews.json'),args.source.with_name('literature_baseline.json')]
        raw={p:p.read_bytes() for p in paths};source_hash=sha256(raw[args.source]).hexdigest()
        original,links,registry,baseline=[json.loads(raw[p]) for p in paths]
        data,annotations,records,frozen,report=review(original,links,registry,baseline,report_name=args.report.name)
        print('Checking the retained catalogue and reference bindings...',flush=True)
        cache=validation_cache(data,source_hash)
        validate(data,_specification_cache=cache)
        report.update(original_sha256={p.name:sha256(body).hexdigest() for p,body in raw.items()},
                      validation='passed',verified_specification_cache=bool(cache),
                      applied_at=datetime.now(timezone.utc).isoformat() if args.write else None)
        print(json.dumps({'before':report['before_counts'],'after':report['after_counts'],
                          'removed_ids':list(report['withdrawals'])},indent=2),flush=True)
        if args.write:
            args.report.parent.mkdir(parents=True,exist_ok=True)
            # Recovery data precedes the individually atomic source updates.
            write_json(args.report,report)
            for path,value in zip(paths,(data,annotations,records,frozen)):write_json(path,value)
            print('Saved withdrawal audit:',args.report,flush=True)
        else:print('Dry run; no authoritative files changed',flush=True)


if __name__=='__main__':main()
